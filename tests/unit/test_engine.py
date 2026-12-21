"""Tests for the OpenAI-compatible translation engine adapter."""

from __future__ import annotations

import io
import json
import urllib.error

import pytest

from cognatesync_core.models import RetryConfig, TranslationConfig
from cognatesync_core.translate.engine import (
    OpenAICompatibleEngine,
    TranslationError,
    TranslationRequest,
    TranslationResponse,
    create_engine,
    translate_with_retry,
    translation_config_hash,
)


class FakeResponse:
    def __init__(self, payload: dict):
        self.payload = payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args) -> bool:
        return False

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


def make_config(**params) -> TranslationConfig:
    return TranslationConfig(
        engine="openai_compatible",
        endpoint="http://127.0.0.1:9/v1",
        model="test-model",
        api_key_env="",
        params=params,
    )


def make_request() -> TranslationRequest:
    return TranslationRequest(
        unit_id="cs_test", text="Hello world", source_lang="en", target_lang="ja", kind="comment"
    )


def test_plamo_payload() -> None:
    engine = OpenAICompatibleEngine(
        make_config(
            mode="plamo_chat_template", temperature=0, max_tokens=512, stop=["<|plamo:tag|>"]
        )
    )
    payload = engine.build_payload(make_request(), 512)
    assert payload["chat_template_kwargs"]["target_lang"] == "ja"
    assert payload["chat_template_kwargs"]["source_lang"] == "en"
    assert payload["stop"] == ["<|plamo:tag|>"]


def test_plain_payload() -> None:
    engine = OpenAICompatibleEngine(make_config())
    payload = engine.build_payload(make_request(), 256)
    assert "chat_template_kwargs" not in payload
    assert payload["max_tokens"] == 256


def test_translate_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = OpenAICompatibleEngine(make_config())

    def fake_urlopen(req, timeout=None):
        return FakeResponse(
            {"choices": [{"message": {"content": "こんにちは世界"}, "finish_reason": "stop"}]}
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    response = engine.translate(make_request())
    assert response.text == "こんにちは世界"
    assert response.finish_reason == "stop"


def test_translate_retries_on_length(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = OpenAICompatibleEngine(make_config(max_tokens=10))
    calls: list[int] = []

    def fake_urlopen(req, timeout=None):
        body = json.loads(req.data.decode("utf-8"))
        calls.append(body["max_tokens"])
        finish = "length" if len(calls) == 1 else "stop"
        return FakeResponse({"choices": [{"message": {"content": "x"}, "finish_reason": finish}]})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    engine.translate(make_request())
    assert calls == [10, 20]


def test_translate_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = OpenAICompatibleEngine(make_config())

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url, 400, "Bad Request", {}, io.BytesIO(b'{"error":{"message":"bad"}}')
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    with pytest.raises(TranslationError, match="HTTP 400"):
        engine.translate(make_request())


def test_missing_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    config = TranslationConfig(
        engine="openai_compatible",
        endpoint="http://127.0.0.1:9/v1",
        model="test-model",
        api_key_env="MISSING_KEY_FOR_TEST",
    )
    monkeypatch.delenv("MISSING_KEY_FOR_TEST", raising=False)
    engine = OpenAICompatibleEngine(config)

    def fake_urlopen(req, timeout=None):
        raise AssertionError("should not call the network")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    with pytest.raises(TranslationError, match="missing API key"):
        engine.translate(make_request())


def test_unknown_engine() -> None:
    with pytest.raises(TranslationError):
        create_engine(TranslationConfig(engine="nope"))


def test_translation_config_hash_ignores_execution_settings() -> None:
    base = make_config(mode="plamo_chat_template")
    tuned = TranslationConfig(
        engine="openai_compatible",
        endpoint="http://127.0.0.1:9/v1",
        model="test-model",
        api_key_env="",
        params={"mode": "plamo_chat_template"},
        concurrency=8,
        retry=RetryConfig(max_attempts=5, backoff_seconds=0.1),
        checkpoint_every=1,
    )
    assert translation_config_hash(base) == translation_config_hash(tuned)


def test_translation_config_validates_execution_settings() -> None:
    with pytest.raises(ValueError):
        TranslationConfig(concurrency=0)
    with pytest.raises(ValueError):
        TranslationConfig(checkpoint_every=0)
    with pytest.raises(ValueError):
        RetryConfig(max_attempts=0)
    with pytest.raises(ValueError):
        RetryConfig(backoff_seconds=-1)


def test_translate_with_retry_retries_retryable_errors() -> None:
    class FlakyEngine:
        def __init__(self) -> None:
            self.calls = 0

        def config_hash(self) -> str:
            return "flaky"

        def translate(self, request):
            self.calls += 1
            if self.calls < 3:
                raise TranslationError("temporary", retryable=True)
            return TranslationResponse("ok", "stop", "fake")

    engine = FlakyEngine()
    response = translate_with_retry(
        engine,
        make_request(),
        RetryConfig(max_attempts=3, backoff_seconds=0),
    )
    assert response.text == "ok"
    assert engine.calls == 3


def test_translate_with_retry_stops_on_non_retryable_error() -> None:
    class BadEngine:
        def __init__(self) -> None:
            self.calls = 0

        def config_hash(self) -> str:
            return "bad"

        def translate(self, request):
            self.calls += 1
            raise TranslationError("bad request", retryable=False)

    engine = BadEngine()
    with pytest.raises(TranslationError, match="bad request"):
        translate_with_retry(
            engine,
            make_request(),
            RetryConfig(max_attempts=3, backoff_seconds=0),
        )
    assert engine.calls == 1


def test_translate_with_retry_exhausts_attempts() -> None:
    class AlwaysFailEngine:
        def __init__(self) -> None:
            self.calls = 0

        def config_hash(self) -> str:
            return "always-fail"

        def translate(self, request):
            self.calls += 1
            raise TranslationError("temporary", retryable=True)

    engine = AlwaysFailEngine()
    with pytest.raises(TranslationError, match="temporary"):
        translate_with_retry(
            engine,
            make_request(),
            RetryConfig(max_attempts=2, backoff_seconds=0),
        )
    assert engine.calls == 2


def test_openai_engine_marks_retryable_http_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = OpenAICompatibleEngine(make_config())

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url, 500, "Server Error", {}, io.BytesIO(b"server error")
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    with pytest.raises(TranslationError) as exc:
        engine.translate(make_request())
    assert exc.value.retryable is True
