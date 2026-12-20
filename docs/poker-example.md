# CognateSync による日英ポーカーゲームの実装

**[日本語](#日本語) | [English](#english)**

> **日本語の指示書 → 英語で実装 → 英語版と日本語版のポーカーゲームが完成**

このページでは、CognateSync の実際の利用例として、**ヘッズアップ・テキサス・ホールデム(CPU 対戦)のポーカーゲーム**を取り上げます。日本語で書いた仕様書から始めて、英語の指示書を生成し、AI コーディングエージェントが英語で実装し、最終的に**英語版と日本語版の両方で遊べるゲーム**が完成するまでの流れを、画面キャプチャと短い解説で示します。

- 実装: `realistic_apps/realistic-poker/`(英語正本 L1)
- 仕様書: [`docs/m3/specs/realistic/poker.md`](docs/m3/specs/realistic/poker.md)
- 詳細レポート: [`docs/m3/poker_cognatesync_report.md`](docs/m3/poker_cognatesync_report.md)

---

## 日本語

### 全体の流れ

```mermaid
flowchart LR
  A[日本語の指示書] -->|cognatesync spec| B[英訳した指示書]
  B -->|AI エージェントが実装| C[英語ソース L1]
  C -->|cognatesync mirror / package| D[日本語訳したソース L3]
  C --> E[英語版ポーカーゲーム]
  D --> F[日本語版ポーカーゲーム]
```

1. **日本語の指示書**を書く(仕様書)
2. `cognatesync spec` で**英訳した指示書**を生成する
3. AI コーディングエージェントが**英語で実装**する(英語ソース L1)
4. `cognatesync mirror` / `package` で**日本語訳したソース**(L3)を生成する
5. 英語版・日本語版の**ポーカーゲームが完成**する

---

### 1. 日本語の指示書

![日本語の指示書](poker-example/spec-ja.png)

日本語で、目的・スコープ・画面・状態モデル・ルール・アルゴリズム・メッセージ一覧を書きます。この仕様書が CognateSync への入力になります。UI 文言は「」で囲み、メッセージカタログのキーとして自動登録されます。

---

### 2. 英訳した指示書

![英訳した指示書](poker-example/instructions-en.png)

`cognatesync spec --input docs/spec_ja.md` を実行すると、日本語の仕様書が**英語の実装手順書**(`docs/instructions.en.md`)に変換されます。同時に、UI 文言が英語と日本語のメッセージカタログに登録されます。AI エージェントはこの英語の手順書と `AGENTS.md` に従って実装します。

---

### 3. 英語ソースの冒頭

![英語ソースの冒頭](poker-example/source-en.png)

AI コーディングエージェントが、英語の指示書に従って**英語で実装**します。コメント・docstring・UI 文言はすべて英語で、UI 文言は `t("key")` 経由でメッセージカタログから取得します。これが英語正本(L1)です。

---

### 4. 日本語訳したソースの冒頭

![日本語訳したソースの冒頭](poker-example/source-ja.png)

`cognatesync mirror` と `cognatesync package` を実行すると、英語正本から**日本語訳したソース**(L3)が生成されます。docstring やコメントが日本語になり、UI 文言は日本語のメッセージカタログから取得されます。コードの構造(関数・変数・制御フロー)は英語正本と同一です。

---

### 5. 英語版ポーカーゲーム画面

![英語版ポーカーゲーム画面](poker-example/poker-en.png)

英語正本(L1)をそのまま起動した画面です。タイトル、メッセージ、ボタン、ヒント、ログがすべて英語で表示されます。ポット、スタック、フェーズ、ハンド番号、ボード、ホールカード、ヒント(勝率と推奨アクション)、アクションボタンが揃っています。

---

### 6. 日本語版ポーカーゲーム画面

![日本語版ポーカーゲーム画面](poker-example/poker-ja.png)

日本語訳したソース(L3)を起動した画面です。同じゲームが、タイトル・メッセージ・ボタン・ヒント・ログまで**すべて日本語**で表示されます。英語版と同じ操作で遊べます。

---

### まとめ

| 段階 | 成果物 | 生成方法 |
|---|---|---|
| 1 | 日本語の指示書 | 人が執筆 |
| 2 | 英訳した指示書 | `cognatesync spec` |
| 3 | 英語ソース(L1) | AI コーディングエージェントが実装 |
| 4 | 日本語訳したソース(L3) | `cognatesync mirror` / `package` |
| 5 | 英語版ポーカーゲーム | L1 を起動 |
| 6 | 日本語版ポーカーゲーム | L3 を起動 |

日本語で指示を書き、英語で実装し、最終的に**英語版と日本語版の両方のポーカーゲーム**が完成しました。英語正本は 1 つだけで、日本語版はそこから自動生成されます。

**日本語の解説はここまでです。[英語の解説へ進む](#english)**

---

## English

### Overview

```mermaid
flowchart LR
  A[Japanese specification] -->|cognatesync spec| B[English instructions]
  B -->|AI agent implements| C[English source L1]
  C -->|cognatesync mirror / package| D[Japanese source L3]
  C --> E[English poker game]
  D --> F[Japanese poker game]
```

1. Write a **Japanese specification**
2. Generate **English instructions** with `cognatesync spec`
3. An AI coding agent **implements in English** (English source L1)
4. Generate the **Japanese source** (L3) with `cognatesync mirror` / `package`
5. The **English and Japanese poker games** are ready

---

### 1. Japanese specification

![Japanese specification](poker-example/spec-ja.png)

The specification is written in Japanese: purpose, scope, screens, state model, rules, algorithms, and the message list. It is the input to CognateSync. UI messages are quoted with 「」 and registered automatically as message catalog keys.

---

### 2. English instructions

![English instructions](poker-example/instructions-en.png)

Running `cognatesync spec --input docs/spec_ja.md` converts the Japanese specification into **English implementation instructions** (`docs/instructions.en.md`). The UI messages are registered in both the English and Japanese message catalogs. The AI agent implements from these instructions and `AGENTS.md`.

---

### 3. Beginning of the English source

![Beginning of the English source](poker-example/source-en.png)

The AI coding agent **implements in English** following the English instructions. Comments, docstrings, and UI text are all English, and UI text is resolved through `t("key")` from the message catalog. This is the authoritative English source (L1).

---

### 4. Beginning of the Japanese source

![Beginning of the Japanese source](poker-example/source-ja.png)

Running `cognatesync mirror` and `cognatesync package` generates the **Japanese source** (L3) from the English source. Docstrings and comments become Japanese, and UI text comes from the Japanese message catalog. The code structure (functions, variables, control flow) is identical to the English source.

---

### 5. English poker game screen

![English poker game screen](poker-example/poker-en.png)

The English source (L1) running as-is. Title, messages, buttons, hints, and log are all in English. Pot, stacks, phase, hand number, board, hole cards, hints (equity and recommended action), and action buttons are all present.

---

### 6. Japanese poker game screen

![Japanese poker game screen](poker-example/poker-ja.png)

The Japanese source (L3) running. The same game is displayed **entirely in Japanese**, including title, messages, buttons, hints, and log. It plays exactly like the English version.

---

### Summary

| Step | Artifact | How it is produced |
|---|---|---|
| 1 | Japanese specification | Written by a person |
| 2 | English instructions | `cognatesync spec` |
| 3 | English source (L1) | Implemented by an AI coding agent |
| 4 | Japanese source (L3) | `cognatesync mirror` / `package` |
| 5 | English poker game | Run L1 |
| 6 | Japanese poker game | Run L3 |

We wrote the instructions in Japanese, implemented in English, and ended up with **both an English and a Japanese poker game**. There is only one English source; the Japanese version is generated from it automatically.

**[Back to the top](#cognatesync-による日英ポーカーゲームの実装) | [日本語](#日本語)**
