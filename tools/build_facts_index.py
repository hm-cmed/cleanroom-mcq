"""事実票から、デモ生成ページ（demo.html）用の軽量索引を作る。

    python tools/build_facts_index.py            # 事実票は ../cleanroom-facts
    python tools/build_facts_index.py --facts <事実票のフォルダ>

出力:
    data/facts_index/index.js      領域の一覧（接頭辞・領域名・分野・件数）
    data/facts_index/<接頭辞>.js   領域ごとのカード要約

カード要約には、作問の材料になる項目だけを入れる（主張文・鑑別・よくある誤解・
条件・出典・照合状態・カリキュラム対応）。全文の YAML は公開側に置かない。
retired のカードは含めない。この索引はデモ専用で、公式の問題データ
（data/questions.js）とは別物である。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DEFAULT_FACTS, ROOT, load_domains, load_facts  # noqa: E402


def card_summary(card: dict, field: str = "") -> dict:
    a = card.get("assertion") or {}
    p = card.get("provenance") or {}
    c = card.get("curriculum") or {}
    cond = a.get("condition")
    if isinstance(cond, dict):
        cond = "；".join(f"{k}: {v}" for k, v in cond.items() if v)
    return {
        "id": card["id"],
        "domain": card.get("domain") or card["id"][:2],
        "field": field,
        "subdomain": card.get("subdomain") or "",
        "statement": a.get("plain_statement_ja") or "",
        "condition": str(cond or ""),
        "differential": str(a.get("differential") or ""),
        "misconception": str(a.get("common_misconception") or ""),
        "uncertainty": str(card.get("uncertainty") or ""),
        "status": (card.get("publication_info") or {}).get("status") or "",
        "source": p.get("source") or "",
        "doi": p.get("doi") or "",
        "pmid": p.get("pmid") or "",
        "kokushi": c.get("kokushi") or "",
        "core": c.get("core_curriculum") or "",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="デモ生成ページ用の事実票索引を作る")
    ap.add_argument("--facts", default=DEFAULT_FACTS)
    args = ap.parse_args()
    facts = load_facts(args.facts)
    domains = load_domains(args.facts)
    out_dir = os.path.join(ROOT, "data", "facts_index")
    os.makedirs(out_dir, exist_ok=True)

    by_domain: dict[str, list[dict]] = {}
    for card in facts.values():
        if (card.get("publication_info") or {}).get("status") == "retired":
            continue
        by_domain.setdefault(card["domain"], []).append(card_summary(card, (domains.get(card["domain"]) or {}).get("field", "")))

    index = []
    for prefix in sorted(by_domain):
        cards = sorted(by_domain[prefix], key=lambda x: x["id"])
        d = domains.get(prefix) or {}
        index.append({"prefix": prefix, "name": d.get("name", prefix),
                      "field": d.get("field", ""), "count": len(cards)})
        body = json.dumps({"domain": prefix, "cards": cards}, ensure_ascii=False)
        with open(os.path.join(out_dir, f"{prefix}.js"), "w", encoding="utf-8") as f:
            f.write("// このファイルは tools/build_facts_index.py が作ります。直接書き換えないでください。\n")
            f.write("window.FACTS_DOMAIN = " + body + ";\n")
    with open(os.path.join(out_dir, "index.js"), "w", encoding="utf-8") as f:
        f.write("// このファイルは tools/build_facts_index.py が作ります。直接書き換えないでください。\n")
        f.write("window.FACTS_INDEX = " + json.dumps(index, ensure_ascii=False) + ";\n")
    print(f"事実票索引: {len(index)} 領域 / {sum(i['count'] for i in index)} 枚")
    return 0


if __name__ == "__main__":
    sys.exit(main())
