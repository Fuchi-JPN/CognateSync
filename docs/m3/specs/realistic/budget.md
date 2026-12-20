# 家計簿・予算管理 仕様書

## 1. 目的とスコープ

日々の収入・支出を記録し、月ごとの集計・カテゴリ別の内訳・予算に対する超過警告を確認できる家計簿アプリケーション。取引の登録・編集・削除、月・カテゴリ・種別による絞り込み、月間予算の設定、CSV のエクスポートとインポート、永続化を備える。UIは日本語(翻訳対象)、コードと識別子は英語。外部サービス・外部ライブラリを使わない。

## 2. 画面

- ダッシュボード `/`: 対象月(クエリ month=YYYY-MM、既定は当月)の収入合計・支出合計・収支、カテゴリ別支出、予算に対する超過警告、直近の取引。
- 取引一覧 `/transactions`: 月・カテゴリ・種別で絞り込んだ取引一覧、新規登録・編集・削除への導線。
- 取引登録 `/transactions/new`(GET/POST)、取引編集 `/transactions/<id>/edit`(GET/POST)。
- 予算 `/budgets`: 対象月のカテゴリ別予算の一覧と設定フォーム。
- CSV エクスポート `GET /export.csv`、CSV インポート `POST /import`(multipart のファイルフィールド名は `file`)。

## 3. データモデル

- 取引: id、date(YYYY-MM-DD)、category(food/transport/housing/entertainment/other のいずれか)、amount(1以上の整数、円)、kind(income/expense)、note(任意文字列)。
- 予算: month(YYYY-MM)、category、amount(0以上の整数)。month と category の組で一意。
- SQLite テーブル `transactions` と `budgets`。

## 4. 機能要件

- ダッシュボード: 対象月の取引から income 合計、expense 合計、収支(income − expense)を計算する。カテゴリごとの支出合計を表示する。予算が設定されたカテゴリについて、支出合計が予算を超えたら超過警告を表示する。
- 取引一覧: month(YYYY-MM)、category、kind のクエリで絞り込める。日付の降順、同日は id の降順で表示する。
- 取引の登録・編集: バリデーションを通った場合のみ保存する。編集では対象が存在しない場合 404 とする。
- 削除: 確認ページは設けず、POST で削除して一覧へ戻る。
- 予算: 対象月とカテゴリの予算を登録・更新する。amount は 0 以上。
- CSV エクスポート: ヘッダ `date,category,amount,kind,note` と全取引を CSV で返す(UTF-8)。
- CSV インポート: 同じヘッダの CSV を受け取る。すべての行が正しい場合のみ全件登録し、1行でも不正なら何も登録せずエラーメッセージを表示する。

## 5. ルート

- `GET /`: ダッシュボード(month クエリ)。
- `GET /transactions`: 取引一覧(month, category, kind クエリ)。
- `GET/POST /transactions/new`: 取引登録。
- `GET/POST /transactions/<int:tx_id>/edit`: 取引編集。
- `POST /transactions/<int:tx_id>/delete`: 取引削除。
- `GET/POST /budgets`: 予算一覧と設定(month, category, amount)。
- `GET /export.csv`: CSV エクスポート。
- `POST /import`: CSV インポート。

## 6. バリデーション

- amount は1以上の整数。不正ならエラーメッセージを表示し保存しない。
- date は YYYY-MM-DD の実在する日付。不正ならエラーメッセージを表示し保存しない。
- category は food / transport / housing / entertainment / other のいずれか。
- kind は income / expense のいずれか。
- 予算の amount は0以上の整数。
- 取引が存在しない編集・削除は 404。

## 7. 永続化

- すべての取引と予算を SQLite に保存し、再起動後も保持する。

## 8. 受入条件

- 取引を登録すると一覧とダッシュボードの合計に反映される。
- 不正な金額・日付・カテゴリは拒否される。
- 編集・削除が反映される。
- 予算を設定し支出が予算を超えると超過警告が表示される。
- CSV エクスポートに登録済みの取引が含まれ、インポートで取り込める。不正な CSV は取り込まれない。
- 対象月・カテゴリ・種別での絞り込みが正しく動く。

## 9. E2Eテストシナリオ

1. `/transactions/new` を開き、当月の日付で expense 500 food を登録する。一覧に表示される。
2. ダッシュボード `/` で支出合計に 500 が反映される。
3. `/budgets` で当月 food の予算を 300 に設定する。ダッシュボードに超過警告が表示される。
4. `/export.csv` を取得すると、登録した取引の行が含まれる。
5. CSV ファイル(2行)を `/import` にアップロードすると、取り込みメッセージが表示され件数が増える。
6. 不正な金額の取引登録は拒否され、件数が変わらない。
7. 取引を編集・削除すると一覧と合計に反映される。

## 10. 非機能要件

- 360px 幅でも一覧とフォームが読める。
- フォーム項目は `name` 属性(date, category, amount, kind, note)を持ち、テスト用に `data-testid` を付ける(例: `summary-income`、`summary-expense`、`summary-balance`、`budget-warning`、`transaction-row`)。
- メッセージ領域は `data-testid="message"` とする。
- 外部依存・CDN・外部画像を使わない。

## 11. メッセージ一覧(この順で登録する)

1. 「取引を登録しました。」
2. 「取引を更新しました。」
3. 「取引を削除しました。」
4. 「金額は1以上の整数で入力してください。」
5. 「日付を入力してください。」
6. 「カテゴリを選択してください。」
7. 「予算を保存しました。」
8. 「予算を超えています。」
9. 「取引がありません。」
10. 「CSVを読み込みました。」
11. 「CSVの形式が正しくありません。」
