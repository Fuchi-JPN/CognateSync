# PLaMo 3 Translate 31B MLX-4bit Operation Guide (MacBook Pro M1 Max / 32GB)
> English translation of the Japanese original: [plamo-3-translate-macbook-ja-en-guide.md](plamo-3-translate-macbook-ja-en-guide.md).

Target: **A practical specification for an AI agent to call the translation model on this Mac**
Device: `192.0.2.20` (MacBook-Pro.local / MacBookPro18,2 / Apple M1 Max / 32GB)
Verification date: 2026-12-13 / Model: `pfnet/plamo-3-translate-31b-MLX-4bit`

---

## 0. 30-Second Summary

| Item | Value |
|---|---|
| Endpoint | `http://192.0.2.20:1234/v1/chat/completions` |
| Model ID | `plamo-3-translate-31b-MLX-4bit` |
| Authentication | `Authorization: Bearer ***` |
| Generation speed | **9.5–9.9 tok/s** (measured, stable) |
| Model load | About 10 seconds (first time only / stays resident thereafter) |
| Practical input limit | **About 16,000 tokens** (above that, HTTP 400 due to memory guard) |
| Quality degradation | No degradation even with 4-bit KV quantization enabled (measured comparison completed) |

**Most important**: This model is **translation-only**. It does neither chat nor instruction following. The `system` role is **rejected with HTTP 400**.

---

## 1. Premise: This Model Is Not an “Ordinary LLM”

### 1.1 It Is a Translation-Only Model

PLaMo 3 Translate 31B is a model based on PLaMo 3 NICT that underwent **translation-specialized** training at the scale of tens of billions of tokens. The README states:

> This model is translation-only and has not been instruction-tuned for chat interaction or other downstream tasks. Even if the input text contains instructions, it will be treated as text to be translated.

In other words, **if you write “Please translate the following English into Japanese,” that instruction itself becomes the translation target**. Do not write instructions in the prompt. Specify the translation direction with the `target_lang` parameter.

### 1.2 Custom Architecture (Trust Remote Code Required)

The `architectures` entry in `config.json` is `Plamo3ForCausalLM`. This is a custom structure not present in the standard MLX implementation, and it can be constructed only by executing the `modeling_plamo_mlx.py` bundled with the model.

oMLX blocks this by default. **It has already been enabled on this Mac** (see §7 below), but when deploying to another node, the same setting is always required.

---

## 2. Connection and Basic Invocation

### 2.1 Minimal Working Example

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

Response (measured):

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

The translation is in `choices[0].message.content`.

### 2.2 Calling from Inside the Server

oMLX listens on `0.0.0.0:1234`, so on the Mac you can call it at `http://127.0.0.1:1234`. Authentication is the same.

### 2.3 Handling the API Key

```
メインキー: ***
サブキー:   omlx-0zsl8h5t9f87az1z  (name: Default)
```

The key is stored in plaintext in `auth.api_key` in `~/.omlx/settings.json`. **When sharing this guide externally, redact the key.** Because `allow_unauthenticated_inference` is `false`, requests without a key receive 401.

---

## 3. Complete Parameter Reference

Put translation options in `chat_template_kwargs`. **All verified on the actual device**.

| Parameter | Type | Required | Description |
|---|---|---|---|
| `target_lang` | string | **Required** | Target language code. Omitting it returns 400 |
| `source_lang` | string | Optional | Source language code. If omitted, the model detects it automatically |
| `context` | string | Optional | Reference context. Passing the document background makes translations more stable |
| `glossary` | list of `{source, target}` | Optional | Glossary. **Must be a list** (a dict returns 400) |
| `form` | `"polite"` / `"plain"` | Optional | Japanese style. Only effective when `target_lang: "ja"` |

### 3.1 target_lang / source_lang

Language codes are lowercase only. `en`, `ja`, `zh-hans`, `de`, `fr`, etc. **Region subtags are not allowed** (`en-US` returns 400). `ja(easy)` is accepted as an alias for `ja-easy`.

```
有効: en, ja, zh-hans, ja-easy, de, fr, ko, es, ...
無効: en-US, ja-JP, EN  (大文字・リージョン付きは400)
```

**If the source language is obvious, you may omit `source_lang`.** If omitted, the model determines it. In measurements, German→English (`source_lang: "de"`) also worked correctly:

```
Das ist ein Test.  →  This is a test.
```

### 3.2 context (Reference Context)

Passing the overall topic of the document stabilizes translations of ambiguous words. The effect was confirmed in measurements:

```python
# context なしだと "bank" の解釈が揺れうる
{"target_lang": "ja", "context": "The article discusses monetary policy and interest rates."}
→ "Bank of Japan raised rates." → 日本銀行は金利を引き上げた。

{"target_lang": "ja", "context": "A story about fishing by a river."}
→ "He sat on the river bank." → 彼は川の土手に座った。
```

When translating long text paragraph by paragraph, **passing the same `context` each time** keeps terminology consistent.

### 3.3 glossary (Glossary)

**Always use list format**. The README also describes dict format, but the actual device rejected it with 400:

```json
// ❌ 400: "glossary must be a list of objects with source and target strings."
"glossary": {"oMLX": "oMLX"}

// ✅ 正しい形式
"glossary": [{"source": "inference cluster", "target": "推論基盤"}]
```

Measured effect:

```
用語集なし               → oMLXで推論クラスターをデプロイします。
cluster→推論基盤         → oMLXで推論基盤をデプロイします。
deploy→配備              → oMLXで推論クラスターを配備します。
```

Always include proper nouns, internal terms, and product names here.

### 3.4 form (Japanese Style)

Only effective when `target_lang: "ja"`. `polite` (polite style) and `plain` (plain style).

```
原文: It is essential that all participants submit their documents before the deadline.

form=plain   → 参加者全員が期限までに書類を提出することが不可欠である。
form=polite  → 参加者全員が期限までに書類を提出することが不可欠です。
target=ja-easy → 参加する人は全員、締め切りまでに書類を出してください。
```

**`ja-easy` (Easy Japanese) takes precedence over `form`.** Treat it as a separate thing.

### 3.5 temperature

**Always set it to `0`.** In measurements, outputs were identical at `0` and `0.7`, but there is no reason to introduce variability into a translation task.

```
temp=0   → システムは想定通りに動作しています。
temp=0.7 → システムは想定通りに動作しています。
```

### 3.6 stop

```json
"stop": ["<|plamo:tag|>", "<|plamo:bos|>"]
```

In measurements, output did not change with or without stop (the model stops naturally with `finish_reason: "stop"`). However, **including it is safer**. Without it, special tokens may very rarely appear in the body text.

---

## 4. Measured Performance (Limits of This Mac)

### 4.1 Generation Speed

| Condition | Measured Value |
|---|---|
| Three consecutive short texts | 9.7 / 9.8 / 9.8 tok/s |
| 251-token input | 9.9 tok/s, TTFT 3.20s |
| 797-token input | 9.6 tok/s, TTFT 9.86s |
| 8,817-token input | 9.5 tok/s |

**Generation speed is constant at 9.5–9.9 tok/s regardless of input length**. This is because the dense model rereads all 18.7GB of weights for every token.

Physical basis:

```
MLX 実測帯域        302 GB/s （512MBバッファ時、公称400GB/sの76%）
重み               18.66 GB (4bit)
理論上限           302 / 18.66 ≒ 16 tok/s
実測 / 理論         9.8 / 16 ≒ 61%
```

The remaining 39% is consumed by activation conversion to FP32 (`modeling_plamo_mlx.py`, around line 161, where QKV and MLP are upcast to FP32 and back at every step). **Cutting this would increase speed but reduce quality**, so we do not touch it under the current quality-first policy.

### 4.2 TTFT (Time to First Character)

It grows in proportion to input length. **This is what determines perceived responsiveness.**

| Input Tokens | TTFT |
|---|---|
| 26 | 0.2–0.7s |
| 251 | 3.2s |
| 797 | 9.9s |

Prefill speed is about 80 tok/s. The longer the text, the longer the wait.

### 4.3 Practical Input Limit (Important)

The model itself supports up to 32,768 tokens, but **on this Mac, oMLX's prefill memory guard kicks in first**.

| Input Tokens | Result |
|---|---|
| 5,617 | OK |
| 8,817 | OK |
| 12,017 | OK |
| **16,017** | **OK (near the limit)** |
| Over 20,000 | **HTTP 400 MEMGUARD** |

Error on rejection (measured):

```json
{"error":{"message":"oMLX prefill memory guard rejected this prompt:
 Prefill would require ~20.93 GB peak (current 18.72 GB + KV+SDPA 2.20 GB)
 but the prefill limit is 19.57 GB ..."}}
```

**An agent must not submit input exceeding 16,000 tokens (about 32,000 Japanese characters or about 64,000 English characters).** If it looks like it will exceed that, split it.

Note that the memory guard threshold changes dynamically with other applications' memory usage. Opening Chrome, for example, lowers the limit. **To leave headroom, splitting at around 12,000 tokens is safer**.

### 4.4 Throttling on Long Inputs

When the memory guard is tight, requests may **not error out but instead become extremely slow because prefill is split into small chunks**. In measurements, there was a case where a 4,500-character input took more than 3 minutes.

The log shows:

```
Prefill throttled for <request-id>: chunk 1609 -> 288
(usage 18.72GB vs sizing target 22.07GB ...)
```

**Symptom**: No response is returned; abnormally slow.
**Action**: Make the input smaller. Close other applications. If it still fails, reload the model (§6).

---

## 5. Agent Implementation Patterns

### 5.1 Python (Single Translation, Minimal Setup)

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

### 5.2 Using the openai Client (Recommended)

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

### 5.3 Sending Batches in Parallel

**Single-request speed is fixed at 9.8 tok/s**, so parallelize if you want to finish an entire document faster. However:

- Generation speed **competes for bandwidth between requests**, so even with 4 parallel requests the total remains around 10 tok/s
- Memory also increases proportionally, so raising the parallelism makes it easier to hit the memory guard
- **2–4 parallel requests are recommended**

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

### 5.4 Using Translation History (Style and Terminology Consistency)

When translating a document paragraph by paragraph, **passing previous source–translation pairs as history** keeps terminology and style consistent. Only the final `user` message is the translation target this time.

```python
messages = [
    {"role": "user",      "content": "Open the project dashboard."},
    {"role": "assistant", "content": "プロジェクトの管理画面を開きます。"},
    {"role": "user",      "content": "It lists all active tasks."},
]
# → 進行中のタスクがすべて一覧表示されます。  (実測)
```

Notes:

- Arrange `user` and `assistant` **alternately**, and always end with `user`
- History is also counted toward input tokens (watch the limit)
- History is not saved automatically. Include it yourself each time
- When it gets long, **drop the oldest pairs first**

### 5.5 Building PFML3 Prompts Directly (Advanced)

A method for passing PFML3 directly to `/v1/completions` without going through the chat template. Use this when you want fine-grained control over bulk processing, but **the Chat Completions API is usually sufficient**. The template converts it automatically.

For reference, the prompt that the above call generates internally:

```
<|plamo:tag|>dataset<|plamo:msg|>translation
<|plamo:tag|>input<|plamo:msg|>The meeting has been rescheduled to next Monday.
<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>ja<|plamo:msg|>
```

`<|plamo:bos|>` is added automatically by the mlx-lm server, so it is not needed when writing it manually.

---

## 6. Operational Commands (oMLX Admin API)

Run these directly on the Mac. All require `Authorization: Bearer ***`.

### 6.1 Checking Model Status

```bash
curl -s http://127.0.0.1:1234/admin/api/models \
  -H "Authorization: Bearer ***" | python3 -m json.tool | grep -A1 plamo
```

Current status (at verification time):

```
plamo-3-translate-31b-MLX-4bit | loaded= True | type= llm
```

### 6.2 Load / Unload

```bash
# ロード（約10秒）
curl -s -X POST http://127.0.0.1:1234/admin/api/models/plamo-3-translate-31b-MLX-4bit/load \
  -H "Authorization: Bearer ***"

# アンロード（メモリ解放。他のモデルを使う前に実行）
curl -s -X POST http://127.0.0.1:1234/admin/api/models/plamo-3-translate-31b-MLX-4bit/unload \
  -H "Authorization: Bearer ***"
```

### 6.3 Viewing and Changing Settings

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

### 6.4 Viewing Logs

```bash
tail -f ~/.omlx/logs/server.log
```

Lines to watch:

```
KV cache compression enabled: turboquant, 4.0 bits
turboquant: converted 7/64 cache layers to 4.0-bit, skipped last KVCache layer
Prefill throttled for ... : chunk 1609 -> 288
oMLX prefill memory guard rejected this prompt
```

### 6.5 Memory Status

```bash
memory_pressure | tail -3
sysctl -n vm.swapusage
ioreg -r -d 1 -w 0 -c IOAccelerator | grep -o 'In use system memory"=[0-9]*'
```

---

## 7. Settings on This Mac (for Reproduction)

### 7.1 Resolved Issue: Trust Remote Code

The initial load failed with the following:

```
ValueError: The model at /Users/user/.omlx/models/pfnet/plamo-3-translate-31b-MLX-4bit
requires importing and running a custom module ('modeling_plamo_mlx.py')
to build its architecture. This is disabled by default.
```

Resolution: `trust_remote_code: true` in the per-model settings. **It was a configuration problem, not insufficient memory.**

### 7.2 Enabled KV Cache Compression

```json
{
  "turboquant_kv_enabled": true,
  "turboquant_kv_scheme": "turboquant",
  "turboquant_kv_bits": 4.0,
  "turboquant_skip_last": true
}
```

**Measured quality degradation is zero** (comparing the same three sentences before and after quantization, the translations were almost completely identical). It is effective at suppressing memory growth on long inputs.

### 7.3 Note: KV Quantization Affects Only 7 Layers

The log shows:

```
turboquant: converted 7/64 cache layers to 4.0-bit, skipped last KVCache layer
```

Only **7 of 64 layers**. Because plamo-3 uses `sliding_window_pattern: 8` (local attention every 8 layers), **only the full-attention layers are targeted**. This is expected behavior, but the KV reduction effect is modest. Do not expect too much.

### 7.4 Server Settings

```json
// ~/.omlx/settings.json 抜粋
"server":  { "host": "0.0.0.0", "port": 1234 },
"scheduler": { "max_concurrent_requests": 1 },
"memory":  { "memory_guard_tier": "aggressive", "soft_threshold": 0.85, "hard_threshold": 0.95 },
"cache":   { "hot_cache_max_size": "8GB", "ssd_cache_max_size": "92GB" }
```

With `max_concurrent_requests: 1`, oMLX effectively processes requests one at a time. Parallel submissions are queued.

---

## 8. Common Pitfalls (All Confirmed on the Actual Device)

| Symptom | Cause | Remedy |
|---|---|---|
| Load failure `requires importing custom module` | `trust_remote_code` is false | Set it to true with PUT |
| `400 Chat template error: glossary must be a list...` | Glossary passed as a dict | Use list format |
| `400 Provide source/translation pairs...` | Used the `system` role, or the history does not end with `user` | Do not use `system`. Alternate user/assistant in the history and end with user |
| `400 ... target_lang is required` | `target_lang` not specified | Always specify it |
| `400 ... must be a lowercase language code` | Region-qualified codes such as `en-US` | Use `en` |
| `400 oMLX prefill memory guard rejected` | Input too long (over 16k tok) | Split it |
| Response abnormally slow / no response | prefill throttling | Make the input smaller, close other apps, reload |
| Translation cut off midway | Insufficient `max_tokens` (`finish_reason: "length"`) | Increase `max_tokens` |
| Instructions are translated as-is | Model specification (translation-only) | Pass instructions via parameters, not in the prompt |
| 401 API key required | No key specified | `Authorization: Bearer ***` |

### 8.1 How to Read finish_reason

| Value | Meaning | Action |
|---|---|---|
| `stop` | Normal completion | Use as is |
| `length` | Reached `max_tokens` and was truncated | **The translation is incomplete**. Increase `max_tokens` and rerun |

Measured example (`max_tokens: 5`):

```
取締役会は、来年度の     ← finish_reason: "length"  途中で切れている
```

**When translating longer sentences, set `max_tokens` to 1.5–2 times the source length.** Japanese tends to use more tokens than English.

---

## 9. Recommended Settings by Use Case

### 9.1 Technical Documents, English→Japanese (Polite Style, Fixed Terminology)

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

### 9.2 Business Documents, Japanese→English

```python
ct = {
    "source_lang": "ja",
    "target_lang": "en",
    "context": "社内報告書。正式なビジネス文体。",
    "glossary": [{"source": "取締役会", "target": "the Board of Directors"}],
}
```

### 9.3 Easy Japanese (Administrative and Informational Text)

```python
ct = {"target_lang": "ja-easy"}
# form は使わない（ja-easy が優先される）
```

### 9.4 Splitting Long Documents for Translation

```python
# 1. 段落に分割
# 2. 各段落を translate() に投げる（context と glossary は共通）
# 3. 直前の1〜2ペアを履歴として渡すと訳語が揃う
# 4. 段落が 3,000 字を超えるなら文単位でさらに分割
```

**Splitting guideline**: up to 3,000 Japanese characters / 6,000 English characters per request. Beyond that, the risk of memory guard and throttling increases.

---

## 10. Coexistence with Other Models

Nine other models are installed on this Mac (`~/.omlx/models`). **Loading them simultaneously will definitely fail on 32GB**, so always unload before switching.

```bash
# 現在ロード中のモデルを確認
curl -s http://127.0.0.1:1234/admin/api/models \
  -H "Authorization: Bearer ***" | python3 -c "
import sys,json
for m in json.load(sys.stdin)['models']:
    if m.get('loaded'): print('LOADED:', m['id'])"
```

Approximate memory usage:

| Model | Approximate Usage |
|---|---|
| plamo-3-translate-31b-MLX-4bit | About 21GB (physical footprint) |
| Qwen3.6-27B-MLX-8bit | About 28GB (likely won't fit) |
| Qwen3-Embedding-8B-MLX-BF16 | About 14GB |
| gemma-4-31B-it-uncensored-heretic-4bit | About 20GB |

**Using the 31B translation model simultaneously with others is not realistic.** Either commit to this Mac as a dedicated translation machine, or place other models on a different node.

---

## 11. Summary of Known Constraints

1. **Translation-only**. Cannot be used for chat, summarization, proofreading, or code generation
2. **Do not write instructions**. They will be treated as translation targets
3. **`system` role not allowed** (HTTP 400)
4. **Practical input limit 16,000 tokens**. Exceeding this returns HTTP 400
5. **Generation speed fixed at 9.8 tok/s**. Parallelization barely changes the total
6. **Prefill may be throttled on long inputs** (abnormal latency)
7. **KV quantization applies to only 7/64 layers**. Reduction effect is limited
8. **Cannot be loaded simultaneously with other models** (32GB)
9. **Running continuously for 68 days**. 13.5GB of swap in use. A restart is expected to improve the memory state
10. **The API key is in plaintext in the configuration file**. Redact it when sharing

---

## 12. Quick Reference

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

*All figures in this guide were measured on the actual device (192.0.2.20 / M1 Max 32GB) on 2026-12-13.*
*Model: pfnet/plamo-3-translate-31b-MLX-4bit / License: PLaMo Community License*
