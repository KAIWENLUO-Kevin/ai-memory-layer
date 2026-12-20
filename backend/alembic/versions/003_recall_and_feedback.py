"""Harden daily recall events and feedback history."""

from alembic import op

revision = "003"
down_revision = "002"

CHECKS = (
    ("recall_events", "ck_recall_surface", "surface IN ('daily_home','search','context_sidebar')"),
    ("recall_events", "ck_recall_rank_positive", "rank_position >= 1"),
    (
        "feedback_actions",
        "ck_feedback_action",
        "action IN ('open','snooze','done','not_useful','archive')",
    ),
    (
        "feedback_actions",
        "ck_feedback_snooze_until",
        "(action = 'snooze' AND snooze_until IS NOT NULL) OR (action <> 'snooze' AND snooze_until IS NULL)",
    ),
)
INDEXES = (
    ("recall_events", "ix_recall_events_surface_shown", ["surface", "shown_at"]),
    ("feedback_actions", "ix_feedback_actions_memory_created", ["memory_id", "created_at"]),
    (
        "memory_items",
        "ix_memory_items_recall_candidates",
        ["processing_status", "consumption_status", "next_review_at", "created_at"],
    ),
)


def _foreign_keys(upgrading):
    for table, column, parent, action in (
        ("recall_events", "memory_id", "memory_items", "CASCADE"),
        ("feedback_actions", "memory_id", "memory_items", "CASCADE"),
        ("feedback_actions", "recall_event_id", "recall_events", "SET NULL"),
    ):
        name = f"{table}_{column}_fkey"
        op.drop_constraint(name, table, type_="foreignkey")
        op.create_foreign_key(
            name, table, parent, [column], ["id"], ondelete=action if upgrading else None
        )


def upgrade():
    for table, name, condition in CHECKS:
        op.create_check_constraint(name, table, condition)
    for table, name, columns in INDEXES:
        op.create_index(name, table, columns)
    _foreign_keys(True)


def downgrade():
    _foreign_keys(False)
    for table, name, _ in INDEXES:
        op.drop_index(name, table_name=table)
    for table, name, _ in CHECKS:
        op.drop_constraint(name, table, type_="check")
