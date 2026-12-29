"""Persist embedding model, dimensions, and vector IDs.

Revision ID: 0004_embeddings
Revises: 0003_documents
Create Date: 2026-12-29
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_embeddings"
down_revision: Union[str, None] = "0003_documents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "document_versions",
        sa.Column("embedding_model", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "document_versions",
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
    )
    op.add_column(
        "document_chunks",
        sa.Column("vector_id", sa.String(length=255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("document_chunks", "vector_id")
    op.drop_column("document_versions", "embedding_dimensions")
    op.drop_column("document_versions", "embedding_model")
