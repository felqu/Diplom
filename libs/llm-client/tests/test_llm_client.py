import json

import httpx
import pytest

from llm_client import LLMClient, LLMError, ProviderConfig


@pytest.fixture
def requests(monkeypatch, tmp_path):
    """Перехват после сериализации запроса реальным SDK."""
    monkeypatch.chdir(tmp_path)
    sent = []

    def handle_request(transport, request):
        sent.append(request)
        message = {"role": "assistant", "content": "Ответ"}
        if request.url.path.endswith("/chat"):
            return httpx.Response(200, json={"message": message})
        return httpx.Response(200, json={"choices": [{"message": message}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle_request)
    for name in (
        "OPENAI_BASE_URL",
        "ZAI_BASE_URL",
        "LOCAL_LLM_BASE_URL",
        "LOCAL_LLM_API_KEY",
        "OLLAMA_BASE_URL",
        "OLLAMA_API_KEY",
        "LLM_CONFIG_PATH",
        "LLM_DEFAULT_PROVIDER",
        "LLM_DEFAULT_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv("ZAI_API_KEY", "zai-key")
    monkeypatch.setenv("LLM_TIMEOUT", "12.5")
    return sent


@pytest.mark.parametrize(
    "provider, url, key, limit",
    [
        (
            "openai",
            "https://api.openai.com/v1/chat/completions",
            "openai-key",
            "max_completion_tokens",
        ),
        ("zai", "https://api.z.ai/api/paas/v4/chat/completions", "zai-key", "max_tokens"),
        ("local", "http://127.0.0.1:11434/v1/chat/completions", None, "max_tokens"),
        ("ollama", "http://127.0.0.1:11434/api/chat", None, "num_predict"),
    ],
)
def test_generate(requests, provider, url, key, limit):
    with LLMClient.from_env() as client:
        assert (
            client.generate(
                "Вопрос",
                provider=provider,
                model="test-model",
                system="Инструкция",
                max_tokens=32,
                temperature=0.4,
            )
            == "Ответ"
        )

    (request,) = requests
    assert str(request.url) == url
    assert request.headers.get("authorization") == (f"Bearer {key}" if key else None)
    assert request.extensions["timeout"]["read"] == 12.5
    payload = json.loads(request.content)
    assert payload["model"] == "test-model"
    assert payload["messages"] == [
        {"role": "system", "content": "Инструкция"},
        {"role": "user", "content": "Вопрос"},
    ]
    assert payload["stream"] is False
    options = payload["options"] if provider == "ollama" else payload
    assert options[limit] == 32
    assert options["temperature"] == 0.4
    if provider in ("openai", "ollama"):
        assert "max_tokens" not in payload


def test_local_https_with_prefix_and_key(monkeypatch, requests):
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "https://inference.example/proxy/v1/")
    monkeypatch.setenv("LOCAL_LLM_API_KEY", "local-key")
    messages = [
        {"role": "user", "content": "Вопрос"},
        {"role": "assistant", "content": "Ответ"},
        {"role": "user", "content": "Объясни подробнее"},
    ]
    with LLMClient.from_env() as client:
        assert client.chat(messages, provider="local", model="test-model") == "Ответ"
    (request,) = requests
    assert str(request.url) == "https://inference.example/proxy/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer local-key"
    assert json.loads(request.content) == {
        "model": "test-model",
        "messages": messages,
        "stream": False,
    }


@pytest.mark.parametrize(
    "provider, config",
    [
        ("openai", ProviderConfig()),
        ("zai", ProviderConfig(api_key=" ")),
        ("local", ProviderConfig(base_url="file:///tmp/model")),
    ],
)
def test_configuration_errors(provider, config, requests):
    with LLMClient(providers={provider: config}) as client, pytest.raises(ValueError):
        client.generate("Вопрос", provider=provider, model="test")
    assert not requests


def test_invalid_input(requests):
    with pytest.raises(ValueError):
        LLMClient(timeout=0)
    with LLMClient(routes={"draft": {"provider": "local", "model": "test"}}) as client:
        with pytest.raises(ValueError):
            client.chat([], task="draft")
        with pytest.raises(ValueError):
            client.generate("  ", task="draft")
        with pytest.raises(ValueError):
            client.generate("Вопрос", task="draft", max_tokens=0)
    assert not requests


@pytest.mark.parametrize("provider", ["openai", "zai", "local", "ollama"])
@pytest.mark.parametrize("failure", ["timeout", "http", "invalid", "empty"])
def test_errors(monkeypatch, requests, provider, failure):
    def fail(transport, request):
        if failure == "timeout":
            raise httpx.ReadTimeout("timeout", request=request)
        if failure == "http":
            return httpx.Response(429, json={"error": {"message": "limit"}})
        if failure == "invalid":
            return httpx.Response(200, json={"choices": []})
        message = {"role": "assistant", "content": " "}
        return httpx.Response(200, json={"message": message, "choices": [{"message": message}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fail)
    with LLMClient.from_env() as client, pytest.raises(LLMError, match=provider):
        client.generate("Вопрос", provider=provider, model="test")


def test_mix_tasks_and_direct_calls(monkeypatch, requests, tmp_path):
    config = tmp_path / "llm.yaml"
    config.write_text(
        """tasks:
  draft:
    provider: local
    model: qwen
  review:
    provider: zai
    model: glm
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_CONFIG_PATH", str(config))
    monkeypatch.setenv("LOCAL_LLM_BASE_URL", "https://local.example/v1")
    monkeypatch.setenv("LOCAL_LLM_API_KEY", "local-key")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.example:11434")
    with LLMClient.from_env() as client:
        client.generate("Черновик", task="draft")
        client.chat([{"role": "user", "content": "Проверка"}], task="review")
        client.generate("Вывод", provider="openai", model="gpt")
        client.generate("Анализ", provider="local", model="mistral")
        client.generate("Перевод", provider="ollama", model="llama")
        client.generate("Ещё один", task="draft")
    assert [
        (r.url.host, json.loads(r.content)["model"], r.headers.get("authorization"))
        for r in requests
    ] == [
        ("local.example", "qwen", "Bearer local-key"),
        ("api.z.ai", "glm", "Bearer zai-key"),
        ("api.openai.com", "gpt", "Bearer openai-key"),
        ("local.example", "mistral", "Bearer local-key"),
        ("ollama.example", "llama", None),
        ("local.example", "qwen", "Bearer local-key"),
    ]


def test_independent_service_configuration(requests, tmp_path):
    first_file = tmp_path / "first.yaml"
    second_file = tmp_path / "second.yaml"
    first_file.write_text("tasks:\n  draft: {provider: local, model: a}\n", encoding="utf-8")
    second_file.write_text("tasks:\n  draft: {provider: ollama, model: b}\n", encoding="utf-8")
    with (
        LLMClient.from_env(first_file) as first,
        LLMClient.from_env(second_file) as second,
    ):
        first.generate("Вопрос", task="draft")
        second.generate("Отчёт", task="draft")
    assert [(r.url.path, json.loads(r.content)["model"]) for r in requests] == [
        ("/v1/chat/completions", "a"),
        ("/api/chat", "b"),
    ]


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"task": "unknown"},
        {"provider": "local"},
        {"model": "test"},
        {"provider": "bad", "model": "test"},
        {"provider": "local", "model": " "},
        {"task": "draft", "provider": "openai", "model": "test"},
    ],
)
def test_no_implicit_route(requests, kwargs):
    routes = {"draft": {"provider": "local", "model": "test"}}
    with LLMClient(routes=routes) as client, pytest.raises(ValueError):
        client.generate("Вопрос", **kwargs)
    assert not requests


@pytest.mark.parametrize(
    "content",
    [
        "tasks: [",
        "[]",
        "tasks:",
        "tasks: []",
        "task: {}",
        "tasks: {draft: {provider: local}}",
        "tasks: {review: {provider: bad, model: test}}",
        "tasks: {review: {provider: local, model: 42}}",
    ],
)
def test_invalid_yaml_never_uses_default(tmp_path, requests, content):
    config = tmp_path / "llm.yaml"
    config.write_text(content, encoding="utf-8")
    (tmp_path / ".env").write_text(
        "LLM_DEFAULT_PROVIDER=local\nLLM_DEFAULT_MODEL=test\n", encoding="utf-8"
    )
    with pytest.raises(ValueError):
        LLMClient.from_env(config)
    assert not requests


def test_credentials_only_required_on_use(monkeypatch, requests):
    monkeypatch.delenv("OPENAI_API_KEY")
    with LLMClient.from_env() as client:
        client.generate("Вопрос", provider="local", model="test")
        with pytest.raises(ValueError, match="OPENAI_API_KEY"):
            client.generate("Вопрос", provider="openai", model="test")
    with pytest.raises(RuntimeError):
        client.generate("Вопрос", provider="ollama", model="test")
    assert len(requests) == 1


def test_service_yaml_and_dotenv_defaults(tmp_path, requests):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/llm.yaml").write_text(
        "tasks:\n  review: {provider: zai, model: glm}\n", encoding="utf-8"
    )
    (tmp_path / ".env").write_text(
        "LLM_DEFAULT_PROVIDER=local\nLLM_DEFAULT_MODEL=qwen3:8b\n", encoding="utf-8"
    )
    with LLMClient.from_env() as client:
        client.generate("Без задачи")
        client.generate("Проверка", task="review")
        client.chat([{"role": "user", "content": "Вывод"}], task="summary")
        client.generate("Явный выбор", provider="openai", model="gpt")
    assert [(r.url.host, json.loads(r.content)["model"]) for r in requests] == [
        ("127.0.0.1", "qwen3:8b"),
        ("api.z.ai", "glm"),
        ("127.0.0.1", "qwen3:8b"),
        ("api.openai.com", "gpt"),
    ]


def test_env_overrides_file_without_mutating_environment(monkeypatch, tmp_path, requests):
    env_file = tmp_path / "service.env"
    env_file.write_text("LLM_DEFAULT_PROVIDER=local\nLLM_DEFAULT_MODEL=first\n", encoding="utf-8")
    monkeypatch.setenv("LLM_DEFAULT_MODEL", "second")
    with LLMClient.from_env(env_file=env_file) as client:
        client.generate("Запрос")
    assert json.loads(requests[0].content)["model"] == "second"
    with pytest.raises(ValueError, match="LLM_DEFAULT_PROVIDER"):
        LLMClient.from_env(env_file=None)


def test_explicit_config_must_exist(tmp_path, requests):
    with pytest.raises(ValueError, match="missing.yaml"):
        LLMClient.from_env(tmp_path / "missing.yaml")
    assert not requests


def test_default_is_not_a_retry(monkeypatch, requests):
    monkeypatch.setenv("LLM_DEFAULT_PROVIDER", "local")
    monkeypatch.setenv("LLM_DEFAULT_MODEL", "test")
    monkeypatch.delenv("ZAI_API_KEY")
    with LLMClient.from_env() as client, pytest.raises(ValueError, match="ZAI_API_KEY"):
        client.generate("Вопрос", provider="zai", model="glm")
    assert not requests
