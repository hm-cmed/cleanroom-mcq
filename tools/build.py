"""問題ファイル（items/*.yaml）を事実票と照合し、ブラウザ用の data/questions/ を作る。

    python tools/build.py                       # 事実票は ../cleanroom-facts を使う
    python tools/build.py --facts <事実票のフォルダ>

照合で「エラー」があれば data/questions/ は作らず、終了コード 1 で止まる。
「注意」は人が確認すべき点（監修の参考）で、ビルドは続ける。結果は reports/check_report.md に出す。

このスクリプトは、問題文・選択肢・事実カードの文章を書き換えない（照合と書き出しだけを行う）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import os
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DEFAULT_FACTS, ROOT, is_current_approval, item_hash, load_domains, load_facts, load_items  # noqa: E402
import practice
import curriculum  # noqa: E402

ID_RE = re.compile(r"^Q-[A-Z]{2}-\d{3}$")
FACT_RE = re.compile(r"^[A-Z]{2}-\d{3}$")
ITEM_STATUS = {"draft", "approved", "retired"}
# 正答の根拠にしてよい事実カードの状態（draft のカードは出典の照合が済んでいない）
KEY_FACT_OK = {"verified_sources", "verified_expert"}
NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def norm(s: str) -> str:
    """全角・半角のゆれと、数字の桁区切りをそろえる（照合のためだけに使う）。"""
    s = unicodedata.normalize("NFKC", str(s or ""))
    return re.sub(r"(?<=\d),(?=\d{3})", "", s)


def numbers(s: str) -> set[str]:
    return set(NUM_RE.findall(norm(s)))


def has_number(text: str, num: str) -> bool:
    return re.search(r"(?<![\d.])%s(?![\d])" % re.escape(num), text) is not None


def git_head(path: str) -> str | None:
    try:
        return subprocess.run(["git", "-C", path, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip() or None
    except Exception:
        return None


def card_text(card: dict) -> str:
    a = card.get("assertion") or {}
    return norm(" ".join(str(a.get(k) or "") for k in ("plain_statement_ja", "condition", "differential")))


def check(items: list[dict], facts: dict[str, dict], domains: dict[str, dict]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warns: list[str] = []
    seen: set[str] = set()
    for n, it in enumerate(items, 1):
        where = it.get("id") or f"{n}番目の問題"
        iid = it.get("id", "")
        if not ID_RE.match(iid) or iid.split("-")[1] not in domains:
            errors.append(f"{where}: ID は Q-<領域>-<3桁> の形にし、領域は事実票の data/domains.yaml にある接頭辞にしてください（例 Q-LV-001）")
        if iid in seen:
            errors.append(f"{where}: ID が重複しています")
        seen.add(iid)
        status = it.get("status")
        if status not in ITEM_STATUS:
            errors.append(f"{where}: status は draft / approved / retired のいずれかです")
        if status == "retired":
            continue
        if status == "approved" and not (it.get("reviewer") and it.get("reviewed_at") and it.get("reviewed_hash")):
            errors.append(f"{where}: approved にするには reviewer（監修者）・reviewed_at（日付）・reviewed_hash（版）が必要です。GitHub の監修フォームから承認してください")
        if not isinstance(it.get("ask"), bool):
            errors.append(f"{where}: ask は true（正しいのは）か false（誤っているのは）です")
        stem = str(it.get("stem") or "")
        if not stem.endswith("どれか。"):
            warns.append(f"{where}: 問題文が「〜どれか。」で終わっていません")
        if it.get("ask") is False and "誤" not in stem:
            warns.append(f"{where}: ask: false ですが、問題文に「誤っている」の語がありません")
        if it.get("ask") is True and "誤" in stem:
            warns.append(f"{where}: ask: true ですが、問題文に「誤」の字があります")
        opts = it.get("options") or []
        if len(opts) != 5:
            errors.append(f"{where}: 選択肢は5つにしてください（今は{len(opts)}つ）")
            continue
        keys = [i for i, o in enumerate(opts) if o.get("truth") is it.get("ask")]
        if len(keys) != 1:
            errors.append(f"{where}: 正答（ask と truth が一致する選択肢）が1つではありません（{len(keys)}つ）")
        texts = [norm(o.get("text")) for o in opts]
        if len(set(texts)) != 5:
            errors.append(f"{where}: 同じ文の選択肢があります")
        opt_facts: list[dict] = []
        for j, o in enumerate(opts):
            label = f"{where} 選択肢{'abcde'[j]}"
            if not isinstance(o.get("truth"), bool):
                errors.append(f"{label}: truth は true か false です")
            fid = str(o.get("fact") or "")
            card = facts.get(fid)
            if not FACT_RE.match(fid) or card is None:
                errors.append(f"{label}: 事実カード {fid or '（空）'} が見つかりません")
                continue
            opt_facts.append(card)
            st = (card.get("publication_info") or {}).get("status")
            if st == "retired":
                errors.append(f"{label}: 事実カード {fid} は廃止（retired）されています")
            elif st not in KEY_FACT_OK:
                (errors if j in keys else warns).append(
                    f"{label}: 事実カード {fid} は出典の照合が済んでいません（status: {st}）")
            ctext = card_text(card)
            for num in numbers(o.get("text")):
                if not has_number(ctext, num):
                    msg = f"{label}: 数字「{num}」が事実カード {fid} の主張文にありません"
                    if o.get("truth"):
                        errors.append(msg + "（正しい選択肢の数字はカードと一致させてください）")
                    else:
                        warns.append(msg + "（誤りの選択肢として意図したものか確認してください）")
        all_text = " ".join(card_text(c) for c in opt_facts)
        for num in numbers(stem):
            if not has_number(all_text, num):
                warns.append(f"{where}: 問題文の数字「{num}」が、選択肢の事実カードのどれにもありません")
    return errors, warns


def export(items: list[dict], facts: dict[str, dict], facts_rev: str | None, domains: dict[str, dict], cur: dict) -> dict:
    used: dict[str, dict] = {}
    out_items = []
    for it in items:
        if it.get("status") == "retired":
            continue
        key = next(i for i, o in enumerate(it["options"]) if o["truth"] is it["ask"])
        key_card = facts[it["options"][key]["fact"]]
        cls = curriculum.classify(key_card, cur)
        kc = key_card.get("curriculum") or {}
        out_items.append({
            "id": it["id"],
            "domain": it["id"].split("-")[1],
            "ask": it["ask"],
            "stem": it["stem"],
            "options": [{"text": o["text"], "truth": o["truth"], "fact": o["fact"]} for o in it["options"]],
            "key": key,
            "kokushi": kc.get("kokushi") or "",
            "core": kc.get("core_curriculum") or "",
            # 学年別の配分に使う分類（tools/curriculum.py）
            "bp": cls["bp"] or "", "cc": cls["core"] or "", "level": cls["level"], "basic": cls["basic"],
            "subdomain": key_card.get("subdomain") or "",
            # 監修後に問題や根拠カードが変わったものは「監修前」として出す（再監修が必要）
            "status": "approved" if is_current_approval(it, facts) else "draft",
            "stale": it["status"] == "approved" and not is_current_approval(it, facts),
            "reviewer": it.get("reviewer") or "",
            "reviewed_at": str(it.get("reviewed_at") or ""),
        })
        for o in it["options"]:
            card = facts[o["fact"]]
            p = card.get("provenance") or {}
            a = card.get("assertion") or {}
            used[card["id"]] = {
                "statement": a.get("plain_statement_ja") or "",
                "source": p.get("source") or "",
                "doi": p.get("doi") or "",
                "pmid": p.get("pmid") or "",
                "url": p.get("url") or "",
                "source_class": p.get("source_class") or "",
                "status": (card.get("publication_info") or {}).get("status") or "",
            }
    return {
        "built_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M"),
        "facts_revision": facts_rev or "",
        "domains": {k: v["name"] for k, v in domains.items()},
        "fields": {k: v["field"] for k, v in domains.items()},
        "items": out_items,
        "facts": dict(sorted(used.items())),
        "curriculum": curriculum_summary(out_items, facts, cur),
    }


def curriculum_summary(out_items: list[dict], facts: dict[str, dict], cur: dict) -> dict:
    """ブループリント・コアカリの各区分の目安の重みと、問題数・使えるカード数（出典照合済み以上）。"""
    usable = [c for c in facts.values() if (c.get("publication_info") or {}).get("status") in ("verified_sources", "verified_expert")]
    drafts = [c for c in facts.values() if (c.get("publication_info") or {}).get("status") == "draft"]
    cls_u = [curriculum.classify(c, cur) for c in usable]
    cls_d = [curriculum.classify(c, cur) for c in drafts]

    def table(strata: dict[str, dict], key: str, systems: set[str] | None) -> list[dict]:
        rows = []
        for sid, st in strata.items():
            if systems is not None and st.get("system") not in systems:
                continue
            rows.append({"id": sid, "label": st["label"], "group": st.get("chapter") or st.get("system", ""),
                         "weight": st["weight"],
                         "questions": sum(1 for it in out_items if it[key] == sid),
                         "cards": sum(1 for c in cls_u if c["bp" if key == "bp" else "core"] == sid),
                         "draft_cards": sum(1 for c in cls_d if c["bp" if key == "bp" else "core"] == sid)})
        return rows

    bp = curriculum.blueprint_strata(cur)
    chapters = {it["bp"].split("-")[0][3:] for it in out_items if it["bp"]}
    bp = {k: v for k, v in bp.items() if k[3:].split("-")[0] in chapters}
    cs = curriculum.core_strata(cur)
    systems = {cs[it["cc"]]["system"] for it in out_items if it["cc"] in cs}
    return {
        "checked": cur.get("checked", {}),
        "level_weights": curriculum.LEVEL_W,
        "blueprint": table(bp, "bp", None),
        "core": table(cs, "cc", systems),
    }


# 事実票の「分野」は医学では臓器別。学年別の配分には明示した医学分野だけを使う。
MEDICINE = {
    "消化器", "循環器", "呼吸器", "腎・泌尿器・生殖器", "内分泌・代謝・栄養・乳腺",
    "皮膚・頭頸部", "神経・運動器", "感染症", "血液・造血器", "アレルギー・膠原病・免疫",
    "周産期・先天・成長発達", "精神・心身医学", "生活環境・職業性",
}


def practice_fields(field: str) -> list[str]:
    if field in MEDICINE:
        return ["医学"]
    if field == "リハビリテーション（PT・OT共通）":
        return ["理学療法", "作業療法"]
    if field in {"あん摩マッサージ指圧", "鍼灸", "あはき共通"}:
        return ["あはき"]
    return [{"看護学": "看護", "根拠に基づく医療・研究方法": "EBM"}.get(field, field)]


def write_questions(data: dict, directory: Path) -> None:
    """索引には一覧・学年別の選定に必要な情報だけを載せる。本文と根拠は領域別。"""
    directory.mkdir(parents=True, exist_ok=True)
    header = "// このファイルは tools/build.py が作ります。直接書き換えないでください。\n"
    index = {k: data[k] for k in ("built_at", "facts_revision", "domains", "fields", "curriculum")}
    index["catalog"] = {}
    index["items"] = []
    groups = {code: [] for code in data["domains"]}
    for item in data["items"]:
        groups[item["domain"]].append(item)
        index["items"].append({k: item[k] for k in
                               ("id", "domain", "status", "bp", "cc", "level", "basic", "kokushi")})
    for code, items in groups.items():
        entry = {
            "fields": practice_fields(data["fields"][code]),
            "total": len(items),
            "approved": sum(it["status"] == "approved" for it in items),
        }
        index["catalog"][code] = entry
        if not items:
            continue
        ids = {o["fact"] for it in items for o in it["options"]}
        payload = {"items": items, "facts": {fid: data["facts"][fid] for fid in sorted(ids)}}
        body = json.dumps(payload, ensure_ascii=False, indent=1)
        version = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
        entry["version"] = version
        script = f'window.MCQ_REGISTER("{code}", "{version}", {body});\n'
        (directory / f"{code}.js").write_text(header + script, encoding="utf-8")

    body = json.dumps(index, ensure_ascii=False, indent=1)
    (directory / "index.js").write_text(header + "window.MCQ_INDEX = " + body + ";\n", encoding="utf-8")
    # 最後の問題が廃止されたときに古い本文を公開し続けない。翻訳用のサブフォルダは対象外。
    for path in directory.glob("[A-Z][A-Z].js"):
        if not groups.get(path.stem) and path.read_text(encoding="utf-8").startswith(header):
            path.unlink()


def main() -> int:
    ap = argparse.ArgumentParser(description="問題を事実票と照合し、data/questions/ を作る")
    ap.add_argument("--facts", default=DEFAULT_FACTS,
                    help="事実票レポジトリのフォルダ（既定: ../cleanroom-facts。環境変数 FACTS_DIR でも指定できる）")
    args = ap.parse_args()
    facts_dir = os.path.join(args.facts, "data", "facts")
    if not os.path.isdir(facts_dir):
        print(f"事実票のフォルダが見つかりません: {facts_dir}", file=sys.stderr)
        return 2
    facts = load_facts(args.facts)
    domains = load_domains(args.facts)
    curriculum.set_domains(domains)
    cur = curriculum.load(args.facts)
    items = load_items()
    errors, warns = check(items, facts, domains)
    for it in items:
        if it.get("status") == "approved" and it.get("reviewed_hash") and not is_current_approval(it, facts):
            warns.append(f"{it['id']}: 監修のあとに問題文・選択肢・根拠カードが変わりました（版 {it['reviewed_hash']} → {item_hash(it, facts)}）。"
                         "再監修までは「監修前」として出題します")

    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    live = [i for i in items if i.get("status") != "retired"]
    lines = ["# 照合レポート", "",
             f"- 実行日時: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}",
             f"- 事実票: {len(facts)} 件（コミット {git_head(args.facts) or '不明'}）",
             f"- 問題: {len(live)} 問（監修済み {sum(is_current_approval(i, facts) for i in live)} 問）",
             f"- エラー: {len(errors)} 件 / 注意: {len(warns)} 件", "",
             "## エラー（直すまで公開用データを作りません）", ""]
    lines += [f"- {e}" for e in errors] or ["- なし"]
    lines += ["", "## 注意（監修のときに確認してください）", ""]
    lines += [f"- {w}" for w in warns] or ["- なし"]
    with open(os.path.join(ROOT, "reports", "check_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"問題 {len(live)} 問 / エラー {len(errors)} 件 / 注意 {len(warns)} 件（reports/check_report.md）")
    if errors:
        for e in errors[:20]:
            print("  エラー:", e)
        return 1
    data = export(items, facts, git_head(args.facts), domains, cur)
    practice_data = practice.prepare(ROOT, facts, domains, numbers)
    write_coverage(data)
    write_questions(data, Path(ROOT) / "data" / "questions")
    practice.write(Path(ROOT) / "data" / "questions" / "practice", practice_data)
    print("data/questions/ を作りました")
    return 0


def write_coverage(data: dict) -> None:
    """reports/coverage.md：ブループリント・コアカリの目安と、問題数・カード数の差。"""
    c = data["curriculum"]
    L = ["# 出題範囲と配分の目安", "", f"作成：{data['built_at']}", "",
         "- ブループリントの目安：医学各論の大項目の割合（設計表）× 小項目のレベルの重み（a=3、b=2、c=1、当サイトの仮定）。",
         "- コアカリの目安：別表1（疾患表）と別表2（臓器別の学修項目）の項目数（基本●の疾患は2、それ以外は1）。",
         f"- 設計表の転記の原本照合：{'済み' if c['checked'].get('blueprint') else '未'}（小項目一覧：{'済み' if c['checked'].get('items') else '未'}）", ""]
    for title, rows in (("医師国家試験ブループリント（5年生以上）", c["blueprint"]), ("モデル・コア・カリキュラム（1〜4年生）", c["core"])):
        total = sum(r["weight"] for r in rows) or 1
        L += [f"## {title}", "", "| 区分 | 目安 | 問題数 | 使えるカード（出典照合済み） | 照合前のカード |", "|---|---|---|---|---|"]
        for r in sorted(rows, key=lambda r: -r["weight"]):
            L.append(f"| {r['label']} | {r['weight'] / total * 100:.0f}% | {r['questions']} | {r['cards']} | {r['draft_cards']} |")
        L.append("")
    with open(os.path.join(ROOT, "reports", "coverage.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    sys.exit(main())
