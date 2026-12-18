"""三言語の自主練習と作問の動作確認。"""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import expect, sync_playwright


def check(browser, url):
    page = browser.new_page(viewport={"width": 360, "height": 760})
    page.set_default_timeout(5000)
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: requests.append(r.url))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def last():
        return page.evaluate("JSON.parse(localStorage.getItem('crmcq.practice.session'))")

    page.goto(url)
    expect(page.locator(".topic")).to_have_count(181)
    assert page.locator(".topic input:disabled").count() == 0
    fits()
    page.locator("#field").select_option("看護")
    click("選択解除")
    page.locator('input[value="AG"]').check()
    click("練習を始める")
    expect(page.locator(".option")).to_have_count(5)
    item = last()["order"][0]
    assert item["id"].startswith("AG-")
    key = item["ids"].index(item["id"])
    page.locator(".option").nth(key).click()
    for lang in ("en","ko","ja"):
        page.locator("#language").select_option(lang)
        expect(page.locator(".option[aria-pressed=true]")).to_have_count(1)
        assert last()["order"][0]["ids"] == item["ids"]
        fits()
    click("解答を確認")
    expect(page.locator(".pass")).to_be_visible()
    expect(page.locator(".proof")).to_have_count(5)
    page.locator("#language").select_option("ko")
    expect(page.locator(".pass")).to_be_visible()
    click("다음 문제")
    page.locator(".option").first.click()
    click("정답 확인")
    click("결과 보기")
    expect(page.locator("h1")).to_have_text("자율 연습 결과")
    page.reload()
    expect(page.locator("#language")).to_have_value("ko")
    page.locator("#language").select_option("en")
    click("Create a question")
    expect(page.locator("#edit-field")).to_be_visible()
    # すべての分野で自動作成し、下書きを試答。
    page.on("dialog", lambda dialog: dialog.accept())
    for i,code in enumerate(["AR","NA","KN","OE","JK","AA","SU","TU","VB","ME","EB"]):
        field = page.evaluate("c=>MCQ_INDEX.catalog[c].fields[0]", code)
        page.locator("#edit-field").select_option(field)
        expect(page.locator("#edit-field")).to_have_value(field)
        page.locator("#edit-topic").select_option(code)
        expect(page.locator("#edit-topic")).to_have_value(code)
        click("Generate a question for this topic")
        page.wait_for_function("k=>JSON.parse(localStorage.getItem('crmcq.practice.draft.en'))?.options.some(x=>x.id.startsWith(k+'-'))",arg=code)
        expect(page.locator(".author-option strong").filter(has_text=code + "-").first).to_be_visible()
        expect(page.locator(".author-option")).to_have_count(5)
        fits()
        click("Try this draft")
        expect(page.locator(".option")).to_have_count(5)
        page.locator(".option").first.click()
        click("Check answer")
        expect(page.locator(".proof")).to_have_count(5)
        fits()
        click("Back to draft")
    # 実際の配信用ファイルを全件照合。領域ごとの候補から5肢を生成できる。
    counts = page.evaluate("""async () => {
      const sets = new Map();
      const original = window.PRACTICE_REGISTER;
      window.PRACTICE_REGISTER = (i, version, rows) => sets.set(i,{version,rows});
      const topics = Object.values(PRACTICE.index);
      for (const i of new Set(topics.map(c=>c.bundle))) {
        const script = document.createElement('script');
        script.src = 'data/questions/practice/'+i+'.js';
        await new Promise((resolve,reject)=>{
          script.onload=resolve; script.onerror=reject; document.head.append(script);
        });
      }
      window.PRACTICE_REGISTER=original;
      for (const topic of topics) {
        const data=sets.get(topic.bundle);
        if (data.version!==topic.version) throw Error('version');
        for (const id of topic.ids) {
          const r=data.rows[id];
          if (!r.statement || !r.source) throw Error(id);
          for (const lang of ['ja','en','ko']) for (const side of [0,1]) {
            const options=Object.values(data.rows).map(o=>o[lang][side]);
            if(!r[lang][side] || new Set(options).size < 5 ||
               options.filter(x=>x===r[lang][side]).length!==1) throw Error(id);
          }
        }
      }
      return [topics.length, topics.flatMap(x=>x.ids).length, topics.reduce((s,x)=>s+x.cards,0)];
    }""")
    print("topics, concepts, cards", counts)
    assert counts[0] >= 181 and counts[1] >= 217
    assert not errors, errors
    assert all(r.startswith(url) for r in requests)
    print("181 topics / 9 fields / creation / JA EN KO / switching / 360px / same origin OK")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            check(browser, f"http://127.0.0.1:{server.server_port}/")
            browser.close()
        server.shutdown()
