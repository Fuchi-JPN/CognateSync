# 学習フラッシュカード(SRS) 仕様書

## 1. 目的とスコープ

間隔反復(SM-2 系)でカードを復習できる学習アプリケーション。デッキとカードの管理、復習セッション(表面→答え表示→4段階採点)、次回出題日の計算、復習状況の表示、永続化を備える。UIは日本語(翻訳対象)、コードと識別子は英語。外部サービス・外部ライブラリを使わない。

## 2. 画面

- デッキ一覧 `/`: デッキの一覧(カード数・復習待ち件数)、新規デッキ作成フォーム。
- デッキ詳細 `/decks/<id>`: カード一覧、カード追加フォーム、カード削除、復習への導線、統計(総カード数・今日の復習待ち・今日の復習回数)。
- 復習 `/decks/<id>/review`: 復習待ちのカードの表面を表示。答えを表示し、Again / Hard / Good / Easy で採点する。待ちがなければ完了メッセージ。

## 3. データモデル

- デッキ: id、name。
- カード: id、deck_id、front、back、ease(初期値 2.5)、interval_days(初期値 0)、repetitions(初期値 0)、due(YYYY-MM-DD、初期値は作成日)、created_at。
- 復習ログ: id、card_id、grade、reviewed_at(統計用)。
- SQLite テーブル `decks`、`cards`、`reviews`。

## 4. アルゴリズム(SM-2 系)

採点 grade は again / hard / good / easy のいずれか。

- again: repetitions を 0 にし、interval_days を 0 にし、ease を 0.2 減らす(下限 1.3)。due は今日。
- hard: repetitions を 1 増やし、interval_days を max(1, round(interval_days × 1.2)) にする(初回は 1)。ease は変えない。due は今日 + interval_days。
- good: repetitions を 1 増やし、interval_days は repetitions が 1 なら 1、2 なら 6、それ以降は round(interval_days × ease)。ease は変えない。due は今日 + interval_days。
- easy: repetitions を 1 増やし、interval_days を max(1, round(interval_days × ease × 1.3)) にする(初回は 4)。ease を 0.15 増やす。due は今日 + interval_days。
- 復習待ちは due が今日以前のカード。出題順は due の昇順、同じなら id の昇順。
- 復習ログを1回の採点ごとに記録する。

## 5. ルート

- `GET /`: デッキ一覧。
- `POST /decks`: デッキ作成(name)。
- `POST /decks/<int:deck_id>/delete`: デッキ削除(カードとログも削除)。
- `GET /decks/<int:deck_id>`: デッキ詳細。
- `POST /decks/<int:deck_id>/cards`: カード追加(front, back)。
- `POST /cards/<int:card_id>/delete`: カード削除。
- `GET /decks/<int:deck_id>/review`: 復習画面。
- `POST /decks/<int:deck_id>/review/show`: 答え表示(card_id)。
- `POST /decks/<int:deck_id>/review/grade`: 採点(card_id, grade)。終わったら復習画面へリダイレクト。

## 6. バリデーション

- デッキ名は空でないこと。
- カードの front と back は空でないこと。
- grade は again / hard / good / easy のいずれか。不正なら 400。
- 存在しないデッキ・カードは 404。
- 復習待ちがない状態で採点しようとしても 400。

## 7. 永続化

- すべてのデッキ・カード・復習ログを SQLite に保存し、再起動後も保持する。

## 8. 受入条件

- デッキを作成でき、空の名前は拒否される。
- カードを追加でき、front/back の空は拒否される。
- 新規カードは作成日が due なので復習待ちになる。復習画面で表面→答え→採点でき、採点後に due と interval が更新される。
- 採点ログが記録され、デッキ詳細の統計に反映される。
- 復習待ちがなくなると完了メッセージが表示される。
- カード・デッキの削除が反映される。

## 9. E2Eテストシナリオ

1. `/` でデッキを作成する。一覧に表示される。
2. デッキ詳細でカードを追加する。カード一覧に表示される。
3. 復習を開く。表面が表示される。答えを表示すると裏が表示され、採点ボタンが出る。
4. Good で採点する。復習待ちが減り、完了メッセージが表示される。
5. デッキ詳細の統計(総カード数・今日の復習回数)が更新されている。
6. 空の名前でデッキ作成、空の front でカード追加を行うと拒否される。

## 10. 非機能要件

- 360px 幅でもフォームと一覧が読める。
- デッキ作成フォームの name は `data-testid="deck-name"`、カード追加フォームの front/back は `data-testid="card-front"` / `data-testid="card-back"`、採点ボタンは `data-testid="grade-good"` などを持つ。
- メッセージ領域は `data-testid="message"` とする。
- 外部依存・CDN・外部画像を使わない。

## 11. メッセージ一覧(この順で登録する)

1. 「デッキを作成しました。」
2. 「カードを追加しました。」
3. 「カードを削除しました。」
4. 「表と裏を入力してください。」
5. 「デッキ名を入力してください。」
6. 「復習するカードがありません。」
7. 「採点しました。」
8. 「デッキを削除しました。」
