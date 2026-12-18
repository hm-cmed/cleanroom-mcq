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
    fields = page.locator("#practiceField option").evaluate_all("es => es.map(e=>e.value)")
    assert set(fields) == {"医学","看護","理学療法","作業療法","柔道整復","あはき","視能訓練","医療者教育","EBM"}
    seen = set()
    for field in fields:
        page.locator("#practiceField").select_option(field)
        codes = page.locator("input[name=domain]").evaluate_all("es=>es.map(e=>e.value)")
        assert codes, field
        seen.update(codes)
        if field in ("理学療法", "作業療法"):
            assert {"RB","RM"}.issubset(codes)
        expect(button("練習を始める")).to_be_enabled()
        expect(page.locator("#practiceType option[value=case]")).to_contain_text("5問")
        fits()
    assert len(seen) == 181
    page.locator("#practiceField").select_option("医学")
    page.locator("#practiceType").select_option("original")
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
    assert len(order) == len(set(order)) == 5 and all(q.startswith("Q-") for q in order)
    assert page.evaluate("""ids => ids.every(id =>
        MCQ_INDEX.catalog[id.split('-')[1]].fields.includes('医学'))""", order)
    # 領域ファイルの読み込みに失敗しても、前の記録は消さずに再試行できる。
    page.goto(url + "#/")
    button("続きから解く").wait_for()
    page.reload()
    page.locator("#practiceType").select_option("original")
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
    # 各分野の場面問題を実際の画面で解答し、5肢の出典まで確認。
    for field in fields:
        page.goto(url + "#/")
        page.locator("#practiceField").select_option(field)
        page.locator("#practiceType").select_option("case")
        page.locator("#shuffle").uncheck()
        button("練習を始める").click()
        expect(page.locator(".option")).to_have_count(5)
        expect(page.locator(".question .qid")).to_have_count(0)
        fits()
        page.locator(".option").first.click()
        button("解答する").click()
        expect(page.locator(".explain .source")).to_have_count(5)
        expect(page.locator(".explain")).not_to_contain_text("誤った記述")
        fits()
        print(field, page.locator(".qid").inner_text(), "OK")

    # 従来の記録形式で新しい問題を再開。正解・不正解・解き直しを確認。
    page.goto(url + "#/")
    page.locator("#practiceField").select_option("看護")
    button("選択を解除").click()
    page.locator('input[value="AG"]').check()
    page.locator("#shuffle").uncheck()
    button("練習を始める").click()
    expect(page.locator(".option")).to_have_count(5)
    page.get_by_role("radio", name="フレイル", exact=False).click()
    button("解答する").click()
    expect(page.locator(".feedback.ok")).to_be_visible()
    choices = page.locator(".option").all_inner_texts()
    page.reload()
    expect(page.locator(".feedback.ok")).to_be_visible()
    assert page.locator(".option").all_inner_texts() == choices
    button("次の問題へ").click()
    page.locator(".option").first.click()
    button("解答する").click()
    expect(page.locator(".explain .source")).to_have_count(5)
    button("結果を見る").click()
    expect(page.locator(".review .explain li")).to_have_count(10)
    expect(page.locator("body")).not_to_contain_text("（未設定）")
    button("同じ問題をもう一度").click()
    expect(page.locator(".option")).to_have_count(5)
    page.locator(".option").filter(has_not_text="フレイル").first.click()
    button("解答する").click()
    expect(page.locator(".feedback.ng")).to_be_visible()
    button("次の問題へ").click()
    page.locator(".option").first.click()
    button("解答する").click()
    button("結果を見る").click()
    page.get_by_role("button", name="問を解き直す").click()
    expect(page.locator(".option")).to_have_count(5)

    # 全組の実ファイルを読み込み、選択肢と根拠・正答を照合。
    counts = page.evaluate("""async () => {
      const api = window.STANDARD_PRACTICE;
      const items = await Promise.all(api.items.map(api.load));
      if (new Set(items.map(x=>x.id)).size !== items.length) throw Error('duplicate');
      const counts = {};
      for (const it of items) {
        const ids = it.options.map(o=>o.fact);
        if (!it.stem || new Set(ids).size !== 5 || ids[it.key] !== it.fid ||
            !it.fid.startsWith(it.domain+'-') || it.status !== 'draft') throw Error(it.id);
        for (const o of it.options) {
          if (!o.card.statement || !o.card.source) throw Error(o.fact);
          if (it.kind === 'case') {
            const nums = (o.text + (o.fact === it.fid ? it.stem : '')).match(/[0-9]+/g) || [];
            if (nums.some(n=>!o.card.statement.includes(n))) throw Error(o.fact);
          }
        }
        counts[it.kind] = (counts[it.kind] || 0) + 1;
      }
      return counts;
    }""")
    print("All additional items validated", counts)
    assert counts["case"] == 45 and counts["term"] == counts["clue"] >= 217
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
