"""ブラウザで領域選択・遅延読み込み・従来の保存形式を確認する（Chrome、Playwright）。"""
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check(browser, url):
    origin = url
    url += "standard.html"
    page = browser.new_page(viewport={"width": 360, "height": 800})
    page.set_default_timeout(5000)
    errors, requests = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda req: requests.append(req.url))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" and "net::ERR_FAILED" not in msg.text else None)

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def parts():
        return {urlsplit(u).path.split("/")[-1] for u in requests if "/data/questions/" in u}

    page.goto(url)
    fits()
    assert parts() == {"index.js"}
    assert page.locator("#practiceField option").count() >= 9
    page.locator("#practiceField").select_option("看護")
    if not page.locator("input[name=domain]").count():
        expect(button("練習を始める")).to_be_disabled()
        expect(page.locator(".tally")).to_contain_text("準備中")
    fits()
    page.locator("#practiceField").select_option("医学")
    button("選択を解除").click()
    expect(button("練習を始める")).to_be_disabled()
    for code in ("LV", "ES"):
        page.locator(f'input[name=domain][value="{code}"]').check()
    expect(page.locator(".tally")).to_contain_text("2領域")
    assert parts() == {"index.js"}
    page.locator("#shuffle").uncheck()
    button("練習を始める").click()
    expect(page.locator(".option")).to_have_count(5)
    assert parts() == {"index.js", "ES.js", "LV.js"}
    fits()
    expect(page.locator(".question .tag.light")).to_have_count(0)
    page.locator(".option").first.click()
    button("解答する").click()
    expect(page.locator(".explain li")).to_have_count(5)
    expect(page.locator(".explain .source")).to_have_count(5)
    fits()
    key = "crmcq.session.v1"
    saved = page.evaluate("key => localStorage.getItem(key)", key)
    session = json.loads(saved)
    assert {qid.split("-")[1] for qid in session["order"]} == {"LV", "ES"}
    page.goto(url + "#/")
    button("続きから解く").wait_for()
    requests.clear()
    page.reload()
    assert parts() == {"index.js"}
    button("続きから解く").click()
    expect(page.locator(".explain li")).to_have_count(5)
    assert parts() == {"index.js", "ES.js", "LV.js"}
    button("次の問題へ").click()
    button("中断して成績を保存する").click()
    button("はじめの画面へ").click()
    fits()

    # 同じ保存形式を別のブラウザコンテキストに読み込み、正誤を再計算。
    other = browser.new_page()
    other.on("request", lambda req: requests.append(req.url))
    other.on("pageerror", lambda e: errors.append(str(e)))
    other.goto(url)
    other.locator("#resumeFile").set_input_files({
        "name": "session.json", "mimeType": "application/json",
        "buffer": json.dumps({"format": "crmcq-session", "session": session}).encode(),
    })
    expect(other.locator(".explain li")).to_have_count(5)
    assert other.locator(".qid").inner_text() == session["order"][0]
    other.close()

    page.locator("#planN").fill("5")
    button("問題セットを作る").click()
    fits()
    button("この内容で始める").click()
    expect(page.locator(".option")).to_have_count(5)
    order = page.evaluate("key => JSON.parse(localStorage.getItem(key)).order", key)
    assert len(order) == len(set(order)) == 5
    assert page.evaluate("""ids => ids.every(id =>
        MCQ_INDEX.catalog[id.split('-')[1]].fields.includes('医学'))""", order)
    # 領域ファイルの読み込みに失敗しても、前の記録は消さずに再試行できる。
    page.goto(url + "#/")
    button("続きから解く").wait_for()
    page.reload()
    before = page.evaluate("key => localStorage.getItem(key)", key)
    button("選択を解除").click()
    page.locator('input[name=domain][value="GD"]').check()
    page.locator("#count").select_option("5")
    page.locator("#shuffle").uncheck()
    page.locator('input[name=feedback][value=end]').check()
    page.route("**/GD.js?*", lambda route: route.abort(), times=1)
    button("練習を始める").click()
    button("もう一度読み込む").wait_for()
    assert page.evaluate("key => localStorage.getItem(key)", key) == before
    button("もう一度読み込む").click()
    for i in range(5):
        expect(page.locator(".option")).to_have_count(5)
        expect(page.locator(".question .tag.light")).to_have_count(0)
        expect(page.locator(".explain")).to_have_count(0)
        if page.locator(".stem").inner_text().endswith("誤っているのはどれか。"):
            expect(page.locator(".negative")).to_have_text("誤っている")
        page.locator(".option").first.click()
        button("解答する").click()
    expect(page.locator(".review .explain li")).to_have_count(25)
    fits()
    print("Failed load / retry / deferred feedback: OK")
    assert not errors, errors
    assert all(u.startswith(origin) for u in requests), requests
    print("360px / delayed loading / scoring / resume / grade plan / same origin: OK")
    page.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), SimpleHTTPRequestHandler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            check(browser, f"http://127.0.0.1:{server.server_port}/")
            browser.close()
        server.shutdown()
