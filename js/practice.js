/* 自主練習は公式問題・成績から独立。カードと対訳は同一サイトからのみ読み込む。 */
(() => {
  "use strict";
  if (location.hash.startsWith("#/") && location.hash!=="#/") {
    location.replace("standard.html" + location.hash);
    return;
  }
  const root = document.getElementById("app");
  const {index, stale} = window.PRACTICE;
  const catalog = window.MCQ_INDEX.catalog;
  const codes = Object.keys(index);
  const fields = ["医学", "看護", "理学療法", "作業療法", "柔道整復", "あはき", "視能訓練", "医療者教育", "EBM"];
  const langs = ["ja", "en", "ko"];
  const key = "crmcq.practice.";
  function read(k, fallback) {
    try { return JSON.parse(localStorage.getItem(key + k)) ?? fallback; } catch { return fallback; }
  }
  function save(k, value) {
    try { localStorage.setItem(key + k, JSON.stringify(value)); } catch { /* private mode */ }
  }
  let lang = read("lang", "ja");
  if (!langs.includes(lang)) lang = "ja";
  const t = k => window.MCQ_I18N[lang][k];
  const name = code => index[code].names[langs.indexOf(lang)];
  const inField = f => codes.filter(c => f === "any" || catalog[c].fields.includes(f));
  const byId = new Map(codes.flatMap(c => index[c].ids.map(id => [id, index[c]])));
  const bundles = new Map(), requests = new Map(), originals = new Map();
  window.PRACTICE_REGISTER = (i, version, cards) => {
    if (codes.some(c => index[c].bundle === i && index[c].version === version)) bundles.set(i, cards);
  };
  function script(path, ready) {
    if (requests.has(path)) return requests.get(path);
    const task = new Promise((resolve, reject) => {
      const tag = document.createElement("script");
      tag.src = path;
      tag.onload = () => ready() ? resolve() : reject(new Error(path));
      tag.onerror = () => reject(new Error(path));
      document.head.append(tag);
    }).catch(e => { requests.delete(path); throw e; });
    requests.set(path, task);
    return task;
  }
  function load(code) {
    const {bundle, version} = index[code];
    return script(`data/questions/practice/${bundle}.js?v=${version}`, () => bundles.has(bundle));
  }
  async function getCards(code) {
    if (!codes.includes(code) || !/^[A-Z]{2}$/.test(code)) throw new Error();
    await script(`data/facts_index/${code}.js`, () => {
      if (window.FACTS_DOMAIN?.domain !== code) return false;
      originals.set(code, window.FACTS_DOMAIN.cards);
      return true;
    });
    return originals.get(code);
  }
  function h(tag, attrs, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "class") el.className = v;
      else if (v !== false && v != null) el.setAttribute(k, v === true ? "" : String(v));
    }
    el.append(...children.flat(Infinity).filter(x => x != null && x !== false));
    return el;
  }
  const btn = (s, fn, cls = "") => h("button", {type:"button", class:"btn " + cls, onclick:fn}, s);
  const p = (s, cls = "") => h("p", {class:cls}, s);
  const box = (...kids) => h("section", {class:"card"}, kids);
  const row = (...kids) => h("div", {class:"actions"}, kids);
  const label = (s, node) => h("label", {class:"field"}, s, node);
  const select = (id, pairs, current, run) => h("select", {id, onchange:e => run(e.target.value)},
    pairs.map(([v,s]) => h("option", {value:v, selected:v === current}, s)));
  const shuffle = a => {
    const copy = [...a];
    for (let i = copy.length - 1; i > 0; i--) {
      const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  };
  const dataTag = () => h("span", {class:"tag warn"}, t("machine"));
  const ownerChecked = window.MCQ_INDEX.facts_revision === "3997200";
  function source(id, card) {
    const url = card.doi ? "https://doi.org/" + card.doi : card.url;
    const checked = ["verified_expert", "verified_sources"].includes(card.status);
    return h("details", {class:"proof"}, h("summary", {}, t("original") + " · " + id),
      h("p", {lang:"ja"}, card.statement), p(t(checked ? "verified" : ownerChecked ? "confirmed" : "unverified"), "small"),
      h("p", {class:"source"}, card.source, " ", card.category || "",
        /^https:\/\//.test(url) ? h("a", {href:url, target:"_blank",rel:"noopener noreferrer"}, t("source")) : null));
  }

  let screen = "home", epoch = 0, session = null, trial = null;
  let field = "any", mode = "mixed", limit = 10, query = "";
  let selected = new Set(codes.filter(c => index[c].ids.length));
  let editField = "看護", topic = "NA";
  const allCards = Object.values(index).reduce((sum,x) => sum + x.cards, 0);
  const language = document.getElementById("language");
  language.value = lang;
  language.onchange = () => {
    lang = language.value;
    save("lang", lang);
    if (trial) { trial = null; screen = "author"; }
    render();
  };
  function go(view) {
    screen = view;
    trial = null;
    render();
    root.focus({preventScroll:true});
    window.scrollTo(0,0);
  }
  function render() {
    const seq = ++epoch;
    document.documentElement.lang = lang;
    document.title = t("title");
    document.getElementById("title").textContent = t("title");
    document.getElementById("links").replaceChildren(
      btn(t("practice"), () => go("home"), screen === "home" ? "primary" : ""),
      btn(t("author"), () => go("author"), screen === "author" ? "primary" : ""),
      h("a", {href:"standard.html",class:"btn ghost"}, t("standard")));
    document.getElementById("fine").textContent = t("local") + "  ·  CC BY 4.0  ·  " + window.MCQ_CONFIG.developer;
    root.replaceChildren(p(t(ownerChecked ? "info" : "warning"),"notice"));
    if (stale.length) root.append(p(t("stale"),"notice"));
    if (screen === "home") home();
    else if (screen === "result") result();
    else {
      const loading = p(t("loading"));
      root.append(loading);
      const action = screen === "author" ? editor(seq) : quiz(seq);
      action.catch(() => {
        if (seq === epoch) root.append(p(t("error"),"error"),btn(t("back"),()=>go("home")));
      }).finally(() => loading.remove());
    }
  }

  function home() {
    const saved = read("session", null);
    if (saved?.order?.length && saved.pos < saved.order.length && saved.order.every(q => byId.has(q.id))) {
      root.append(row(btn(t("resume") + " · " + (saved.pos+1) + "/" + saved.order.length,
        () => { session=saved; go("quiz"); }, "primary")));
    }
    const title = h("h1", {}, t("headline"));
    const shortcuts = h("div",{class:"shortcuts"},fields.map(f=>{
      const b=btn(t(f),()=>{fieldSel.value=f;fieldSel.dispatchEvent(new Event("change"));});
      b.dataset.field=f;
      return b;
    }));
    const fieldSel = select("field", ["any",...fields].map(f => [f,t(f)]),field,f => {
      field=f; query=""; search.value="";
      selected=new Set(inField(f).filter(c=>index[c].ids.length)); list();
    });
    const search = h("input", {type:"search", placeholder:t("search"), "aria-label":t("search"),value:query,
      oninput:e=>{query=e.target.value; list();}});
    const grid = h("div",{class:"topic-grid"});
    const summary = h("strong",{"aria-live":"polite"});
    const start = btn(t("begin"), begin, "primary big");
    const size = select("size",[5,10,20,40,0].map(n=>[n,n ? n+" "+t("items") : t("total")]),limit,v=>{limit=Number(v); update();});
    const format = select("mode",["mixed","term","clue"].map(m=>[m,t(m)]),mode,v=>{mode=v; update();});
    function active() {
      return [...grid.querySelectorAll("input:checked")].map(el=>el.value);
    }
    function update() {
      const n = active().reduce((sum,c)=>sum+index[c].ids.length,0);
      const available = mode === "mixed" ? n*2 : n;
      start.disabled = !n;
      summary.textContent = t("selected")+"  "+active().length+" "+t("topics")+" · "+n+" "+t("pairs")+" → "+Math.min(limit || available,available)+" "+t("items");
    }
    function list() {
      for(const b of shortcuts.children) b.setAttribute("aria-pressed",String(b.dataset.field===field));
      const match = inField(field).filter(c => [c,...index[c].names].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
      grid.replaceChildren(...match.map(c => h("label",{class:"topic"},
        h("input",{type:"checkbox", value:c, checked:selected.has(c), disabled:!index[c].ids.length,
          onchange:e=>{e.target.checked ? selected.add(c) : selected.delete(c);update();}}),
        h("span",{},name(c),h("small",{},c+" · "+index[c].ids.length+" "+t("pairs")+" · "+index[c].cards+" "+t("cards"))))));
      if (!match.length) grid.append(p(t("empty")));
      update();
    }
    function begin() {
      const pool = shuffle(active().flatMap(c=>index[c].ids));
      const first = pool.map(id=>({id,dir:mode==="mixed"?shuffle([0,1])[0]:Number(mode==="clue")}));
      const order = mode==="mixed" ? first.concat(first.map(q=>({id:q.id,dir:1-q.dir}))) : first;
      session = {order:order.slice(0,limit||order.length),pos:0};
      go("quiz");
    }
    list();
    root.append(box(title, p(codes.length+" "+t("topics")+"  ·  "+allCards+" "+t("cards"),"numbers"),
      shortcuts,p(t("hint"),"small"), h("div",{class:"controls"},label(t("field"),fieldSel),label(t("area"),search)),
      row(btn(t("all"),()=>{ for (const el of grid.querySelectorAll("input:enabled")) selected.add(el.value);list();}),
          btn(t("none"),()=>{selected.clear();list();})), grid,
      h("div",{class:"controls"},label(t("mode"),format),label(t("size"),size)), row(summary,start), dataTag(), p(t("langHelp"),"small")));
  }
  function generate(id, dir) {
    const meta = byId.get(id), cards = bundles.get(meta.bundle);
    const candidates = Object.keys(cards).filter(k=>k!==id);
    const same = candidates.filter(k=>k.slice(0,2)===id.slice(0,2));
    const others = shuffle(same.length>=4 ? same : candidates).slice(0,4);
    return {id,dir,ids:shuffle([id,...others]),version:meta.version};
  }
  function fromCards(q) {
    const cards = bundles.get(byId.get(q.id).bundle);
    return {
      stem:cards[q.id][lang][1-q.dir] + "\n" + t(q.dir ? "describe" : "which"),
      options:q.ids.map(id=>({id,text:cards[id][lang][q.dir],note:cards[id][lang][1-q.dir]})),
      key:q.ids.indexOf(q.id)
    };
  }
  async function quiz(seq) {
    const q = trial || session.order[session.pos];
    let item, cards;
    if (trial) {
      item = trial;
      cards = {};
      for (const o of item.options) {
        const all = await getCards(o.id.slice(0,2));
        if (seq!==epoch) return;
        cards[o.id] = all.find(x=>x.id===o.id);
        if (!cards[o.id]) throw new Error();
      }
    } else {
      const meta = byId.get(q.id);
      await load(q.id.slice(0,2));
      if (seq !== epoch) return;
      cards = bundles.get(meta.bundle);
      if (!q.ids || q.version !== meta.version || !q.ids.every(id=>cards[id])) {
        delete q.answer; delete q.pick;
        Object.assign(q,generate(q.id,q.dir));
      }
      item = fromCards(q);
      save("session",session);
    }
    if (seq !== epoch) return;
    const graded = Number.isInteger(q.answer);
    const group = h("div",{class:"options"});
    const submit = btn(t("grade"),()=>{
      if (!Number.isInteger(q.pick)) return;
      q.answer = q.pick;
      if (!trial) save("session",session);
      render();
    },"primary big");
    submit.disabled = !Number.isInteger(q.pick);
    const letters = "ABCDE";
    item.options.forEach((o,i)=>{
      const b = btn("",()=>{
        q.pick=i;
        submit.disabled=false;
        for (const el of group.children) el.setAttribute("aria-pressed",String(el===b));
        if (!trial) save("session",session);
      });
      b.className="option"+(graded && i===item.key?" is-key":graded && i===q.answer?" is-wrong":"");
      b.setAttribute("aria-pressed",String(q.pick===i));
      b.disabled=graded;
      b.append(h("span",{class:"letter"},letters[i]),h("span",{},o.text));
      group.append(b);
    });
    const card = box(row(trial ? t("draft") : (session.pos+1)+" / "+session.order.length, dataTag()),
      h("h1",{class:"question-text"},item.stem),group);
    if (!graded) card.append(row(submit));
    else {
      const ok = q.answer===item.key;
      const last = trial || session.pos+1===session.order.length;
      const advance = () => {
        if (trial) {go("author");return;}
        session.pos++;
        save("session",session);
        go(last?"result":"quiz");
      };
      const next = ()=>btn(t(trial?"edit":last?"done":"next"),advance,"primary");
      const verdict = h("strong",{role:"status",class:ok?"pass":"fail"},
        t(ok?"yes":"no")+" · "+t("answer")+" "+letters[item.key]);
      card.append(row(verdict,next()),h("h2",{},t("why")));
      item.options.forEach((o,i)=>{
        card.append(h("article",{class:"explan"},
          h("strong",{},letters[i]+". "+o.text),
          i===item.key ? h("span",{class:"tag ok"},t("answer")):null,
          i===q.answer ? h("span",{class:"tag"},t("yours")):null,
          p(o.note),source(o.id,cards[o.id])));
      });
      if (!trial) card.append(row(next()));
    }
    root.append(card);
    if (!trial || !graded) root.append(btn(t(trial?"edit":"back"),()=>go(trial?"author":"home")));
  }
  function result() {
    const missed = session.order.filter(q=>q.ids[q.answer]!==q.id);
    function repeat(list) {
      session={order:list.map(({id,dir})=>({id,dir})),pos:0};
      go("quiz");
    }
    root.append(box(h("h1",{},t("result")),
      p(t("yes")+"  "+(session.order.length-missed.length)+" / "+session.order.length,"numbers"),
      row(missed.length ? btn(t("retry"),()=>repeat(missed),"primary"):null,
        btn(t("again"),()=>repeat(session.order)),btn(t("back"),()=>go("home")))));
  }

  function blank() {
    return {stem:"",key:0,options:Array.from({length:5},()=>({id:"",text:"",note:""}))};
  }
  async function editor(seq) {
    const storage = "draft."+lang;
    const draft = read(storage,blank());
    const persist=()=>save(storage,draft);
    const fieldBox = select("edit-field",fields.map(f=>[f,t(f)]),editField,f=>{
      editField=f; topic=inField(f)[0];render();
    });
    const domainBox = select("edit-topic",inField(editField).map(c=>[c,name(c)+" · "+c]),topic,c=>{topic=c;render();});
    const bank = await getCards(topic);
    if (seq!==epoch) return;
    const generateButton = btn(t("generate"),async()=>{
      if (draft.stem && !confirm(t("replace"))) return;
      generateButton.disabled=true;
      try {
        await load(topic);
        if (seq!==epoch) return;
        const q=generate(shuffle(index[topic].ids)[0],shuffle([0,1])[0]);
        save(storage,fromCards(q));
        render();
      } catch {generateButton.disabled=false;err.textContent=t("error");}
    },"primary");
    generateButton.disabled=!index[topic].ids.length;
    const err = h("p",{class:"error",role:"alert"});
    const list = h("select",{id:"cards","aria-label":t("evidence")});
    const preview = h("div",{class:"preview"});
    const search = h("input",{type:"search",placeholder:t("find"),"aria-label":t("find"),oninput:filter});
    function show() {
      const card = bank.find(c=>c.id===list.value);
      preview.replaceChildren(...(card ? [p(card.statement),p(card.source,"small"),p(t(["verified_expert","verified_sources"].includes(card.status)?"verified":ownerChecked?"confirmed":"unverified"),"small")] : [p(t("empty"))]));
    }
    function filter() {
      const matches=bank.filter(c=>(c.id+" "+c.statement).toLowerCase().includes(search.value.trim().toLowerCase()));
      list.replaceChildren(...matches.map(c=>h("option",{value:c.id},c.id+" · "+c.subdomain)));
      show();
    }
    list.onchange=show;
    filter();
    const input = (o,k,title) => label(title,h("textarea",{rows:2,oninput:e=>{o[k]=e.target.value;persist();}},o[k]));
    const options=draft.options.map((o,i)=>{
      const tag=h("strong",{},o.id || "—");
      return h("fieldset",{class:"author-option"},
        h("legend",{},t("option")+" "+"ABCDE"[i]),
        h("label",{class:"radio"},h("input",{type:"radio",name:"key",checked:draft.key===i,
          onchange:()=>{draft.key=i;persist();}}),t("answer")),
        input(o,"text",t("option")),input(o,"note",t("note")),
        row(tag,btn(t("use"),()=>{if (list.value) {tag.textContent=o.id=list.value;persist();}})));
    });
    function tryItem() {
      const unique = new Set(draft.options.map(o=>o.text.trim()));
      if (!draft.stem.trim() || unique.size!==5 || draft.options.some(o=>!o.id||!o.text.trim()||!o.note.trim())) {
        err.textContent=t("invalid");return;
      }
      trial=structuredClone(draft);screen="quiz";render();window.scrollTo(0,0);
    }
    function download() {
      const data={...draft,status:"draft",language:lang,format:"cleanroom-personal-v1",keyBase:0,
        translationNotice:t("machine"), license:"CC BY 4.0 (source cards)",
        origin:"https://hm-cmed.github.io/cleanroom-mcq/",warning:t(ownerChecked?"info":"warning"),created:new Date().toISOString()};
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
      h("a",{href:url,download:"practice-"+lang+".json"}).click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }
    root.append(box(h("h1",{},t("author")),p(t("authorHelp")),p(t("saved"),"small"),
      h("div",{class:"controls"},label(t("field"),fieldBox),label(t("area"),domainBox)),
      row(generateButton,btn(t("fresh"),()=>{if(confirm(t("replace"))){save(storage,blank());render();}})),dataTag(),
      h("details",{class:"bank"},h("summary",{},t("evidence")+" · "+bank.length),p(t("manual"),"small"),search,list,preview),
      input(draft,"stem",t("stem")),options,err,row(btn(t("preview"),tryItem,"primary"),btn(t("download"),download))));
  }
  render();
})();
