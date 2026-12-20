import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypedDict

import yaml
from dotenv import dotenv_values


class Route(TypedDict):
    provider: str
    model: str


@dataclass(frozen=True)
class ProviderConfig:
    api_key: str | None = field(default=None, repr=False)
    base_url: str | None = None


ENV_PREFIXES = {
    "openai": "OPENAI",
    "zai": "ZAI",
    "local": "LOCAL_LLM",
    "ollama": "OLLAMA",
}


def read_env(env_file: str | Path | None) -> dict[str, str]:
    values = dotenv_values(env_file) if env_file is not None else {}
    return {k: v for k, v in values.items() if v is not None} | dict(os.environ)


def providers_from_env(env: Mapping[str, str]) -> dict[str, ProviderConfig]:
    return {
        name: ProviderConfig(
            api_key=env.get(f"{prefix}_API_KEY"),
            base_url=env.get(f"{prefix}_BASE_URL") or None,
        )
        for name, prefix in ENV_PREFIXES.items()
    }


def default_from_env(env: Mapping[str, str]) -> Route | None:
    provider = env.get("LLM_DEFAULT_PROVIDER", "").strip()
    model = env.get("LLM_DEFAULT_MODEL", "").strip()
    if not provider and not model:
        return None
    if not provider or not model:
        raise ValueError("Задайте LLM_DEFAULT_PROVIDER и LLM_DEFAULT_MODEL вместе")
    return validate_route(provider, model)


def routes_from_yaml(config_path: str | Path | None) -> dict[str, Route]:
    path = Path(config_path) if config_path else Path("config/llm.yaml")
    if not config_path and not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"Не удалось загрузить конфигурацию LLM из {path}") from exc
    if not isinstance(data, dict) or set(data) != {"tasks"} or not isinstance(data["tasks"], dict):
        raise ValueError(f"В {path} ожидается раздел tasks со словарём задач")
    return data["tasks"]


def validate_route(provider: str | None, model: str | None) -> Route:
    if not isinstance(provider, str) or provider.strip().lower() not in ENV_PREFIXES:
        raise ValueError("Укажите provider из списка openai, zai, local, ollama")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Укажите model для выбранного провайдера")
    return {"provider": provider.strip().lower(), "model": model.strip()}


def validate_routes(routes: Mapping[str, Route]) -> dict[str, Route]:
    result = {}
    for name, route in routes.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Имя задачи не должно быть пустым")
        if not isinstance(route, dict) or set(route) != {"provider", "model"}:
            raise ValueError(f"Для задачи {name} нужны поля provider и model")
        result[name] = validate_route(route["provider"], route["model"])
    return result
