"use strict";
/* お試し問題生成デモ。
- 事実カードの索引は同一オリジン（data/facts_index/）からだけ読む。
- API キーは変数の中だけに保持し、localStorage 等へ保存しない。
- 外部へ送るのは、利用者が選んだ提供元の API へ、選ばれた事実カードとトピックだけ。
- 生成物は未監修の下書き。公式の問題データには一切書き込まない。
- 画面は createElement + textContent で作る（innerHTML は使わない）。 */

const PROVIDERS = {
gemini: { model: "gemini-3.8-flash"},
openai: { model: "gpt-4o-mini"},
anthropic: { model: "claude-sonnet-5-5"},
};

const $ = (id) => document.getElementById(id);
const state = { domain: null, cards: [], selected: new Set(), items: []};

function el(tag, text, cls) {
const n = document.createElement(tag);
if (text!= null) n.textContent = text;
if (cls) n.className = cls;
return n;
}

function init() {
const idx = window.FACTS_INDEX || [];
const sel = $("domain");
for (const d of idx) {
const o = el("option", `${d.name}（${d.prefix}、${d.count}枚）`);
o.value = d.prefix;
sel.appendChild(o);
}
$("model").value = PROVIDERS.gemini.model;
$("provider").addEventListener("change", () => {
$("model").value = PROVIDERS[$("provider").value].model;
});
sel.addEventListener("change", () => loadDomain(sel.value));
$("pick").addEventListener("click", pickCards);
$("generate").addEventListener("click", generate);
$("testconn").addEventListener("click", testConnection);
$("dl-yaml").addEventListener("click", () => download("yaml"));
$("dl-json").addEventListener("click", () => download("json"));
if (idx.length) loadDomain(idx[0].prefix);
}

function loadDomain(prefix) {
state.domain = prefix;
state.cards = [];
state.selected = new Set();
$("cards").replaceChildren(el("p", "カードを読み込んでいます…"));
const s = document.createElement("script");
s.src = `data/facts_index/${prefix}.js`;
s.onload = () => {
state.cards = (window.FACTS_DOMAIN || {}).cards || [];
$("cards").replaceChildren(el("p", `${state.cards.length} 枚のカードがあります。「カードを選ぶ」でトピックに合うものを選びます。`));
};
s.onerror = () => $("cards").replaceChildren(el("p", "カードの索引を読み込めませんでした。"));
document.body.appendChild(s);
}

/* トピックの語でカードを採点し、上位を選ぶ（簡易な材料選定。埋め込み検索は使わない）。 */
function pickCards() {
const terms = ($("topic").value || "").split(/[\s　、,]+/).filter(Boolean);
const scored = state.cards.map((c) => {
const hay = [c.statement, c.subdomain, c.differential, c.misconception, c.kokushi, c.core].join(" ");
let score = 0;
for (const t of terms) if (hay.includes(t)) score += 2;
if (c.misconception) score += 0.5;
if (c.differential) score += 0.5;
return { c, score};
});
scored.sort((a, b) => b.score - a.score);
const picked = (terms.length? scored.filter((x) => x.score > 0): scored).slice(0, 8).map((x) => x.c);
state.selected = new Set(picked.map((c) => c.id));
renderCards(picked);
}

function renderCards(cards) {
const box = $("cards");
box.replaceChildren();
if (!cards.length) {
box.appendChild(el("p", "トピックに合うカードが見つかりませんでした。キーワードを変えてください。"));
return;
}
box.appendChild(el("p", `材料の候補 ${cards.length} 枚（チェックを外すと材料から除かれます）:`));
for (const c of cards) {
const label = el("label", null, "demo-card");
const cb = document.createElement("input");
cb.type = "checkbox";
cb.checked = true;
cb.addEventListener("change", () => (cb.checked? state.selected.add(c.id): state.selected.delete(c.id)));
label.append(cb, el("strong", ` ${c.id} `), el("span", c.statement));
const meta = el("small", `出典: ${c.source}／照合状態: ${c.status || "不明"}`);
label.appendChild(el("br"), meta);
box.appendChild(label);
}
}

function buildPrompt(cards, count) {
const material = cards.map((c) => [
`${c.statement}`,
c.condition? `条件: ${c.condition}`: "",
c.differential? `鑑別・関連: ${c.differential}`: "",
c.misconception? `よくある誤解: ${c.misconception}`: "",
c.uncertainty? `注意（この内容は問題の根拠にしない）: ${c.uncertainty}`: "",
].filter(Boolean).join("\n")).join("\n\n");
return [
"あなたは医学教育の作問者です。与えられた事実カードだけを根拠に、日本語の5択問題を作ってください。",
"",
"## ルール",
"- 事実カードに書かれていない事実を問題・選択肢・解説に入れない。数値はカードの数値をそのまま使う。",
"- 「注意」と書かれた内容（未確定事項）は、正答・誤答どちらの根拠にもしない。",
`- 問題は ${count} 問。各問は ask（true=「正しいのはどれか」／false=「誤っているのはどれか」）を持ち、正答はちょうど1つ。`,
"- 選択肢は5つ。各選択肢に、その真偽を決める事実カードの ID（fact）を1つ付ける。fact は材料のカードからだけ選ぶ。",
"- 誤答は、専門家の目で見て明確に誤りと言えるものにする。条件次第で成り立つ文、程度問題を断定した文を誤答にしない。",
"- 正答だけが長くなるなど、形式で正答が分かる手がかりを作らない。選択肢の文の重複は禁止。",
"- 問題文は「〜どれか。」で終わる。",
"",
"## 出力形式（JSON のみ。前後に文章を付けない）",
'{"items":[{"ask":true,"stem":"…どれか。","options":[{"text":"…","truth":true,"fact":"XX-000"},{"text":"…","truth":false,"fact":"XX-000"}]}]}',
"",
"## 作問ガイドライン（CCライセンスの作問研究の要約。事実の根拠には使わず、作り方の指針として使う）",
...(window.MCQ_GUIDELINES || []).map((g) => "- " + g),
"",
"## 事実カード",
material,
].join("\n");
}

async function apiError(name, r) {
let detail = "";
try { const j = await r.json(); detail = (j.error && (j.error.message || j.error.type)) || ""; } catch (e) { /* 本文が JSON でないとき */ }
const hint = r.status === 404 ? "モデル名が提供元にないか、古くなっている可能性があります。提供元のモデル一覧で名前を確かめてください。"
: r.status === 401 || r.status === 403 ? "API キーが正しいか、そのキーでこのモデルを使えるかを確かめてください。"
: r.status === 429 ? "利用の上限に達しました。しばらく待つか、提供元の利用枠を確かめてください。" : "";
return new Error(`${name} API がエラーを返しました（${r.status}）。${hint}${detail ? `（提供元のメッセージ: ${detail}）` : ""}`);
}

/* 返事を少しずつ受け取る（ストリーミング）。長い生成やモバイル回線でも途中で切れにくく、進み具合を表示できる。
   pick(ev) は1つのデータ行（JSON）から文字の断片を取り出す関数。 */
async function readSSE(r, pick) {
const reader = r.body.getReader();
const dec = new TextDecoder();
let buf = "", text = "";
for (;;) {
const { done, value } = await reader.read();
if (done) break;
buf += dec.decode(value, { stream: true });
let i;
while ((i = buf.indexOf("\n")) >= 0) {
const line = buf.slice(0, i).trim();
buf = buf.slice(i + 1);
if (!line.startsWith("data:")) continue;
const data = line.slice(5).trim();
if (!data || data === "[DONE]") continue;
let ev;
try { ev = JSON.parse(data); } catch (e) { continue; }
if (ev.error || ev.type === "error") {
const m = (ev.error && (ev.error.message || ev.error.type)) || "不明";
throw new Error(`API がエラーを返しました（${m}）`);
}
const piece = pick(ev);
if (piece) {
text += piece;
$("status").textContent = `生成しています…（${text.length}文字）`;
}
}
}
return text;
}

async function callProvider(prompt, short) {
const provider = $("provider").value;
const model = $("model").value.trim();
const key = $("apikey").value.trim();
if (!key) throw new Error("API キーを入力してください（キーは保存されません）。");
if (provider === "gemini") {
const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:streamGenerateContent?alt=sse`, {
method: "POST",
headers: { "Content-Type": "application/json", "x-goog-api-key": key},
// API キーに「ウェブサイトの制限」があると、送り元のサイト名（リファラー）がないリクエストは拒否される。
// このページは既定でリファラーを送らないため、Gemini にだけサイトの名前（https://hm-cmed.github.io/ まで）を送る。
referrerPolicy: "origin",
body: JSON.stringify({
contents: [{ parts: [{ text: prompt}]}],
generationConfig: short ? { maxOutputTokens: 16 } : { responseMimeType: "application/json", temperature: 0.4},
}),
});
if (!r.ok) throw await apiError("Gemini", r);
return readSSE(r, (ev) => ((((ev.candidates || [])[0] || {}).content || {}).parts || []).map((x) => x.text || "").join(""));
}
if (provider === "openai") {
const body = short
? { model, stream: true, max_tokens: 16, messages: [{ role: "user", content: prompt}] }
: { model, stream: true, temperature: 0.4, response_format: { type: "json_object"}, messages: [{ role: "user", content: prompt}] };
const r = await fetch("https://api.openai.com/v1/chat/completions", {
method: "POST",
headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}`},
body: JSON.stringify(body),
});
if (!r.ok) throw await apiError("OpenAI", r);
return readSSE(r, (ev) => (((ev.choices || [])[0] || {}).delta || {}).content || "");
}
if (short) return callAnthropic(prompt, model, key, 16, false);
return callAnthropic(prompt, model, key, 4096, true);
}

/* Anthropic は返事を少しずつ受け取る（ストリーミング）。長い生成でも通信が途切れにくく、進み具合を表示できる。 */
async function callAnthropic(prompt, model, key, maxTokens, stream) {
const r = await fetch("https://api.anthropic.com/v1/messages", {
method: "POST",
headers: {
"Content-Type": "application/json", "x-api-key": key,
"anthropic-version": "2023-06-01",
"anthropic-dangerous-direct-browser-access": "true",
},
body: JSON.stringify({
model, max_tokens: maxTokens, stream,
messages: [{ role: "user", content: prompt}],
}),
});
if (!r.ok) throw await apiError("Anthropic", r);
if (!stream) {
const j = await r.json();
return j.content.map((b) => b.text || "").join("");
}
return readSSE(r, (ev) => (ev.type === "content_block_delta" && ev.delta && ev.delta.text) || "");
}

/* 短い問い合わせだけを送り、キー・モデル名・通信経路が使えるかを確かめる。 */
async function testConnection() {
const provider = $("provider").value;
const model = $("model").value.trim();
const key = $("apikey").value.trim();
if (!key) { $("status").textContent = "API キーを入力してください（キーは保存されません）。"; return; }
$("status").textContent = "接続を確かめています…";
try {
await callProvider("OK とだけ答えてください。", true);
$("status").textContent = `接続できました（${model}）。「問題を作る」に進めます。`;
} catch (e) {
showError(e);
}
}

function showError(e) {
const blocked = e instanceof TypeError || /Failed to fetch|NetworkError|Load failed/i.test(e.message || "");
$("status").textContent = blocked
? "通信が止められました（生成AIの API に届く前か、返事を受け取る途中）。所属先のネットワークやパソコンのセキュリティソフトが生成AIへの接続を制限している、拡張機能が止めている、通信が途中で切れた、といった原因が考えられます。まず「接続を確かめる」で、短い問い合わせが通るかを試してください。"
: `うまくいきませんでした: ${e.message}`;
}

/* build.py の照合のうち、ブラウザでできる範囲（形式・正答数・数字の一致）を先に通す。 */
function checkItems(items, cardsById) {
const nums = (s) => new Set(String(s || "").match(/\d+(?:\.\d+)?/g) || []);
const problems = [];
items.forEach((it, i) => {
const where = `${i + 1}問目`;
if (!Array.isArray(it.options) || it.options.length!== 5) problems.push(`${where}: 選択肢が5つではありません`);
const keys = (it.options || []).filter((o) => o.truth === it.ask);
if (keys.length!== 1) problems.push(`${where}: 正答が ${keys.length} つあります（1つでなければいけません）`);
const texts = new Set((it.options || []).map((o) => o.text));
if (texts.size!== (it.options || []).length) problems.push(`${where}: 同じ文の選択肢があります`);
for (const o of it.options || []) {
const card = cardsById.get(o.fact);
if (!card) { problems.push(`${where}: 事実カード ${o.fact} が材料にありません`); continue;}
const inCard = nums(card.statement + " " + card.condition);
for (const n of nums(o.text)) {
if (!inCard.has(n)) {
problems.push(`${where}: 数字「${n}」が事実カード ${o.fact} の主張文にありません${o.truth? "（正答側なので要確認）": "（誤答として意図した数字か要確認）"}`);
}
}
}
});
return problems;
}

async function generate() {
const status = $("status");
const cards = state.cards.filter((c) => state.selected.has(c.id));
if (!cards.length) { status.textContent = "先に「カードを選ぶ」で材料を選んでください。"; return;}
status.textContent = "生成しています…";
$("results").replaceChildren();
try {
const text = await callProvider(buildPrompt(cards, Number($("count").value)));
const parsed = JSON.parse(text.replace(/^```(?:json)?\s*|\s*```$/g, ""));
const items = parsed.items || [];
if (!items.length) throw new Error("問題が返ってきませんでした。モデル名とキーを確認してください。");
state.items = items;
const cardsById = new Map(state.cards.map((c) => [c.id, c]));
const problems = checkItems(items, cardsById);
renderResults(items, cardsById, problems);
$("download").hidden = false;
status.textContent = `生成しました（${items.length}問）。未監修の下書きです。`;
} catch (e) {
showError(e);
}
}

function renderResults(items, cardsById, problems) {
const box = $("results");
box.replaceChildren();
if (problems.length) {
const d = el("div", null, "notice");
d.appendChild(el("strong", "機械チェックで気になる点（監修で必ず確認してください）"));
const ul = el("ul");
for (const p of problems) ul.appendChild(el("li", p));
d.appendChild(ul);
box.appendChild(d);
}
items.forEach((it, i) => {
const sec = el("section", null, "demo-panel");
sec.appendChild(el("h3", `お試し問題 ${i + 1}（未監修）`));
sec.appendChild(el("p", it.stem));
const ol = el("ol");
for (const o of it.options || []) {
const li = el("li", o.text);
const card = cardsById.get(o.fact);
li.appendChild(el("br"));
li.appendChild(el("small", `根拠カード ${o.fact}${o.truth === it.ask? "／この選択肢が正答": ""}${card? `: ${card.statement}`: ""}`));
ol.appendChild(li);
}
sec.appendChild(ol);
box.appendChild(sec);
});
}

function toYaml(items) {
const q = (s) => JSON.stringify(String(s?? ""));
const lines = ["# お試し生成デモの下書き（未監修）。公式の問題集には自動で入りません。", "# 監修のうえで items/*.yaml に追加し、tools/build.py の照合を通してください。"];
items.forEach((it, i) => {
lines.push(`- id: Q-DEMO-${String(i + 1).padStart(3, "0")}`);
lines.push(`  ask: ${it.ask? "true": "false"}`);
lines.push(`  stem: ${q(it.stem)}`);
lines.push("  options:");
for (const o of it.options || []) lines.push(`    - {text: ${q(o.text)}, truth: ${o.truth? "true": "false"}, fact: ${o.fact}}`);
lines.push("  status: draft");
});
return lines.join("\n") + "\n";
}

function download(kind) {
const body = kind === "yaml"? toYaml(state.items): JSON.stringify({ items: state.items}, null, 2);
const a = document.createElement("a");
a.href = URL.createObjectURL(new Blob([body], { type: "text/plain;charset=utf-8"}));
a.download = kind === "yaml"? "demo_items.yaml": "demo_items.json";
a.click();
URL.revokeObjectURL(a.href);
}

init();
