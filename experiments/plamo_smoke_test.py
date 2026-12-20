"""CognateSync 向け PLaMo 3 Translate 動作確認スクリプト。

plamo-3-translate-macbook-ja-en-guide.md の契約に従い、
CognateSync 翻訳ユニット種別相当のテキストを翻訳して検査する。

使い方:
  PLAMO_API_KEY=... python3 plamo_smoke_test.py
"""

import json
import os
import sys
import urllib.request

ENDPOINT = os.environ.get("PLAMO_ENDPOINT", "http://192.0.2.20:1234/v1/chat/completions")
MODEL = "plamo-3-translate-31b-MLX-4bit"
API_KEY = os.environ.get("PLAMO_API_KEY", "")
STOP = ["<|plamo:tag|>", "<|plamo:bos|>"]

if not API_KEY:
    print("PLAMO_API_KEY が未設定です", file=sys.stderr)
    sys.exit(2)


def translate(
    text,
    target,
    source=None,
    context=None,
    glossary=None,
    form=None,
    max_tokens=1024,
    protected=None,
):
    """翻訳ユニット単位の翻訳リクエスト(ガイド §5.1 + 仕様案 §12.1 の縮小版)。"""
    ct = {"target_lang": target}
    if source:
        ct["source_lang"] = source
    if context:
        ct["context"] = context
    if glossary:
        ct["glossary"] = glossary
    if form:
        ct["form"] = form
    if protected:
        ct["context"] = (
            (ct.get("context") or "")
            + " Keep these tokens untranslated: "
            + ", ".join(protected)
            + "."
        )

    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": text}],
        "chat_template_kwargs": ct,
        "temperature": 0,
        "max_tokens": max_tokens,
        "stop": STOP,
    }
    req = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)


def run(name, resp, check=None):
    """結果を出力し、ガイド §12.2 相当の翻訳後検査を表示する。"""
    choice = resp["choices"][0]
    text = choice["message"]["content"]
    usage = resp["usage"]
    print(f"--- {name} ---")
    print(f"finish_reason : {choice['finish_reason']}")
    print(f"tok/s         : {usage.get('generation_tokens_per_second')}")
    print(f"訳文          : {text}")
    if check:
        ok, detail = check(text)
        print(f"検査          : {'OK' if ok else 'NG'} ({detail})")
    print()


GLOSSARY_CS = [
    {"source": "備品", "target": "equipment"},
    {"source": "在庫", "target": "stock"},
    {"source": "予約済み", "target": "reserved"},
    {"source": "閾値", "target": "threshold"},
]
CTX_CS = "Small inventory management web application for office equipment."

# 1. message 種別: UI 文言 日→英
r = translate(
    "表示する備品がありません。", target="en", source="ja", context=CTX_CS, glossary=GLOSSARY_CS
)
run(
    "message: EMPTY_MESSAGE (ja->en)",
    r,
    lambda t: ("equipment" in t.lower(), "equipment を含むこと"),
)

# 2. message 種別: プレースホルダ付き文言 日→英
r = translate(
    "選択した{count}件の備品を削除します。よろしいですか？",
    target="en",
    source="ja",
    context=CTX_CS,
    glossary=GLOSSARY_CS,
)
run(
    "message: DELETE_CONFIRMATION (ja->en, placeholder)",
    r,
    lambda t: ("{count}" in t, "プレースホルダ {count} が保持されること"),
)

# 3. comment 種別: コメント 日→英 (保護トークン付き)
r = translate(
    "予約済みの備品も、実在庫が少なければ警告対象に含める",
    target="en",
    source="ja",
    context=CTX_CS,
    glossary=GLOSSARY_CS,
    protected=["status", "reserved"],
)
run(
    "comment: find_low_stock のコメント (ja->en)",
    r,
    lambda t: ("reserved" in t, "glossary の reserved が使われること"),
)

# 4. docstring 種別: 複数行 docstring 日→英
docstring = """在庫数が閾値以下の備品を抽出する。

Args:
    items: 備品レコードの一覧。
    threshold: 警告を表示する在庫数の閾値。

Returns:
    警告対象の備品レコードの一覧。"""
r = translate(
    docstring, target="en", source="ja", context=CTX_CS, glossary=GLOSSARY_CS, max_tokens=2048
)
run(
    "docstring: find_low_stock (ja->en)",
    r,
    lambda t: ("Args:" in t and "Returns:" in t, "Google style の構造が保持されること"),
)

# 5. en->ja + form=polite (ミラー生成方向)
r = translate(
    "It is essential that all participants submit their documents before the deadline.",
    target="ja",
    source="en",
    form="polite",
)
run("message: en->ja form=polite", r, lambda t: ("です" in t or "ます" in t, "敬体であること"))

# 6. en->ja + form=plain
r = translate(
    "It is essential that all participants submit their documents before the deadline.",
    target="ja",
    source="en",
    form="plain",
)
run("message: en->ja form=plain", r, lambda t: ("である" in t or "だ" in t, "常体であること"))

# 7. glossary 効果の検証 (在庫→stock を強制)
r = translate(
    "システムは在庫の更新処理を開始します。",
    target="en",
    source="ja",
    context=CTX_CS,
    glossary=[{"source": "在庫", "target": "stock"}],
)
run(
    "log-message: LOG_START (ja->en, glossary 在庫=stock)",
    r,
    lambda t: (
        "stock" in t.lower() and "inventory" not in t.lower(),
        "stock が使われ inventory が現れないこと",
    ),
)

print("全テスト完了")
