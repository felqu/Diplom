# База знаний и ИИ

В [схеме](migrations/001_initial.sql) описаны редакции документов, фрагменты с векторами pgvector, запросы на генерацию, черновики и ссылки на источники. Реализован служебный `GET /health`. Обработку документов, поиск и генерацию заданий предстоит подключить.

## Модели для задач сервиса

Сервис подключает [общую библиотеку llm-client](../../libs/llm-client/). В Docker Compose переменная `KNOWLEDGE_LLM_ROUTES` из корневого `.env` передаётся этому сервису как `LLM_ROUTES`. Пример раздельной настройки генерации и проверки вопросов для будущих вызовов `client.generate(..., task="draft")` и `client.generate(..., task="review")` приведён ниже.

```dotenv
KNOWLEDGE_LLM_ROUTES='{"draft":{"provider":"local","model":"qwen3:8b"},"review":{"provider":"zai","model":"glm-4.5"}}'
KNOWLEDGE_LLM_TIMEOUT=60
LOCAL_LLM_BASE_URL=http://host.docker.internal:11434
```

Для примера задайте `ZAI_API_KEY` и выберите доступные модели. Для нативного интерфейса Ollama используйте `OLLAMA_BASE_URL` и при необходимости `OLLAMA_API_KEY`. Без настроенных моделей сервис запускается и отвечает на `/health`. Вне Compose задавайте `LLM_ROUTES` и `LLM_TIMEOUT` в окружении процесса.
