"""Положение на схеме — по вершинам (таблица vertex_position) вместо столбцов x, y элементов и аппаратов

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vertex_position",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("version_id", sa.Integer(), nullable=False),
        sa.Column("vertex", sa.Integer(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["network_version.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", "vertex"),
    )
    op.create_index(op.f("ix_vertex_position_version_id"), "vertex_position", ["version_id"], unique=False)
    with op.batch_alter_table("element") as b:
        b.drop_column("x")
        b.drop_column("y")
    with op.batch_alter_table("switch_device") as b:
        b.drop_column("x")
        b.drop_column("y")


def downgrade() -> None:
    with op.batch_alter_table("switch_device") as b:
        b.add_column(sa.Column("x", sa.Float(), nullable=True))
        b.add_column(sa.Column("y", sa.Float(), nullable=True))
    with op.batch_alter_table("element") as b:
        b.add_column(sa.Column("x", sa.Float(), nullable=True))
        b.add_column(sa.Column("y", sa.Float(), nullable=True))
    op.drop_index(op.f("ix_vertex_position_version_id"), table_name="vertex_position")
    op.drop_table("vertex_position")
