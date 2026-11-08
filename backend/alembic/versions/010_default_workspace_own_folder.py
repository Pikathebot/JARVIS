"""The Default Workspace gets its own folder (PLAN 4.18 phase 5): 001 seeded it with
``workspace_path='.'``, which resolves against the backend's working directory -- ``backend/`` -- so its
file tools and its index worked on Jarvis's own source (318 files indexed on the live database). It
now points at ``<workspace_path setting>/projects/default-workspace``, the folder an internal project
gets. A folder the user chose is left alone: only the seeded ``'.'`` is replaced. The next index pass
drops the files it no longer finds there (``ProjectIndexer.index_project``).

Revision ID: 010
Revises: 009
Create Date: 2026-11-08 00:00:00.000000

"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.config import settings

# revision identifiers, used by Alembic.
revision: str = "010"
down_revision: Union[str, None] = "009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _own_folder() -> str:
    return str(Path(settings.workspace_path) / "projects" / "default-workspace")


def upgrade() -> None:
    op.execute(
        sa.text("UPDATE projects SET workspace_path = :p WHERE id = 'default-workspace' AND workspace_path = '.'")
        .bindparams(p=_own_folder())
    )


def downgrade() -> None:
    op.execute(
        sa.text("UPDATE projects SET workspace_path = '.' WHERE id = 'default-workspace' AND workspace_path = :p")
        .bindparams(p=_own_folder())
    )
