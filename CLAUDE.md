# CLAUDE.md — クリーンルーム5択ドリル

事実カード（hm-cmed/cleanroom-facts）から作った5択問題を、ブラウザだけで解答・自動採点・解説するサイト。利用者も保守する人も、プログラミングの初心者を想定する。

## 多職種の自主練習

- `index.html` は日英韓の自主練習・作問（`js/practice.js`、`js/i18n.js`）。従来版は `standard.html`。両方で外部通信を禁止する。
- `practice/` の対訳と関連領域グループを `tools/practice.py` が照合し、`data/questions/practice/` に出力する。原文の変更時は古い項目の出題を止め、数値の不一致ではビルドを止める。カードの原文は要点と区別して表示する。
- 2026-12-18の作成者確認（全カード出典照合済み、状態欄の更新待ち）は事実票の版 `3997200` に限定して表示。従来の問題の照合ルールと監修情報は変更しない。自己学習の下書きを監修済みと扱わない。ブラウザテストに `python tests/trilingual.py` を含める。

## 構成

- ビルド不要の静的ファイル（`index.html`、`js/app.js`、`js/config.js`、`css/style.css`、`data/questions/`）を GitHub Pages で公開する。
- 問題の原本は `items/<接頭辞>.yaml`。`python tools/build.py` で事実票と照合し、`data/questions/` を作る。`data/questions/` は手で書き換えない。
- `data/questions/index.js` は領域ごとの件数・監修済みの数と選定用の索引。問題本文と根拠は `data/questions/<接頭辞>.js` に分け、出題・再開時に必要なものだけ同一サイトの script として読み込む。ビルドと監修反映の両方でフォルダごと更新する。
- 分野は `tools/build.py` の `practice_fields` で分類する。学年別の選定・不足分の補充は医学限定。PT・OT共通は両方に表示する。既存の消化器40問は ES・GD・IN・LV の各001〜010を使用済み。
- 変更時は `python tools/build.py` と、Chrome・Playwright がある環境で `python tests/domain_browser.py` を実行する。

## 守ること

1. 問題文・選択肢・解説の根拠は事実カードだけ。教科書・ガイドライン・国試過去問の文章を写さない。
2. 事実カードの主張文と数値をこのレポジトリで書き換えない。直す必要があれば cleanroom-facts 側で直す。
3. 正しい選択肢の数字は、根拠カードの数字と一致させる。照合（`tools/build.py` の `check`）のルールを緩める変更は、理由を README に書く。
4. `status: approved`、`reviewer`、`reviewed_at`、`reviewed_hash` は人間（監修者）だけが付ける。GitHub の監修フォーム（`.github/ISSUE_TEMPLATE/`）から監修者が送った内容を、`tools/apply_github_review.py` が転記する。手で書かない。
5. 一度付けた問題IDは使い回さない。廃止は `status: retired`。
6. 解答の記録を外部に送る機能を足さない。CSP の `connect-src 'none'` を外さない。`innerHTML` を使わない。
   - 例外：お試し生成デモ（`demo.html`）だけは、利用者が選んだ生成AIの API（Google・OpenAI・Anthropic）への接続を許可する（2026-12-06 三原の決定）。本体（`index.html`）の CSP は変えない。デモでも解答の記録は送らず、API キーは保存しない。デモで作った問題は未監修の下書きで、`items/` には自動で入れない。
7. 画面の文言は平易な日本語にする。
8. 学年別の配分の重み（`tools/curriculum.py` の LEVEL_W・CORE_W・KOKUSHI_TO_CORE）は当サイトの仮定。変えるときは理由を README に書く。ブループリントと出題基準の数値は事実票の `data/curriculum/` だけを使い、このレポジトリに写さない。
