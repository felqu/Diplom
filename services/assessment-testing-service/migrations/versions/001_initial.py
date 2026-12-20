"""Исходная схема PostgreSQL с правилами публикации и неизменности банка."""

import sqlalchemy as sa
from alembic import context, op

revision = "001"
down_revision = None

TABLES = (
    "topics",
    "questions",
    "question_versions",
    "tests",
    "test_versions",
    "test_items",
    "assignments",
    "attempts",
    "attempt_items",
)


def upgrade() -> None:
    # До Alembic тома инициализировались скриптом 001_initial.sql.
    if not context.is_offline_mode():
        db = op.get_bind()
        inspector = sa.inspect(db)
        tables = set(inspector.get_table_names())
        if tables.intersection(TABLES):
            triggers = set(
                db.scalars(
                    sa.text("""
                SELECT trigger_name FROM information_schema.triggers
                WHERE trigger_schema = current_schema()
            """)
                )
            )
            required = {"immutable_revision", "edit_items", "publish_version", "assign_version"}
            if (
                not tables.issuperset(TABLES)
                or not triggers.issuperset(required)
                or "presented_questions" not in inspector.get_view_names()
            ):
                raise RuntimeError("Существующая схема не соответствует 001_initial.sql")
            return

    op.execute("""
CREATE TABLE topics (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL UNIQUE
);

CREATE TABLE questions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    approved_draft_id uuid UNIQUE
);

CREATE TABLE question_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id uuid NOT NULL REFERENCES questions (id),
    version_no integer NOT NULL CHECK (version_no > 0),
    topic_id uuid NOT NULL REFERENCES topics (id),
    question_type text NOT NULL CHECK (question_type IN ('single', 'multiple', 'open')),
    content text NOT NULL,
    options jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(options) = 'array'),
    answer_key jsonb,
    grading_criteria jsonb,
    irt_a double precision CHECK (irt_a > 0 AND irt_a < 'Infinity'::double precision),
    irt_b double precision CHECK (irt_b > '-Infinity'::double precision AND irt_b < 'Infinity'::double precision),
    calibration_version text CHECK (btrim(calibration_version) <> ''),
    UNIQUE (question_id, version_no),
    CHECK (
        question_type = 'open'
        OR (jsonb_array_length(options) >= 2 AND answer_key IS NOT NULL AND answer_key <> 'null'::jsonb)
    ),
    CHECK (num_nonnulls(irt_a, irt_b, calibration_version) IN (0, 3))
);

CREATE TABLE tests (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title text NOT NULL
);

CREATE TABLE test_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    test_id uuid NOT NULL REFERENCES tests (id),
    version_no integer NOT NULL CHECK (version_no > 0),
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published')),
    published_at timestamptz,
    UNIQUE (test_id, version_no),
    CHECK ((status = 'published') = (published_at IS NOT NULL))
);

CREATE TABLE test_items (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    test_version_id uuid NOT NULL REFERENCES test_versions (id),
    question_version_id uuid NOT NULL REFERENCES question_versions (id),
    position integer NOT NULL CHECK (position > 0),
    UNIQUE (test_version_id, position),
    UNIQUE (id, test_version_id)
);

CREATE TABLE assignments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    test_version_id uuid NOT NULL REFERENCES test_versions (id),
    employee_id uuid NOT NULL,
    assigned_by uuid NOT NULL,
    source_group_id uuid,
    available_from timestamptz NOT NULL DEFAULT now(),
    deadline timestamptz NOT NULL,
    max_attempts integer NOT NULL DEFAULT 1 CHECK (max_attempts > 0),
    time_limit_minutes integer CHECK (time_limit_minutes > 0),
    UNIQUE (id, test_version_id),
    CHECK (deadline > available_from)
);

CREATE TABLE attempts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id uuid NOT NULL,
    test_version_id uuid NOT NULL,
    attempt_no integer NOT NULL CHECK (attempt_no > 0),
    status text NOT NULL DEFAULT 'in_progress'
        CHECK (status IN ('in_progress', 'completed', 'expired')),
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    theta double precision CHECK (theta > '-Infinity'::double precision AND theta < 'Infinity'::double precision),
    theta_se double precision CHECK (theta_se > 0 AND theta_se < 'Infinity'::double precision),
    passed boolean,
    proctoring_result jsonb CHECK (jsonb_typeof(proctoring_result) = 'object'),
    UNIQUE (assignment_id, attempt_no),
    UNIQUE (id, test_version_id),
    FOREIGN KEY (assignment_id, test_version_id) REFERENCES assignments (id, test_version_id),
    CHECK (finished_at >= started_at),
    CHECK ((status = 'in_progress') = (finished_at IS NULL)),
    CHECK ((theta IS NULL) = (theta_se IS NULL)),
    CHECK (finished_at IS NOT NULL OR (theta IS NULL AND passed IS NULL))
);

CREATE TABLE attempt_items (
    attempt_id uuid NOT NULL,
    position integer NOT NULL CHECK (position > 0),
    test_item_id uuid NOT NULL,
    test_version_id uuid NOT NULL,
    status text NOT NULL DEFAULT 'presented' CHECK (status IN ('presented', 'answered', 'skipped')),
    response jsonb,
    is_correct boolean,
    presented_at timestamptz NOT NULL DEFAULT now(),
    answered_at timestamptz,
    PRIMARY KEY (attempt_id, position),
    FOREIGN KEY (attempt_id, test_version_id) REFERENCES attempts (id, test_version_id),
    FOREIGN KEY (test_item_id, test_version_id) REFERENCES test_items (id, test_version_id),
    CHECK (response IS NULL OR response <> 'null'::jsonb),
    CHECK ((status = 'answered') = (response IS NOT NULL)),
    CHECK ((status = 'answered') = (answered_at IS NOT NULL)),
    CHECK (answered_at >= presented_at),
    CHECK (status = 'answered' OR is_correct IS NULL)
);

COMMENT ON COLUMN questions.approved_draft_id IS 'UUID согласованного черновика из базы знаний. NULL для вопроса, созданного вручную.';
COMMENT ON COLUMN assignments.employee_id IS 'UUID получателя назначения из сервиса оргструктуры.';
COMMENT ON COLUMN assignments.assigned_by IS 'UUID пользователя, создавшего назначение.';
COMMENT ON COLUMN assignments.source_group_id IS 'UUID группы из сервиса оргструктуры для группового назначения.';
COMMENT ON COLUMN attempts.theta IS 'Итоговая оценка подготовленности по IRT. NULL, если оценка ещё не рассчитана.';
COMMENT ON COLUMN attempts.theta_se IS 'Стандартная ошибка оценки theta.';
COMMENT ON COLUMN attempts.passed IS 'Признак успешной сдачи. NULL для диагностики или до принятия решения.';
COMMENT ON COLUMN attempt_items.test_version_id IS 'Составные FK обеспечивают принадлежность задания к версии теста этой попытки.';
COMMENT ON COLUMN attempt_items.is_correct IS 'Бинарная оценка ответа для 2PL. NULL до проверки и для пропусков.';

-- Дополнительные гарантии для поэлементного CAT.
CREATE UNIQUE INDEX one_presentation ON attempt_items (attempt_id, test_item_id);
CREATE UNIQUE INDEX one_pending_item ON attempt_items (attempt_id) WHERE status = 'presented';
CREATE UNIQUE INDEX one_open_attempt ON attempts (assignment_id) WHERE status = 'in_progress';

CREATE VIEW presented_questions AS
    SELECT id, content, question_type, options FROM question_versions;

CREATE FUNCTION freeze_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Создайте новую редакцию вопроса';
END;
$$;
CREATE TRIGGER immutable_revision BEFORE UPDATE ON question_versions
    FOR EACH ROW EXECUTE FUNCTION freeze_revision();

CREATE FUNCTION edit_test_items() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.test_version_id <> OLD.test_version_id THEN
        RAISE EXCEPTION 'Задание нельзя переносить между версиями';
    END IF;
    PERFORM FROM test_versions
    WHERE id = CASE WHEN TG_OP = 'DELETE' THEN OLD.test_version_id ELSE NEW.test_version_id END
        AND status = 'draft' FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'Изменять можно только черновик'; END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER edit_items BEFORE INSERT OR UPDATE OR DELETE ON test_items
    FOR EACH ROW EXECUTE FUNCTION edit_test_items();

-- Для автоматической проверки варианты задаются неповторяющимися строками.
CREATE FUNCTION valid_cat_key(kind text, choices jsonb, solution jsonb)
RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE
        WHEN solution IS NULL THEN false
        WHEN kind = 'open' THEN jsonb_typeof(solution) = 'string' AND btrim(solution #>> '{}') <> ''
        WHEN EXISTS (SELECT FROM jsonb_array_elements(choices) x WHERE jsonb_typeof(x) <> 'string')
            OR jsonb_array_length(choices) <> (SELECT count(DISTINCT x) FROM jsonb_array_elements(choices) x)
            THEN false
        WHEN kind = 'single' THEN jsonb_typeof(solution) = 'string' AND choices @> solution
        WHEN jsonb_typeof(solution) = 'array' THEN jsonb_array_length(solution) > 0
            AND choices @> solution
            AND jsonb_array_length(solution) = (SELECT count(DISTINCT x) FROM jsonb_array_elements(solution) x)
        ELSE false
    END;
$$;

CREATE FUNCTION check_publication() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'INSERT' AND OLD.status = 'published' THEN
        RAISE EXCEPTION 'Опубликованная версия неизменяема';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF NEW.status = 'draft' THEN RETURN NEW; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM test_items i JOIN question_versions q ON q.id = i.question_version_id
        WHERE i.test_version_id = NEW.id
        HAVING count(*) > 0 AND count(DISTINCT q.question_id) = count(*)
            AND count(q.calibration_version) = count(*) AND count(DISTINCT q.calibration_version) = 1
            AND bool_and(valid_cat_key(q.question_type, q.options, q.answer_key))
    ) THEN
        RAISE EXCEPTION 'CAT требует неповторяющихся вопросов с ключами и общей калибровкой 2PL';
    END IF;
    NEW.published_at = statement_timestamp();
    RETURN NEW;
END;
$$;
CREATE TRIGGER publish_version BEFORE INSERT OR UPDATE OR DELETE ON test_versions
    FOR EACH ROW EXECUTE FUNCTION check_publication();

CREATE FUNCTION require_published_assignment() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT FROM test_versions WHERE id = NEW.test_version_id AND status = 'published') THEN
        RAISE EXCEPTION 'Назначить можно только опубликованную версию';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER assign_version BEFORE INSERT OR UPDATE OF test_version_id ON assignments
    FOR EACH ROW EXECUTE FUNCTION require_published_assignment();
""")


def downgrade() -> None:
    op.execute("DROP VIEW presented_questions")
    for table in reversed(TABLES):
        op.drop_table(table)
    op.execute("DROP FUNCTION require_published_assignment()")
    op.execute("DROP FUNCTION check_publication()")
    op.execute("DROP FUNCTION valid_cat_key(text, jsonb, jsonb)")
    op.execute("DROP FUNCTION edit_test_items()")
    op.execute("DROP FUNCTION freeze_revision()")
