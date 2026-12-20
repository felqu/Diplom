# Общий LLM-клиент

Пакет `diplom-llm-client` можно установить отдельно от микросервисов. Из корня репозитория выполните `python -m pip install -e ./libs/llm-client`. Для разработки всего проекта достаточно `python -m pip install -r requirements-dev.txt`.

## Модель для одного вызова

Передавайте `provider` и `model` в `generate()` или `chat()`. Один экземпляр клиента может выполнять запросы к разным моделям. Соединения создаются при первом обращении к провайдеру и повторно используются до вызова `close()` или выхода из блока `with`.

```python
from llm_client import LLMClient

with LLMClient.from_env() as client:
    draft = client.generate(
        "Составь вопрос о первой нормальной форме.",
        provider="local",
        model="qwen3:8b",
    )
    review = client.chat(
        [
            {"role": "system", "content": "Проверь точность вопроса."},
            {"role": "user", "content": draft},
        ],
        provider="openai",
        model="gpt-4.1-mini",
    )
```

## Настройки задач в YAML

У каждого микросервиса свой файл `services/<имя-сервиса>/config/llm.yaml`. Например, [база знаний](../../services/knowledge-ai-service/config/llm.yaml) использует такие настройки.

```yaml
tasks:
  draft:
    provider: local
    model: "qwen3:8b"
  review:
    provider: zai
    model: "glm-4.5"
```

В каждой записи нужны оба поля. Если все задачи используют общие настройки, оставьте в файле `tasks: {}`. Ключи и адреса серверов задаются отдельно от YAML.

В корневом [шаблоне .env](../../.env.example) указана модель по умолчанию.

```dotenv
LLM_DEFAULT_PROVIDER=local
LLM_DEFAULT_MODEL=qwen3:8b
```

Для запуска из корня проекта передайте путь к файлу сервиса.

```python
from llm_client import LLMClient

with LLMClient.from_env("services/knowledge-ai-service/config/llm.yaml") as client:
    draft = client.generate("Составь вопрос по SQL", task="draft", max_tokens=512)
    review = client.generate(draft, task="review", system="Проверь формулировку")
    summary = client.generate("Перечисли команды DDL")
```

- Явная пара `provider` и `model` задаёт модель для конкретного вызова. Одновременная передача `task` вызывает `ValueError`.
- Если `task` есть в YAML, применяются настройки этой задачи.
- Если `task` не указан или отсутствует в YAML, клиент использует `LLM_DEFAULT_PROVIDER` и `LLM_DEFAULT_MODEL`. Если и они отсутствуют, вызов завершится с `ValueError`.

Ошибка запроса к выбранной модели не вызывает повторной отправки другой модели. Повреждённый YAML, отсутствие явно заданного файла и неполная пара настроек вызывают ошибку при создании клиента.

## Загрузка настроек

`LLMClient.from_env()` выбирает путь из аргумента `config_path`, затем из `LLM_CONFIG_PATH`, затем ищет `config/llm.yaml` в рабочем каталоге. Без явного пути и без файла клиент поддерживает выбор модели в вызове и общие настройки.

По умолчанию клиент читает `.env` из рабочего каталога. Задать другой путь можно через `env_file`, отключить чтение файла можно через `env_file=None`. Переменные процесса имеют приоритет. Клиент читает настройки один раз при создании, поэтому после редактирования YAML создайте новый экземпляр.

## Подключения

`LLMClient.from_env()` читает окружение процесса при создании. Таймаут `LLM_TIMEOUT` по умолчанию равен 60 секундам. Ключ нужен только при обращении к соответствующему провайдеру.

| Провайдер | Интерфейс | Ключ | Базовый адрес |
|---|---|---|---|
| `openai` | [OpenAI Chat Completions](https://github.com/openai/openai-python) | `OPENAI_API_KEY` | `OPENAI_BASE_URL` |
| `zai` | [ZaiClient](https://docs.z.ai/guides/develop/python/introduction) | `ZAI_API_KEY` | `ZAI_BASE_URL` |
| `local` | OpenAI-совместимый HTTP(S) API | `LOCAL_LLM_API_KEY` по необходимости | `LOCAL_LLM_BASE_URL` |
| `ollama` | [Ollama](https://docs.ollama.com/api/chat) | `OLLAMA_API_KEY` по необходимости | `OLLAMA_BASE_URL` |

По умолчанию облачные SDK используют свои стандартные адреса. Оба локальных интерфейса обращаются к `http://127.0.0.1:11434`. Для `local` клиент добавляет `/v1/chat/completions`, для `ollama` добавляет `/api/chat`. Путь в базовом адресе заменяет префикс `/v1` или `/api`. Например, из `https://models.example.org/proxy/v1` получится `https://models.example.org/proxy/v1/chat/completions`. Ключи локальных серверов передаются как Bearer-токены.

Настройки также можно передать в Python без переменных окружения.

```python
from llm_client import LLMClient, ProviderConfig

with LLMClient(
    routes={"summary": {"provider": "local", "model": "qwen3:8b"}},
    providers={"local": ProviderConfig(base_url="http://localhost:8080/v1")},
) as client:
    summary = client.generate("Кратко опиши назначение индекса в БД", task="summary")
```

Оба метода работают синхронно, принимают необязательные `temperature` и `max_tokens` и возвращают текст. `generate()` принимает инструкцию `system`. Для `chat()` передайте историю сообщений с полями `role` (`system`, `user` или `assistant`) и `content`. Сетевые ошибки, ошибки API и ответы без текста вызывают `LLMError`.

## Подключение к микросервису

Добавьте `diplom-llm-client==0.1.0` в зависимости сервиса. При установке укажите оба локальных каталога, например `python -m pip install ./libs/llm-client ./services/knowledge-ai-service`. В [Compose](../../compose.yaml) исходники библиотеки передаются в [Dockerfile](../../services/knowledge-ai-service/Dockerfile) как дополнительный контекст сборки `llm_client`. Compose подключает YAML каждого сервиса к `/app/config/llm.yaml` только для чтения и передаёт путь через `LLM_CONFIG_PATH`. В контейнере достаточно вызвать `LLMClient.from_env()`.
