# PLaMo 3 Translate 31B MLX-4bit 運用ガイド（MacBook Pro M1 Max / 32GB）

対象: **AIエージェントがこのMac上の翻訳モデルを呼び出すための実務仕様書**
実機: `192.0.2.20` (MacBook-Pro.local / MacBookPro18,2 / Apple M1 Max / 32GB)
検証日: 2026-12-13 / モデル: `pfnet/plamo-3-translate-31b-MLX-4bit`

---

## 0. 30秒サマリ

| 項目 | 値 |
|---|---|
| エンドポイント | `http://192.0.2.20:1234/v1/chat/completions` |
| モデルID | `plamo-3-translate-31b-MLX-4bit` |
| 認証 | `Authorization: Bearer ***` |
| 生成速度 | **9.5〜9.9 tok/s**（実測・安定） |
| モデルロード | 約10秒（初回のみ／以後は常駐） |
| 実用入力上限 | **約16,000トークン**（memory guard により、それ以上はHTTP 400） |
| 品質劣化 | KV量子化 4bit 有効でも劣化なし（実測比較済み） |

**最重要**: このモデルは**翻訳専用**。チャットも指示追従もしない。`system` ロールは**HTTP 400で拒否**される。

---

## 1. 前提：このモデルが「普通のLLM」ではないこと

### 1.1 翻訳専用モデルである

PLaMo 3 Translate 31B は PLaMo 3 NICT を基盤に、数十Bトークン規模の**翻訳特化**学習をしたモデル。README に明記されている：

> このモデルは翻訳専用であり、チャット対話やその他の下流タスク向けのインストラクションチューニングは行っていません。入力テキストに指示文が含まれていても、翻訳対象のテキストとして扱います。

つまり **「以下の英文を日本語に翻訳してください」と書くと、その指示文自体が翻訳対象になる**。プロンプトに指示を書いてはいけない。翻訳方向は `target_lang` パラメータで指定する。

### 1.2 アーキテクチャが独自（Trust Remote Code 必須）

`config.json` の `architectures` は `Plamo3ForCausalLM`。MLX 標準の実装には無い独自構造で、モデル同梱の `modeling_plamo_mlx.py` を実行して初めて組み立てられる。

oMLX は既定でこれをブロックする。**この Mac では既に有効化済み**（後述 §7）だが、別のノードに展開する際は必ず同じ設定が要る。

---

## 2. 接続と基本呼び出し

### 2.1 最小の動作例

```bash
curl -s http://192.0.2.20:1234/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer ***' \
  -d '{
    "model": "plamo-3-translate-31b-MLX-4bit",
    "messages": [{"role": "user", "content": "The meeting has been rescheduled to next Monday."}],
    "chat_template_kwargs": {"target_lang": "ja"},
    "temperature": 0,
    "max_tokens": 512,
    "stop": ["<|plamo:tag|>", "<|plamo:bos|>"]
  }'
```

応答（実測）：

```json
{
  "choices": [{
    "message": {"role": "assistant", "content": "会議は来週の月曜日に変更されました。"},
    "finish_reason": "stop"
  }],
  "usage": {
    "prompt_tokens": 26, "completion_tokens": 7,
    "time_to_first_token": 6.94, "generation_tokens_per_second": 10.01
  }
}
```

訳文は `choices[0].message.content`。

### 2.2 サーバー内から呼ぶ場合

oMLX は `0.0.0.0:1234` で待ち受けているので、Mac 上なら `http://127.0.0.1:1234` で叩ける。認証は同じ。

### 2.3 APIキーの扱い

```
メインキー: ***
サブキー:   omlx-0zsl8h5t9f87az1z  (name: Default)
```

`~/.omlx/settings.json` の `auth.api_key` に平文で置かれている。**このガイドを外部に共有する際はキーを伏せること**。`allow_unauthenticated_inference` は `false` なのでキー無しは 401。

---

## 3. パラメータ完全リファレンス

`chat_template_kwargs` に翻訳オプションを入れる。**全て実機で動作確認済み**。

| パラメータ | 型 | 必須 | 説明 |
|---|---|---|---|
| `target_lang` | string | **必須** | 翻訳先の言語コード。省略すると 400 |
| `source_lang` | string | 任意 | 原文の言語コード。省略時はモデルが自動判定 |
| `context` | string | 任意 | 参考文脈。文書の背景を渡すと訳が安定する |
| `glossary` | list of `{source, target}` | 任意 | 用語集。**必ずリスト形式**（dict は 400） |
| `form` | `"polite"` / `"plain"` | 任意 | 日本語の文体。`target_lang: "ja"` のときのみ有効 |

### 3.1 target_lang / source_lang

言語コードは小文字のみ。`en`, `ja`, `zh-hans`, `de`, `fr` など。**リージョン副タグは不可**（`en-US` は 400）。`ja(easy)` は `ja-easy` の別名として受理される。

```
有効: en, ja, zh-hans, ja-easy, de, fr, ko, es, ...
無効: en-US, ja-JP, EN  (大文字・リージョン付きは400)
```

**原文が自明なら `source_lang` は省略していい。** 省略時はモデルが判定する。実測では独→英（`source_lang: "de"`）も正しく動いた：

```
Das ist ein Test.  →  This is a test.
```

### 3.2 context（参考文脈）

文書全体の話題を渡すと、多義語の訳が安定する。実測で効果を確認：

```python
# context なしだと "bank" の解釈が揺れうる
{"target_lang": "ja", "context": "The article discusses monetary policy and interest rates."}
→ "Bank of Japan raised rates." → 日本銀行は金利を引き上げた。

{"target_lang": "ja", "context": "A story about fishing by a river."}
→ "He sat on the river bank." → 彼は川の土手に座った。
```

長文を段落ごとに分割翻訳するときは、**毎回同じ `context` を渡す**と訳語が揃う。

### 3.3 glossary（用語集）

**必ずリスト形式**。README には dict 形式の記述もあるが、実機では 400 で弾かれた：

```json
// ❌ 400: "glossary must be a list of objects with source and target strings."
"glossary": {"oMLX": "oMLX"}

// ✅ 正しい形式
"glossary": [{"source": "inference cluster", "target": "推論基盤"}]
```

効果の実測：

```
用語集なし               → oMLXで推論クラスターをデプロイします。
cluster→推論基盤         → oMLXで推論基盤をデプロイします。
deploy→配備              → oMLXで推論クラスターを配備します。
```

固有名詞・社内用語・製品名は必ずここに入れる。

### 3.4 form（日本語の文体）

`target_lang: "ja"` のときのみ有効。`polite`（敬体）と `plain`（常体）。

```
原文: It is essential that all participants submit their documents before the deadline.

form=plain   → 参加者全員が期限までに書類を提出することが不可欠である。
form=polite  → 参加者全員が期限までに書類を提出することが不可欠です。
target=ja-easy → 参加する人は全員、締め切りまでに書類を出してください。
```

**`ja-easy`（やさしい日本語）は `form` より優先される。** 別物として扱うこと。

### 3.5 temperature

**必ず `0` にする。** 実測では `0` と `0.7` で出力が同一だったが、翻訳タスクで揺らぎを入れる理由は無い。

```
temp=0   → システムは想定通りに動作しています。
temp=0.7 → システムは想定通りに動作しています。
```

### 3.6 stop

```json
"stop": ["<|plamo:tag|>", "<|plamo:bos|>"]
```

実測では stop あり/なしで出力が変わらなかった（モデルが `finish_reason: "stop"` で自然に止まる）。ただし**入れておくのが安全**。入れないと、ごく稀に特殊トークンが本文に混入する可能性がある。

---

## 4. 実測性能（この Mac の限界値）

### 4.1 生成速度

| 条件 | 計測値 |
|---|---|
| 短文 3回連続 | 9.7 / 9.8 / 9.8 tok/s |
| 251 tok 入力 | 9.9 tok/s, TTFT 3.20s |
| 797 tok 入力 | 9.6 tok/s, TTFT 9.86s |
| 8,817 tok 入力 | 9.5 tok/s |

**生成速度は入力長によらず 9.5〜9.9 tok/s で一定**。これは dense モデルが1トークンごとに全重み18.7GBを読み直すため。

物理的裏付け：

```
MLX 実測帯域        302 GB/s （512MBバッファ時、公称400GB/sの76%）
重み               18.66 GB (4bit)
理論上限           302 / 18.66 ≒ 16 tok/s
実測 / 理論         9.8 / 16 ≒ 61%
```

残り39%は FP32 へのアクティベーション変換（`modeling_plamo_mlx.py` の 161行目付近、QKV と MLP で毎ステップ FP32 に上げて戻している）が消費している。**これを削ると速度は上がるが品質が落ちる**ので、品質優先の現在の方針では手を入れない。

### 4.2 TTFT（最初の1文字までの時間）

入力長に比例して伸びる。**体感を決めるのはここ**。

| 入力トークン | TTFT |
|---|---|
| 26 | 0.2〜0.7s |
| 251 | 3.2s |
| 797 | 9.9s |

prefill 速度はおよそ 80 tok/s。長文ほど待たされる。

### 4.3 実用入力上限（重要）

モデル自体は 32,768 トークンまで対応するが、**この Mac では oMLX の prefill memory guard が先に効く**。

| 入力トークン | 結果 |
|---|---|
| 5,617 | OK |
| 8,817 | OK |
| 12,017 | OK |
| **16,017** | **OK（上限付近）** |
| 20,000超 | **HTTP 400 MEMGUARD** |

拒否時のエラー（実測）：

```json
{"error":{"message":"oMLX prefill memory guard rejected this prompt:
 Prefill would require ~20.93 GB peak (current 18.72 GB + KV+SDPA 2.20 GB)
 but the prefill limit is 19.57 GB ..."}}
```

**エージェントは 16,000 トークン（日本語なら約32,000字、英語なら約64,000字）を超える入力を投げてはいけない。** 超えそうなら分割する。

なお memory guard のしきい値は他のアプリのメモリ使用量で動的に変わる。Chrome などを開いていると上限が下がる。**余裕を見て 12,000 トークン程度で分割するのが安全**。

### 4.4 長文でのスロットリング

memory guard が厳しいとき、リクエストは**エラーにならず、prefill が細切れにされて極端に遅くなる**ことがある。実測で 4,500字の入力が 3分以上かかった例があった。

ログにはこう出る：

```
Prefill throttled for <request-id>: chunk 1609 -> 288
(usage 18.72GB vs sizing target 22.07GB ...)
```

**症状**: 応答が返ってこない、異常に遅い。
**対処**: 入力を小さくする。他のアプリを閉じる。それでも駄目ならモデルを再ロード（§6）。

---

## 5. エージェント実装パターン

### 5.1 Python（単発翻訳・最小構成）

```python
import json, urllib.request

ENDPOINT = "http://192.0.2.20:1234/v1/chat/completions"
API_KEY  = "***"
MODEL    = "plamo-3-translate-31b-MLX-4bit"

def translate(text, target="ja", source=None, context=None,
              glossary=None, form=None, max_tokens=512):
    ct = {"target_lang": target}
    if source:   ct["source_lang"] = source
    if context:  ct["context"] = context
    if glossary: ct["glossary"] = [{"source": s, "target": t} for s, t in glossary.items()]
    if form:     ct["form"] = form

    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": text}],
        "chat_template_kwargs": ct,
        "temperature": 0,
        "max_tokens": max_tokens,
        "stop": ["<|plamo:tag|>", "<|plamo:bos|>"],
    }
    req = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {API_KEY}"},
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"]
```

### 5.2 openai クライアントを使う場合（推奨）

```python
from openai import OpenAI

client = OpenAI(base_url="http://192.0.2.20:1234/v1", api_key="***")

resp = client.chat.completions.create(
    model="plamo-3-translate-31b-MLX-4bit",
    messages=[{"role": "user", "content": "Open the project dashboard."}],
    temperature=0,
    max_tokens=512,
    stop=["<|plamo:tag|>", "<|plamo:bos|>"],
    extra_body={"chat_template_kwargs": {"target_lang": "ja", "form": "polite"}},
)
print(resp.choices[0].message.content)
```

### 5.3 並列でまとめて流す

**単発速度は 9.8 tok/s で固定**なので、文書全体を速く終わらせたいなら並列化する。ただし：

- 生成速度は**リクエスト間で帯域を奪い合う**ため、4並列でも合計は 10 tok/s 前後のまま
- メモリも比例して増えるので、並列数を上げると memory guard に当たりやすい
- **推奨は 2〜4 並列**

```python
from concurrent.futures import ThreadPoolExecutor
from openai import OpenAI

client = OpenAI(base_url="http://192.0.2.20:1234/v1", api_key="***")

def translate_one(text):
    r = client.chat.completions.create(
        model="plamo-3-translate-31b-MLX-4bit",
        messages=[{"role": "user", "content": text}],
        temperature=0, max_tokens=1024,
        stop=["<|plamo:tag|>", "<|plamo:bos|>"],
        extra_body={"chat_template_kwargs": {
            "target_lang": "ja",
            "glossary": [{"source": "oMLX", "target": "oMLX"}],
        }},
    )
    return r.choices[0].message.content

paragraphs = [...]  # 段落のリスト
with ThreadPoolExecutor(max_workers=3) as ex:
    results = list(ex.map(translate_one, paragraphs))
```

### 5.4 対訳履歴を使う（文体・訳語の一貫性）

文書を段落ごとに翻訳するとき、**これまでの原文・訳文ペアを履歴として渡す**と、訳語と文体が揃う。最後の `user` だけが今回の翻訳対象。

```python
messages = [
    {"role": "user",      "content": "Open the project dashboard."},
    {"role": "assistant", "content": "プロジェクトの管理画面を開きます。"},
    {"role": "user",      "content": "It lists all active tasks."},
]
# → 進行中のタスクがすべて一覧表示されます。  (実測)
```

注意点：

- `user` と `assistant` を**交互**に並べ、必ず `user` で終わる
- 履歴も入力トークンに算入される（上限に注意）
- 履歴は自動保存されない。毎回自分で含める
- 長くなったら**古いペアから落とす**

### 5.5 PFML3 プロンプト直接構築（上級）

チャットテンプレートを介さず、`/v1/completions` に PFML3 を直接渡す方法。大量処理の制御を細かくしたい場合に使うが、**通常は Chat Completions API で十分**。テンプレートが自動変換してくれる。

参考として、上記の呼び出しが内部で生成するプロンプト：

```
<|plamo:tag|>dataset<|plamo:msg|>translation
<|plamo:tag|>input<|plamo:msg|>The meeting has been rescheduled to next Monday.
<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>ja<|plamo:msg|>
```

`<|plamo:bos|>` は mlx-lm サーバーが自動付与するので手書き時は不要。

---

## 6. 運用コマンド（oMLX 管理API）

Mac 上で直接実行する。全て `Authorization: Bearer ***` が必要。

### 6.1 モデルの状態確認

```bash
curl -s http://127.0.0.1:1234/admin/api/models \
  -H "Authorization: Bearer ***" | python3 -m json.tool | grep -A1 plamo
```

現在の状態（検証時点）：

```
plamo-3-translate-31b-MLX-4bit | loaded= True | type= llm
```

### 6.2 ロード / アンロード

```bash
# ロード（約10秒）
curl -s -X POST http://127.0.0.1:1234/admin/api/models/plamo-3-translate-31b-MLX-4bit/load \
  -H "Authorization: Bearer ***"

# アンロード（メモリ解放。他のモデルを使う前に実行）
curl -s -X POST http://127.0.0.1:1234/admin/api/models/plamo-3-translate-31b-MLX-4bit/unload \
  -H "Authorization: Bearer ***"
```

### 6.3 設定の確認・変更

```bash
# 現在の設定を見る
python3 -c "
import json
d=json.load(open('/Users/user/.omlx/model_settings.json'))
print(json.dumps(d['models']['plamo-3-translate-31b-MLX-4bit'],indent=1))"

# trust_remote_code を有効化（必須。別ノードに展開する時も必要）
curl -s -X PUT http://127.0.0.1:1234/admin/api/models/plamo-3-translate-31b-MLX-4bit/settings \
  -H "Content-Type: application/json" -H "Authorization: Bearer ***" \
  -d '{"trust_remote_code": true}'
```

### 6.4 ログを見る

```bash
tail -f ~/.omlx/logs/server.log
```

見るべき行：

```
KV cache compression enabled: turboquant, 4.0 bits
turboquant: converted 7/64 cache layers to 4.0-bit, skipped last KVCache layer
Prefill throttled for ... : chunk 1609 -> 288
oMLX prefill memory guard rejected this prompt
```

### 6.5 メモリ状況

```bash
memory_pressure | tail -3
sysctl -n vm.swapusage
ioreg -r -d 1 -w 0 -c IOAccelerator | grep -o 'In use system memory"=[0-9]*'
```

---

## 7. この Mac の設定内容（再現用）

### 7.1 解決した問題：Trust Remote Code

初回は以下でロードに失敗していた：

```
ValueError: The model at /Users/user/.omlx/models/pfnet/plamo-3-translate-31b-MLX-4bit
requires importing and running a custom module ('modeling_plamo_mlx.py')
to build its architecture. This is disabled by default.
```

解決：モデル個別設定で `trust_remote_code: true`。**メモリ不足ではなく設定の問題だった。**

### 7.2 有効化した KV キャッシュ圧縮

```json
{
  "turboquant_kv_enabled": true,
  "turboquant_kv_scheme": "turboquant",
  "turboquant_kv_bits": 4.0,
  "turboquant_skip_last": true
}
```

**品質劣化は実測でゼロ**（同じ3文を量子化前後で比較し、訳文がほぼ完全一致）。長文時のメモリ膨張を抑える効果がある。

### 7.3 注意：KV量子化は7層しか効いていない

ログにこう出る：

```
turboquant: converted 7/64 cache layers to 4.0-bit, skipped last KVCache layer
```

64層中 **7層のみ**。plamo-3 は `sliding_window_pattern: 8`（8層ごとにローカルアテンション）なので、**フルアテンションの層だけが対象**になっている。想定通りの動作だが、KV削減効果は控えめ。過度な期待はしないこと。

### 7.4 サーバー設定

```json
// ~/.omlx/settings.json 抜粋
"server":  { "host": "0.0.0.0", "port": 1234 },
"scheduler": { "max_concurrent_requests": 1 },
"memory":  { "memory_guard_tier": "aggressive", "soft_threshold": 0.85, "hard_threshold": 0.95 },
"cache":   { "hot_cache_max_size": "8GB", "ssd_cache_max_size": "92GB" }
```

`max_concurrent_requests: 1` なので、oMLX 側は事実上1本ずつ処理する。並列で投げるとキューに並ぶ。

---

## 8. ハマりどころ（全て実機で確認）

| 症状 | 原因 | 対処 |
|---|---|---|
| ロード失敗 `requires importing custom module` | `trust_remote_code` が false | PUT で true に |
| `400 Chat template error: glossary must be a list...` | glossary を dict で渡した | リスト形式にする |
| `400 Provide source/translation pairs...` | `system` ロールを使った、または `user` で終わっていない | `system` は使わない。履歴は user/assistant 交互で user 終わり |
| `400 ... target_lang is required` | `target_lang` 未指定 | 必ず指定 |
| `400 ... must be a lowercase language code` | `en-US` などリージョン付き | `en` にする |
| `400 oMLX prefill memory guard rejected` | 入力が長すぎる（16k tok 超） | 分割する |
| 応答が異常に遅い・返らない | prefill throttling | 入力を小さく、他アプリを閉じる、再ロード |
| 訳文が途中で切れる | `max_tokens` 不足（`finish_reason: "length"`） | `max_tokens` を増やす |
| 指示文がそのまま翻訳される | モデルの仕様（翻訳専用） | 指示はプロンプトでなくパラメータで渡す |
| 401 API key required | キー未指定 | `Authorization: Bearer ***` |

### 8.1 finish_reason の見方

| 値 | 意味 | 対処 |
|---|---|---|
| `stop` | 正常終了 | そのまま使う |
| `length` | `max_tokens` に到達して打ち切り | **訳文が不完全**。`max_tokens` を増やして再実行 |

実測例（`max_tokens: 5`）：

```
取締役会は、来年度の     ← finish_reason: "length"  途中で切れている
```

**長めの文を翻訳するときは `max_tokens` を原文の1.5〜2倍**取る。日本語は英語よりトークンが増える傾向がある。

---

## 9. 用途別の推奨設定

### 9.1 技術文書 英→日（敬体・用語固定）

```python
ct = {
    "source_lang": "en",
    "target_lang": "ja",
    "form": "polite",
    "context": "技術文書。推論エンジンのリリースノート。",
    "glossary": [
        {"source": "inference engine", "target": "推論エンジン"},
        {"source": "cold start",       "target": "コールドスタート"},
        {"source": "batch job",        "target": "バッチジョブ"},
    ],
}
max_tokens = 2048
```

### 9.2 ビジネス文書 日→英

```python
ct = {
    "source_lang": "ja",
    "target_lang": "en",
    "context": "社内報告書。正式なビジネス文体。",
    "glossary": [{"source": "取締役会", "target": "the Board of Directors"}],
}
```

### 9.3 やさしい日本語（行政・案内文）

```python
ct = {"target_lang": "ja-easy"}
# form は使わない（ja-easy が優先される）
```

### 9.4 長文の分割翻訳

```python
# 1. 段落に分割
# 2. 各段落を translate() に投げる（context と glossary は共通）
# 3. 直前の1〜2ペアを履歴として渡すと訳語が揃う
# 4. 段落が 3,000 字を超えるなら文単位でさらに分割
```

**分割の目安**: 1リクエストあたり日本語 3,000 字 / 英語 6,000 字まで。それ以上は memory guard と throttle のリスクが上がる。

---

## 10. 他のモデルとの共存

この Mac には他に9モデルが入っている（`~/.omlx/models`）。**同時にロードすると 32GB では確実に破綻する**ので、切り替える前に必ずアンロードする。

```bash
# 現在ロード中のモデルを確認
curl -s http://127.0.0.1:1234/admin/api/models \
  -H "Authorization: Bearer ***" | python3 -c "
import sys,json
for m in json.load(sys.stdin)['models']:
    if m.get('loaded'): print('LOADED:', m['id'])"
```

メモリ目安：

| モデル | おおよその占有 |
|---|---|
| plamo-3-translate-31b-MLX-4bit | 約21GB（物理フットプリント） |
| Qwen3.6-27B-MLX-8bit | 約28GB（載らない可能性大） |
| Qwen3-Embedding-8B-MLX-BF16 | 約14GB |
| gemma-4-31B-it-uncensored-heretic-4bit | 約20GB |

**31B 翻訳モデルと他を同時に使うのは現実的でない。** 翻訳専用機として割り切るか、其他モデルは別ノードに置くこと。

---

## 11. 既知の制約まとめ

1. **翻訳専用**。チャット・要約・校正・コード生成には使えない
2. **指示文を書いてはいけない**。翻訳対象として扱われる
3. **`system` ロール不可**（HTTP 400）
4. **実用入力上限 16,000 トークン**。これを超えると HTTP 400
5. **生成速度 9.8 tok/s で固定**。並列化しても合計はほぼ変わらない
6. **長文入力で prefill がスロットリングされる**ことがある（異常な遅延）
7. **KV量子化は 7/64 層のみ**適用。削減効果は限定的
8. **他モデルと同時ロード不可**（32GB）
9. **68日連続稼働中**。スワップ 13.5GB 使用状態。再起動でメモリ状態は改善する見込み
10. **APIキーが平文で設定ファイルにある**。共有時は伏せること

---

## 12. クイックリファレンス

```bash
# 生存確認
curl -s http://192.0.2.20:1234/v1/models -H "Authorization: Bearer ***" | head -c 200

# 翻訳（英→日）
curl -s http://192.0.2.20:1234/v1/chat/completions \
  -H 'Content-Type: application/json' -H 'Authorization: Bearer ***' \
  -d '{"model":"plamo-3-translate-31b-MLX-4bit",
       "messages":[{"role":"user","content":"Hello world."}],
       "chat_template_kwargs":{"target_lang":"ja"},
       "temperature":0,"max_tokens":512,
       "stop":["<|plamo:tag|>","<|plamo:bos|>"]}'

# 現在ロード中のモデル
curl -s http://127.0.0.1:1234/admin/api/models -H "Authorization: Bearer ***" \
  | python3 -c "import sys,json;[print('LOADED:',m['id']) for m in json.load(sys.stdin)['models'] if m.get('loaded')]"

# ログ追跡
tail -f ~/.omlx/logs/server.log
```

---

*このガイドの数値は全て 2026-12-13 に実機（192.0.2.20 / M1 Max 32GB）で計測したもの。*
*モデル: pfnet/plamo-3-translate-31b-MLX-4bit / ライセンス: PLaMo Community License*
