"""OpenAI-compatible translation engine adapter (PLaMo-capable)."""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol

from cognatesync_core.config import canonical_json
from cognatesync_core.models import RetryConfig, TranslationConfig
from cognatesync_core.translate.context import (
    join_chunks,
    prompt_instruction,
    split_text,
)


class TranslationError(Exception):
    """Raised when a translation request fails or is invalid."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass
class TranslationRequest:
    unit_id: str
    text: str
    source_lang: str
    target_lang: str
    kind: str
    glossary: list[dict[str, str]] = field(default_factory=list)
    context: str | None = None
    form: str | None = None
    symbol: str | None = None
    file: str | None = None
    prompt_profile: str = "default"


@dataclass
class TranslationResponse:
    text: str
    finish_reason: str
    model: str


class TranslationEngine(Protocol):
    def translate(self, request: TranslationRequest) -> TranslationResponse: ...

    def config_hash(self) -> str: ...


def translation_config_hash(config: TranslationConfig) -> str:
    # Execution-only settings (concurrency, retry, checkpointing) do not
    # change the translation result, so keep them out of the provenance hash.
    payload = {
        "engine": config.engine,
        "endpoint": config.endpoint,
        "model": config.model,
        "api_key_env": config.api_key_env,
        "params": config.params,
        "prompt_profile": config.prompt_profile,
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


class OpenAICompatibleEngine:
    """Chat Completions adapter.

    ``params.mode`` selects the request shape:
    - ``plain`` (default): messages only (for translation-specific endpoints)
    - ``plamo_chat_template``: adds ``chat_template_kwargs`` (PLaMo 3 Translate)
    """

    def __init__(self, config: TranslationConfig) -> None:
        self.config = config
        endpoint = config.endpoint.rstrip("/")
        if endpoint and not endpoint.endswith("/chat/completions"):
            endpoint = endpoint + "/chat/completions"
        self.endpoint = endpoint
        self.params: dict[str, Any] = dict(config.params)
        self.mode = str(self.params.get("mode", "plain"))

    def config_hash(self) -> str:
        return translation_config_hash(self.config)

    def _api_key(self) -> str:
        env_name = self.config.api_key_env
        if not env_name:
            return ""
        value = os.environ.get(env_name)
        if not value:
            raise TranslationError(f"missing API key environment variable: {env_name}")
        return value

    def build_payload(self, request: TranslationRequest, max_tokens: int) -> dict[str, Any]:
        if not self.endpoint:
            raise TranslationError("translation endpoint is not configured")
        messages: list[dict[str, str]] = []
        if self.mode != "plamo_chat_template":
            system_content = prompt_instruction(
                request.prompt_profile, request.target_lang
            )
            if request.context:
                system_content = f"{system_content}\n\n{request.context}"
            messages.append({"role": "system", "content": system_content})
        messages.append({"role": "user", "content": request.text})
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.params.get("temperature", 0),
            "max_tokens": max_tokens,
        }
        stop = self.params.get("stop")
        if stop:
            payload["stop"] = stop
        if self.mode == "plamo_chat_template":
            template_kwargs: dict[str, Any] = {
                "target_lang": request.target_lang,
                "source_lang": request.source_lang,
            }
            if request.context:
                template_kwargs["context"] = request.context
            if request.glossary:
                template_kwargs["glossary"] = request.glossary
            if request.form:
                template_kwargs["form"] = request.form
            if request.symbol:
                template_kwargs["symbol"] = request.symbol
            if request.file:
                template_kwargs["file"] = request.file
            payload["chat_template_kwargs"] = template_kwargs
        return payload

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        api_key = self._api_key()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        request = urllib.request.Request(self.endpoint, data=data, headers=headers)
        timeout = float(self.params.get("timeout", 600))
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:500]
            retryable = exc.code == 429 or 500 <= exc.code < 600
            raise TranslationError(
                f"translation API HTTP {exc.code}: {body}", retryable=retryable
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TranslationError(
                f"translation API request failed: {exc}", retryable=True
            ) from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise TranslationError(f"invalid translation API response: {exc}") from exc

    def translate(self, request: TranslationRequest) -> TranslationResponse:
        threshold = int(self.params.get("split_threshold", 0) or 0)
        if threshold > 0 and len(request.text) > threshold:
            return self._translate_split(request, threshold)
        return self._translate_single(request)

    def _translate_split(
        self, request: TranslationRequest, threshold: int
    ) -> TranslationResponse:
        """Translate a long text chunk by chunk and reassemble the result."""
        chunks = split_text(request.text, threshold)
        translated: list[str] = []
        for index, chunk in enumerate(chunks, start=1):
            part = TranslationRequest(
                unit_id=f"{request.unit_id}#{index}",
                text=chunk,
                source_lang=request.source_lang,
                target_lang=request.target_lang,
                kind=request.kind,
                glossary=request.glossary,
                context=request.context,
                form=request.form,
                symbol=request.symbol,
                file=request.file,
                prompt_profile=request.prompt_profile,
            )
            translated.append(self._translate_single(part).text)
        return TranslationResponse(
            text=join_chunks(translated),
            finish_reason="stop",
            model=self.config.model,
        )

    def _translate_single(self, request: TranslationRequest) -> TranslationResponse:
        base_max_tokens = int(self.params.get("max_tokens", 1024))
        max_tokens = base_max_tokens
        for attempt in range(2):
            payload = self.build_payload(request, max_tokens)
            data = self._post(payload)
            try:
                choice = data["choices"][0]
                text = choice["message"]["content"]
                finish = choice.get("finish_reason") or ""
            except (KeyError, IndexError, TypeError) as exc:
                raise TranslationError(
                    f"unexpected translation API response: {data!r}"
                ) from exc
            if finish == "length" and attempt == 0:
                max_tokens = base_max_tokens * 2
                continue
            if finish != "stop":
                raise TranslationError(
                    f"translation did not finish cleanly (finish_reason={finish!r})"
                )
            return TranslationResponse(
                text=text, finish_reason=finish, model=self.config.model
            )
        raise TranslationError("translation truncated after retry (finish_reason=length)")


def translate_with_retry(
    engine: TranslationEngine,
    request: TranslationRequest,
    retry: RetryConfig,
) -> TranslationResponse:
    """Call ``engine.translate`` with exponential backoff for retryable errors."""
    attempts = max(1, retry.max_attempts)
    for attempt in range(attempts):
        try:
            return engine.translate(request)
        except TranslationError as exc:
            if not exc.retryable or attempt + 1 >= attempts:
                raise
            delay = retry.backoff_seconds * (2**attempt)
            if delay > 0:
                time.sleep(delay)
    raise AssertionError("unreachable")


def create_engine(config: TranslationConfig) -> TranslationEngine:
    """Create the configured translation engine adapter."""
    if config.engine in ("openai_compatible", "openai-compatible", "openai"):
        return OpenAICompatibleEngine(config)
    raise TranslationError(f"unknown translation engine: {config.engine!r}")
