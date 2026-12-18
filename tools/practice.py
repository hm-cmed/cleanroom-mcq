"""自主練習専用の用語と手がかりを照合する。公式問題や学年別には追加しない。"""
from collections import Counter
from pathlib import Path
import json


def source_hash(value):
    # Unicodeコードポイントごとの64ビット版識別子。改変検出のための署名ではない。
    h = 14695981039346656037
    for c in value:
        h = ((h ^ ord(c)) * 1099511628211) & 0xffffffffffffffff
    return f"{h:016x}"


def prepare(root, facts, domains, numbers):
    source = Path(root) / "practice"
    read = lambda name: json.loads((source / (name + ".json")).read_text(encoding="utf-8"))
    terms, groups, labels = read("terms"), read("groups"), read("domains")
    stale = []
    counts = Counter(k[:2] for k, f in facts.items()
                     if f["publication_info"]["status"] != "retired")
    index, cards = {}, {}
    for fid, row in terms.items():
        card = facts.get(fid)
        if not card or card["publication_info"]["status"] == "retired":
            raise ValueError(f"{fid}: 自主練習のカードが廃止または未登録")
        statement = card["assertion"]["plain_statement_ja"]
        actual = source_hash("\n".join([*row["ja"], statement]))
        if row["translation"]["source_hash"] != actual:
            stale.append(fid)
            continue
        for lang in ("ja", "en", "ko"):
            label, clue = row[lang]
            if not label.strip() or not clue.strip():
                raise ValueError(f"{fid}: {lang} 空欄")
            if numbers(label + " " + clue) - numbers(statement):
                raise ValueError(f"{fid}: {lang} 数値の不一致")
        p = card["provenance"]
        cards[fid] = dict(row, statement=statement, source=p.get("source") or "",
                          doi=p.get("doi"), url=p.get("url"), category=p.get("source_class"),
                          status=card["publication_info"]["status"])
    if stale:
        print("警告：翻訳が古いため出題停止", ", ".join(stale))
    for code, meta in domains.items():
        if code not in labels:
            print("警告：自主練習の領域名の翻訳がありません", code)
        index[code] = {"names": [meta["name"], *labels.get(code, [meta["name"]] * 2)],
                       "cards": counts[code], "ids": [k for k in cards if k.startswith(code + "-")]}
    bundles = {}
    for i, group in enumerate(groups):
        ids = [k for k in cards if k[:2] in group]
        for lang in ("ja", "en", "ko"):
            for side in (0, 1):
                if len(set(cards[k][lang][side] for k in ids)) != len(ids):
                    raise ValueError(f"同じ選択肢があります {i} {lang}")
        if len(ids) < 5:
            continue
        for code in group:
            if code in index and "bundle" not in index[code]:
                index[code]["bundle"] = i
        bundles[i] = {k: cards[k] for k in ids}
    for code, entry in index.items():
        if "bundle" not in entry:
            entry["ids"] = []
    return index, bundles, stale


def write(out, prepared):
    import hashlib
    index, bundles, stale = prepared
    out.mkdir(exist_ok=True, parents=True)
    for i, cards in bundles.items():
        body = json.dumps(cards, ensure_ascii=False, indent=1)
        version = hashlib.sha256(body.encode()).hexdigest()[:16]
        for meta in index.values():
            if meta.get("bundle") == i:
                meta["version"] = version
        (out / f"{i}.js").write_text(f'window.PRACTICE_REGISTER({i}, "{version}", {body});\n', encoding="utf-8")
    data = json.dumps({"index": index, "stale": stale}, ensure_ascii=False, indent=1)
    (out / "index.js").write_text("window.PRACTICE = " + data + ";\n", encoding="utf-8")
    print("自主練習", sum(bool(d["ids"]) for d in index.values()), "領域 /",
          sum(len(d["ids"]) for d in index.values()), "組 / 正逆2形式 / ja en ko")
