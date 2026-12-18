/* 日本語の領域別練習。学年別の原本や監修状態には追加しない。 */
(() => {
  "use strict";
  const {index} = window.PRACTICE;
  const cases = {
  "NX": ["NX-001", "NX-002", "NX-004", "NX-005", "NX-007"],
  "NA": ["NA-004", "NA-008", "NA-009", "NA-010", "NA-011"],
  "AS": ["AS-002", "AS-003", "AS-004", "AS-005", "AS-007"],
  "OE": ["OE-001", "OE-002", "OE-004", "OE-005", "OE-007"],
  "JL": ["JL-002", "JL-003", "JL-004", "JL-007", "JL-008"],
  "TU": ["TU-001", "TU-002", "TU-003", "TU-004", "TU-005"],
  "VB": ["VB-001", "VB-002", "VB-003", "VB-005", "VB-006"],
  "ME": ["ME-003", "ME-006", "ME-007", "ME-012", "ME-022"],
  "EB": ["EB-005", "EB-007", "EB-008", "EB-011", "EB-023"]
};
  const items = [];
  const labels = {case: "場面問題", term: "用語を選ぶ", clue: "説明を選ぶ", original: "消化器の従来問題"};
  // 保存済みの解答位置が別の選択肢を指さないよう、内容や並びが変わるときは版を更新する。
  for (const [domain, ids] of Object.entries(cases)) {
    for (const fid of ids) items.push({id: "C-" + fid + "-v1", domain, kind: "case", fid, status: "draft"});
  }
  for (const kind of ["term", "clue"]) {
    for (const [domain, meta] of Object.entries(index)) {
      for (const fid of meta.ids) {
        const id = ["P", fid, kind === "term" ? "T1" : "D1", meta.version].join("-");
        items.push({id, domain, kind, fid, status: "draft"});
      }
    }
  }

  const requests = new Map(), bundles = new Map();
  window.PRACTICE_REGISTER = (i, version, cards) => {
    if (Object.values(index).some(m => m.bundle === i && m.version === version)) bundles.set(i, cards);
  };
  function script(path, read) {
    if (requests.has(path)) return requests.get(path);
    const promise = new Promise((resolve, reject) => {
      const tag = document.createElement("script");
      tag.src = path;
      tag.onerror = () => reject(new Error(path));
      tag.onload = () => {
        try {
          const data = read();
          if (!data) throw new Error(path);
          resolve(data);
        } catch (e) { reject(e); }
      };
      document.head.append(tag);
    }).catch(e => { requests.delete(path); throw e; });
    requests.set(path, promise);
    return promise;
  }

  function hash(text) {
    let h = 14695981039346656037n;
    for (const c of text) h = BigInt.asUintN(64, (h ^ BigInt(c.codePointAt(0))) * 1099511628211n);
    return h.toString(16).padStart(16, "0");
  }
  // 画面のシャッフルとは別に、保存と再開に使う基準の順番を固定する。
  function ranked(ids, seed) {
    return ids.map(id => [hash(seed + "/" + id), id])
      .sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(pair => pair[1]);
  }
  function option(fact, text, note, card) {
    if (!card?.statement || !card.source || card.status === "retired" || !text) throw new Error(fact);
    return {fact, text, note, card};
  }
  async function scenario(it) {
    const code = it.domain;
    const [sets, cards] = await Promise.all([
      script("js/standard-cases.js?v=1", () => window.STANDARD_CASES),
      script("data/facts_index/" + code + ".js?v=" + window.MCQ_INDEX.facts_revision, () => {
        const file = window.FACTS_DOMAIN;
        if (file?.domain !== code) return null;
        return new Map(file.cards.map(card => [card.id, card]));
      })
    ]);
    const rows = new Map(sets[code].map(row => [row.id, row]));
    const options = ranked(cases[code], it.id).map(id => {
      const row = rows.get(id), card = cards.get(id);
      if (hash(card.statement) !== row.hash) throw new Error(id);
      return option(id, row.title, "", card);
    });
    return {stem: rows.get(it.fid).stem, options};
  }
  async function pair(it) {
    const {bundle, version, ids} = index[it.domain];
    const cards = await script("data/questions/practice/" + bundle + ".js?v=" + version, () => bundles.get(bundle));
    const side = it.kind === "term" ? 0 : 1;
    const [term, clue] = cards[it.fid].ja;
    const stem = side ? "「" + term + "」に最もよく当てはまる説明はどれか。"
      : "次の説明に当てはまるのはどれか。\n" + clue;
    const pool = ids.length >= 5 ? ids : Object.keys(cards);
    const others = ranked(pool.filter(id => id !== it.fid), it.id).slice(0, 4);
    const options = ranked([it.fid, ...others], "order/" + it.id).map(id =>
      option(id, cards[id].ja[side], cards[id].ja[1 - side], cards[id]));
    return {stem, options};
  }
  async function load(it) {
    if (it.options) return it;
    const {stem, options} = await (it.kind === "case" ? scenario(it) : pair(it));
    const key = options.findIndex(o => o.fact === it.fid);
    if (key < 0 || options.length !== 5 || new Set(options.map(o => o.text)).size !== 5) throw new Error(it.id);
    return {...it, stem, options, key, ask: true, kokushi: ""};
  }
  window.STANDARD_PRACTICE = {items, labels, load};
})();
