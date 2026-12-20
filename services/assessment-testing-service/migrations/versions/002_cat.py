"""Состояние CAT и ограничения числа показов."""

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects.postgresql import JSONB

revision = "002"
down_revision = "001"


def upgrade() -> None:
    if not context.is_offline_mode():
        # Поддерживаем тома, на которых уже выполнили 002_cat.sql вручную.
        inspector = sa.inspect(op.get_bind())
        columns = {c["name"] for c in inspector.get_columns("attempts")}
        if "cat_policy" in columns:
            items = {c["name"] for c in inspector.get_columns("test_items")}
            indexes = {i["name"] for i in inspector.get_indexes("attempt_items")}
            checks = {c["name"] for c in inspector.get_check_constraints("attempts")}
            if (
                not {"reason", "requirements_met"} <= columns
                or "max_presentations" not in items
                or "presentations_by_item" not in indexes
                or "final_result_only" not in checks
            ):
                raise RuntimeError("Существующая схема не соответствует 002_cat.sql")
            return

    op.drop_constraint("attempts_check3", "attempts", type_="check")
    op.add_column(
        "attempts", sa.Column("cat_policy", JSONB, comment="Параметры CAT при создании попытки.")
    )
    op.add_column("attempts", sa.Column("reason", sa.Text()))
    op.add_column(
        "attempts",
        sa.Column(
            "requirements_met",
            sa.Boolean(),
            comment="Выполнены требования к точности, числу ответов и охвату тем.",
        ),
    )
    op.create_check_constraint(
        "attempts_cat_policy_check", "attempts", "jsonb_typeof(cat_policy) = 'object'"
    )
    op.create_check_constraint(
        "attempts_reason_check",
        "attempts",
        "reason IN ('precision', 'confidence', 'limit', 'expired', 'exhausted')",
    )
    op.create_check_constraint(
        "final_result_only",
        "attempts",
        "finished_at IS NOT NULL OR (passed IS NULL AND reason IS NULL AND requirements_met IS NULL)",
    )
    op.alter_column(
        "attempts", "theta", comment="Текущая или итоговая EAP-оценка подготовленности."
    )
    op.alter_column(
        "attempts", "theta_se", comment="Апостериорное стандартное отклонение подготовленности."
    )
    op.add_column(
        "test_items",
        sa.Column(
            "max_presentations",
            sa.Integer(),
            comment="Лимит показов задания во всех попытках версии. NULL без ограничения.",
        ),
    )
    op.create_check_constraint(
        "test_items_max_presentations_check", "test_items", "max_presentations > 0"
    )
    op.create_index("presentations_by_item", "attempt_items", ["test_item_id"])


def downgrade() -> None:
    op.drop_index("presentations_by_item", table_name="attempt_items")
    op.drop_column("test_items", "max_presentations")
    op.drop_constraint("final_result_only", "attempts", type_="check")
    for column in ("requirements_met", "reason", "cat_policy"):
        op.drop_column("attempts", column)
    op.execute("UPDATE attempts SET theta = NULL, theta_se = NULL WHERE finished_at IS NULL")
    op.create_check_constraint(
        "attempts_check3",
        "attempts",
        "finished_at IS NOT NULL OR (theta IS NULL AND passed IS NULL)",
    )
    op.alter_column(
        "attempts",
        "theta",
        comment="Итоговая оценка подготовленности по IRT. NULL, если оценка ещё не рассчитана.",
    )
    op.alter_column("attempts", "theta_se", comment="Стандартная ошибка оценки theta.")
