from pathlib import Path

from alembic import op

revision = "001"
down_revision = None


def upgrade():
    sql = Path(__file__).with_name("001.sql").read_text(encoding="utf8")
    for statement in sql.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    for name in (
        "results",
        "events",
        "human_handoffs",
        "call_responses",
        "schedule",
        "waiting_list",
        "visits",
        "technician_availability",
        "slot_config",
        "technician_skills",
        "technicians",
        "customers",
    ):
        op.drop_table(name)
