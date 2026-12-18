# Три базы данных

В проект перенесены 21 таблица из раздела 2.2 диплома и три ER-диаграммы в нотации Мартина. [Редактируемые схемы draw.io](service-databases.drawio).

| База | Таблицы диплома | Схема | Диаграмма |
|---|---|---|---|
| identity_organization | 2.1–2.6 | [SQL](../../../services/identity-organization-service/migrations/001_initial.sql) | [Рис. 2.4](identity-organization.png) |
| knowledge_ai | 2.7–2.12 | [SQL](../../../services/knowledge-ai-service/migrations/001_initial.sql) | [Рис. 2.5](knowledge-ai.png) |
| assessment_testing | 2.13–2.21 | [SQL](../../../services/assessment-testing-service/migrations/001_initial.sql) | [Рис. 2.6](assessment-testing.png) |

Каждая миграция рассчитана на отдельную пустую базу PostgreSQL 18. Для knowledge_ai требуется установленное расширение pgvector. Внешние ключи действуют внутри одной БД. Между сервисами используются UUID сотрудника, группы и одобренного черновика.

Порядок в test_items задаёт приоритет при равной информации. В attempt_items фиксируется фактическая последовательность вопросов. Составные внешние ключи исключают ответ на задание другой версии. Для одной попытки допускается один ожидающий ответа вопрос. Ограничения публикации и представление presented_questions добавлены поверх модели диплома без изменения состава полей.
