"""Add attachment_text to messages: a user turn's image descriptions, kept so later turns still have them.

The captioner's description of an attached image used to ride on that one turn only; history stored the
typed text, so a follow-up about the same image had nothing to go on (PLAN 4.30, 2026-11-09).

Revision ID: 011
Revises: 010
Create Date: 2026-11-09 00:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "011"
down_revision: Union[str, None] = "010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "messages" in inspector.get_table_names():
        columns = [col["name"] for col in inspector.get_columns("messages")]
        with op.batch_alter_table("messages") as batch_op:
            if "attachment_text" not in columns:
                batch_op.add_column(sa.Column("attachment_text", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch_op:
        batch_op.drop_column("attachment_text")
