"""Синхронный клиент для текстовых диалогов с облачными и локальными моделями."""

import math
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from threading import Lock
from typing import Literal, Self, TypedDict

import httpx
from openai import OpenAI, OpenAIError
from zai import ZaiClient
from zai.core import ZaiError

from .config import (
    ENV_PREFIXES,
    ProviderConfig,
    Route,
    default_from_env,
    providers_from_env,
    read_env,
    routes_from_yaml,
    validate_route,
    validate_routes,
)


class Message(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMError(RuntimeError):
    """Ошибка запроса к модели или неожиданный формат ответа."""


def _connect(
    provider: str, config: ProviderConfig, timeout: float
) -> OpenAI | ZaiClient | httpx.Client:
    key = (config.api_key or "").strip()
    prefix = ENV_PREFIXES[provider]
    if provider in ("openai", "zai"):
        if not key:
            raise ValueError(f"Укажите {prefix}_API_KEY")
        sdk = OpenAI if provider == "openai" else ZaiClient
        return sdk(api_key=key, base_url=config.base_url, timeout=timeout, max_retries=0)

    try:
        url = httpx.URL(config.base_url or "http://127.0.0.1:11434")
    except httpx.InvalidURL as exc:
        raise ValueError(f"Некорректный {prefix}_BASE_URL") from exc
    if (
        url.scheme not in ("http", "https")
        or not url.host
        or url.userinfo
        or url.query
        or url.fragment
    ):
        raise ValueError(f"{prefix}_BASE_URL должен быть базовым HTTP(S) URL")
    if url.path == "/":
        url = url.copy_with(path="/api" if provider == "ollama" else "/v1")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return httpx.Client(base_url=url, headers=headers, timeout=timeout)


class LLMClient:
    def __init__(
        self,
        *,
        routes: Mapping[str, Route] | None = None,
        default_route: Route | None = None,
        providers: Mapping[str, ProviderConfig] | None = None,
        timeout: float = 60,
    ):
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("LLM_TIMEOUT должен быть положительным числом")
        self._routes = validate_routes(routes or {})
        self._default = (
            validate_route(default_route["provider"], default_route["model"])
            if default_route is not None
            else None
        )
        self._providers = dict(providers or {})
        self._timeout = timeout
        self._clients: dict[str, OpenAI | ZaiClient | httpx.Client] = {}
        self._stack = ExitStack()
        self._lock = Lock()
        self._closed = False

    @classmethod
    def from_env(
        cls, config_path: str | Path | None = None, *, env_file: str | Path | None = ".env"
    ) -> Self:
        env = read_env(env_file)
        return cls(
            routes=routes_from_yaml(config_path or env.get("LLM_CONFIG_PATH")),
            default_route=default_from_env(env),
            providers=providers_from_env(env),
            timeout=float(env.get("LLM_TIMEOUT", "60")),
        )

    def _connection(self, provider: str) -> OpenAI | ZaiClient | httpx.Client:
        # Пул соединений общий для моделей одного провайдера. Сам запрос выполняется без блокировки.
        with self._lock:
            if self._closed:
                raise RuntimeError("LLMClient уже закрыт")
            if provider not in self._clients:
                config = self._providers.get(provider, ProviderConfig())
                client = _connect(provider, config, self._timeout)
                self._stack.callback(client.close)
                self._clients[provider] = client
            return self._clients[provider]

    def _resolve(self, task: str | None, provider: str | None, model: str | None) -> Route:
        if provider is not None or model is not None:
            if task is not None:
                raise ValueError("Передайте либо task, либо пару provider и model")
            return validate_route(provider, model)
        if task is not None:
            if not isinstance(task, str) or not task.strip():
                raise ValueError("Имя задачи не должно быть пустым")
            if task in self._routes:
                return self._routes[task]
        if self._default is not None:
            return self._default
        if task is not None:
            raise ValueError(f"Неизвестная задача LLM: {task}")
        raise ValueError(
            "Выберите задачу, укажите provider и model или задайте модель по умолчанию"
        )

    def generate(
        self,
        prompt: str,
        *,
        task: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        system: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        messages: list[Message] = []
        if system is not None:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return self.chat(
            messages,
            task=task,
            provider=provider,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def chat(
        self,
        messages: Sequence[Message],
        *,
        task: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        route = self._resolve(task, provider, model)
        provider, model = route["provider"], route["model"]
        if not messages or any(
            not isinstance(m, dict)
            or m.get("role") not in ("system", "user", "assistant")
            or not isinstance(m.get("content"), str)
            or not m["content"].strip()
            for m in messages
        ):
            raise ValueError("Нужны сообщения с ролью и непустым текстом")
        if max_tokens is not None and (type(max_tokens) is not int or max_tokens <= 0):
            raise ValueError("max_tokens должен быть положительным целым числом")
        if temperature is not None and (not math.isfinite(temperature) or temperature < 0):
            raise ValueError("temperature должна быть конечной и неотрицательной")

        options = {}
        if temperature is not None:
            options["temperature"] = temperature
        if max_tokens is not None:
            field = {"openai": "max_completion_tokens", "ollama": "num_predict"}
            options[field.get(provider, "max_tokens")] = max_tokens

        client = self._connection(provider)
        # SDK Z.ai может изменять словари сообщений при подготовке запроса.
        history = [{"role": m["role"], "content": m["content"]} for m in messages]
        try:
            if isinstance(client, httpx.Client):
                ollama = provider == "ollama"
                path = "chat" if ollama else "chat/completions"
                params = {"options": options} if ollama else options
                response = client.post(
                    path, json={"model": model, "messages": history, "stream": False, **params}
                )
                response.raise_for_status()
                data = response.json()
                choice = data if ollama else data["choices"][0]
                content = choice["message"]["content"]
            else:
                result = client.chat.completions.create(
                    model=model, messages=history, stream=False, **options
                )
                content = result.choices[0].message.content
        except (httpx.HTTPError, OpenAIError, ZaiError) as exc:
            raise LLMError(f"Ошибка запроса к {provider}") from exc
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LLMError(f"Некорректный ответ от {provider}") from exc

        if not isinstance(content, str) or not content.strip():
            raise LLMError(f"{provider} не вернул текст")
        return content

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._stack.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args) -> None:
        self.close()
