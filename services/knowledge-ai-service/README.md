# База знаний и ИИ

В [Compose](../../compose.yaml) работают два отдельных воркера RabbitMQ. Процесс `knowledge-ai-service` обслуживает короткие операции в очереди `knowledge.rpc`. Все HTTP-маршруты базы знаний находятся в [API Gateway](../../apps/api-gateway/src/api_gateway/knowledge.py). У каждого воркера своя очередь и один одновременно обрабатываемый запрос. Состояние хранится в [шести таблицах PostgreSQL](migrations/001_initial.sql). [Архитектура и ограничения](architecture.md).

| Контейнер | Очередь | Метод RPC v1 | Параметр |
|---|---|---|---|
| `knowledge-index-worker` | `knowledge.index` | `index_revision` | `revision_id` |
| `knowledge-generation-worker` | `knowledge.generate` | `generate_questions` | `request_id` |

## Запуск из корня репозитория

По умолчанию на хосте нужен запущенный сервер Ollama с моделями `bge-m3` для эмбеддингов и `qwen3:8b` для генерации. Если они отсутствуют, загрузите их заранее. Для другого сервера задайте `OLLAMA_BASE_URL` и `LOCAL_LLM_BASE_URL`. В контейнере оба адреса по умолчанию указывают на `http://host.docker.internal:11434`.

```sh
docker compose up -d --build api-gateway knowledge-ai-service knowledge-index-worker knowledge-generation-worker
docker compose logs -f knowledge-index-worker knowledge-generation-worker
```

Индексация использует `POST /api/embed`, `EMBEDDING_MODEL` и `EMBEDDING_DIMENSION` (по умолчанию 1024). При смене модели пересчитайте векторы. Генерация использует задачу `draft` из [llm.yaml](config/llm.yaml) через [общий клиент](../../libs/llm-client/). Вызовы `review` не выполняются. Таймаут вызова модели задаёт `KNOWLEDGE_LLM_TIMEOUT` в секундах. Локальные настройки RabbitMQ и архивная сборка MinIO предназначены для разработки. При переходе с прежнего контейнера MinIO проверьте перенос файлов в новый именованный том.

## HTTP через API Gateway

[Swagger UI шлюза](http://127.0.0.1:8000/docs) содержит пять маршрутов базы знаний. Шлюз проверяет HTTP Basic через `GET /me` и отправляет UUID пользователя по [контракту RabbitMQ RPC](../../libs/knowledge-rpc/src/knowledge_rpc/schemas.py). Пароль в RabbitMQ не попадает. У сервиса знаний нет HTTP-сервера.

1. `POST /documents` принимает multipart с полями `title`, `file` и необязательным `section`. Поддерживаются текстовые PDF, DOCX и TXT в UTF-8 до 25 МБ. Новую редакцию принимает `POST /documents/{document_id}/revisions` с полем `file`.
2. `GET /revisions/{revision_id}` возвращает `index_status` и `chunk_count`. Дождитесь `indexed` для генерации по этой редакции.
3. `POST /generation-requests` принимает JSON. Пример для текста работает без индекса и модели эмбеддингов.

```json
{
  "input_text": "Срок возврата товара составляет 14 дней.",
  "parameters": {"mode": "text", "question_type": "single", "count": 1}
}
```

Для документа замените `input_text` на `topic` или опустите его и укажите `parameters.mode = "document"` и `parameters.revision_id`. Для всей базы задайте `topic` и `parameters.mode = "topic"`. Можно запросить от 1 до 12 вопросов типа `single`, `multiple` или `open`.

4. `GET /generation-requests/{request_id}` доступен автору. Сравните `generated_count` с `requested_count`. Черновики находятся в `drafts`, для каждого возвращаются ключ, цитата и идентификаторы фрагментов.

Все три POST возвращают `202` с UUID и `status_url` после подтверждения публикации. С `?wait=5` API ждёт до пяти секунд и добавляет `result`, если успел получить ответ RPC. При `503 publish_unconfirmed` сохраняйте UUID и проверьте `status_url`. Сервис повторяет отправку пропущенных заданий.

## Прямой вызов воркера

Команды ожидают RPC-ответ для уже существующей записи. Повтор завершённого задания возвращает сохранённый статус. Для нового запуска после `failed` создайте новую редакцию или запрос.

```sh
docker compose exec knowledge-ai-service python -m knowledge_ai_service.rpc index_revision "$REVISION_ID"
docker compose exec knowledge-ai-service python -m knowledge_ai_service.rpc generate_questions "$REQUEST_ID"
```

## Сквозная проверка

[Тест](tests/integration/test_rpc.py) использует API Gateway, RPC-процесс сервиса, PostgreSQL, RabbitMQ, MinIO и оба воркера. Временный HTTP-сервер подменяет проверку пользователя и модели. Нужен Docker Desktop с доступом к хосту по `host.docker.internal`. Для отдельного стенда используйте стандартные локальные пароли Compose, свободные порты 52193–52197 и отдельный проект. После запуска дождитесь готовности API. Сверка пропущенной публикации может занять минуту.

```sh
export COMPOSE_PROJECT_NAME=knowledge-rpc-test
export COMPOSE_FILE=compose.yaml:services/knowledge-ai-service/tests/integration/workers.compose.yaml
docker compose up -d --build api-gateway knowledge-ai-service knowledge-index-worker knowledge-generation-worker
KNOWLEDGE_RPC_TEST=1 python -m pytest -c pytest.ini -q apps/api-gateway/tests services/knowledge-ai-service/tests
docker compose down
unset COMPOSE_PROJECT_NAME COMPOSE_FILE
```
