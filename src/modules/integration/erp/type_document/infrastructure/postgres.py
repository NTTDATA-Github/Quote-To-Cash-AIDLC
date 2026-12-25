"""Postgres-backed repositories — migration 0030's `erp_type_documents` and migration
0035's versioned `erp_instance_overrides`, both append-only, one row per version
(BE-26 gave the latter the same draft/live/retired shape the former always had).
SQLAlchemy Core, same conventions as `mapping/infrastructure/postgres.py`: own `MetaData`,
injected `sessionmaker`, a session per method.

Content is stored as TEXT (see the migration's docstring for why), parsed back into
`TypeDocumentContent`/`InstanceOverrideContent` on read — a row with content that no
longer validates (a schema the document service itself would never have written) is a
bug elsewhere, so this lets that raise rather than silently serving a bad in-memory shape.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Text, select

from ..domain.models import (
    InstanceOverride,
    InstanceOverrideContent,
    TypeDocumentContent,
    TypeDocumentVersion,
)

if TYPE_CHECKING:
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, sessionmaker

_metadata = MetaData()

erp_type_documents_table = Table(
    "erp_type_documents",
    _metadata,
    Column("erp_type", String, primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("status", String, nullable=False),
    Column("content_text", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("created_by", String, nullable=False),
    Column("approved_at", DateTime(timezone=True)),
    Column("approved_by", String),
)

erp_instance_overrides_table = Table(
    "erp_instance_overrides",
    _metadata,
    Column("erp_instance_id", String, primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("erp_type", String, nullable=False),
    Column("status", String, nullable=False),
    Column("content_text", Text, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    Column("updated_by", String, nullable=False),
    Column("approved_at", DateTime(timezone=True)),
    Column("approved_by", String),
)


def _parse_dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _doc_to_model(row: Row) -> TypeDocumentVersion:
    return TypeDocumentVersion(
        erp_type=row.erp_type,
        version=row.version,
        status=row.status,
        content=TypeDocumentContent.model_validate_json(row.content_text),
        created_at=row.created_at.isoformat(),
        created_by=row.created_by,
        approved_at=row.approved_at.isoformat() if row.approved_at else None,
        approved_by=row.approved_by,
    )


def _override_to_model(row: Row) -> InstanceOverride:
    return InstanceOverride(
        erp_instance_id=row.erp_instance_id,
        erp_type=row.erp_type,
        version=row.version,
        status=row.status,
        content=InstanceOverrideContent.model_validate_json(row.content_text),
        updated_at=row.updated_at.isoformat(),
        updated_by=row.updated_by,
        approved_at=row.approved_at.isoformat() if row.approved_at else None,
        approved_by=row.approved_by,
    )


class PostgresTypeDocumentRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_live(self, erp_type: str) -> TypeDocumentVersion | None:
        return self._get_where(erp_type_documents_table.c.status == "live", erp_type)

    def get_draft(self, erp_type: str) -> TypeDocumentVersion | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(erp_type_documents_table)
                .where(
                    erp_type_documents_table.c.erp_type == erp_type,
                    erp_type_documents_table.c.status == "draft",
                )
                .order_by(erp_type_documents_table.c.version.desc())
                .limit(1)
            ).first()
        finally:
            session.close()
        return _doc_to_model(row) if row is not None else None

    def _get_where(self, extra_clause, erp_type: str) -> TypeDocumentVersion | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(erp_type_documents_table).where(
                    erp_type_documents_table.c.erp_type == erp_type, extra_clause
                )
            ).first()
        finally:
            session.close()
        return _doc_to_model(row) if row is not None else None

    def get_version(self, erp_type: str, version: int) -> TypeDocumentVersion | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(erp_type_documents_table).where(
                    erp_type_documents_table.c.erp_type == erp_type,
                    erp_type_documents_table.c.version == version,
                )
            ).first()
        finally:
            session.close()
        return _doc_to_model(row) if row is not None else None

    def list_versions(self, erp_type: str) -> list[TypeDocumentVersion]:
        session = self._session_factory()
        try:
            rows = session.execute(
                select(erp_type_documents_table)
                .where(erp_type_documents_table.c.erp_type == erp_type)
                .order_by(erp_type_documents_table.c.version)
            ).all()
        finally:
            session.close()
        return [_doc_to_model(row) for row in rows]

    def max_version(self, erp_type: str) -> int:
        session = self._session_factory()
        try:
            rows = session.execute(
                select(erp_type_documents_table.c.version).where(
                    erp_type_documents_table.c.erp_type == erp_type
                )
            ).all()
        finally:
            session.close()
        return max((row[0] for row in rows), default=0)

    def add(self, doc: TypeDocumentVersion) -> None:
        session = self._session_factory()
        try:
            session.execute(
                erp_type_documents_table.insert().values(
                    erp_type=doc.erp_type,
                    version=doc.version,
                    status=doc.status,
                    content_text=doc.content.model_dump_json(),
                    created_at=datetime.fromisoformat(doc.created_at),
                    created_by=doc.created_by,
                    approved_at=_parse_dt(doc.approved_at),
                    approved_by=doc.approved_by,
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def mark_live(self, erp_type: str, version: int, approver: str, approved_at: str) -> None:
        session = self._session_factory()
        try:
            session.execute(
                erp_type_documents_table.update()
                .where(
                    erp_type_documents_table.c.erp_type == erp_type,
                    erp_type_documents_table.c.status == "live",
                )
                .values(status="retired")
            )
            session.execute(
                erp_type_documents_table.update()
                .where(
                    erp_type_documents_table.c.erp_type == erp_type,
                    erp_type_documents_table.c.version == version,
                )
                .values(status="live", approved_at=_parse_dt(approved_at), approved_by=approver)
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


class PostgresInstanceOverrideRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def get_live(self, erp_instance_id: str) -> InstanceOverride | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(erp_instance_overrides_table).where(
                    erp_instance_overrides_table.c.erp_instance_id == erp_instance_id,
                    erp_instance_overrides_table.c.status == "live",
                )
            ).first()
        finally:
            session.close()
        return _override_to_model(row) if row is not None else None

    def get_draft(self, erp_instance_id: str) -> InstanceOverride | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(erp_instance_overrides_table)
                .where(
                    erp_instance_overrides_table.c.erp_instance_id == erp_instance_id,
                    erp_instance_overrides_table.c.status == "draft",
                )
                .order_by(erp_instance_overrides_table.c.version.desc())
                .limit(1)
            ).first()
        finally:
            session.close()
        return _override_to_model(row) if row is not None else None

    def get_version(self, erp_instance_id: str, version: int) -> InstanceOverride | None:
        session = self._session_factory()
        try:
            row = session.execute(
                select(erp_instance_overrides_table).where(
                    erp_instance_overrides_table.c.erp_instance_id == erp_instance_id,
                    erp_instance_overrides_table.c.version == version,
                )
            ).first()
        finally:
            session.close()
        return _override_to_model(row) if row is not None else None

    def list_versions(self, erp_instance_id: str) -> list[InstanceOverride]:
        session = self._session_factory()
        try:
            rows = session.execute(
                select(erp_instance_overrides_table)
                .where(erp_instance_overrides_table.c.erp_instance_id == erp_instance_id)
                .order_by(erp_instance_overrides_table.c.version)
            ).all()
        finally:
            session.close()
        return [_override_to_model(row) for row in rows]

    def max_version(self, erp_instance_id: str) -> int:
        session = self._session_factory()
        try:
            rows = session.execute(
                select(erp_instance_overrides_table.c.version).where(
                    erp_instance_overrides_table.c.erp_instance_id == erp_instance_id
                )
            ).all()
        finally:
            session.close()
        return max((row[0] for row in rows), default=0)

    def add(self, override: InstanceOverride) -> None:
        session = self._session_factory()
        try:
            session.execute(
                erp_instance_overrides_table.insert().values(
                    erp_instance_id=override.erp_instance_id,
                    version=override.version,
                    erp_type=override.erp_type,
                    status=override.status,
                    content_text=override.content.model_dump_json(),
                    updated_at=datetime.fromisoformat(override.updated_at),
                    updated_by=override.updated_by,
                    approved_at=_parse_dt(override.approved_at),
                    approved_by=override.approved_by,
                )
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def mark_live(
        self, erp_instance_id: str, version: int, approver: str, approved_at: str
    ) -> None:
        session = self._session_factory()
        try:
            session.execute(
                erp_instance_overrides_table.update()
                .where(
                    erp_instance_overrides_table.c.erp_instance_id == erp_instance_id,
                    erp_instance_overrides_table.c.status == "live",
                )
                .values(status="retired")
            )
            session.execute(
                erp_instance_overrides_table.update()
                .where(
                    erp_instance_overrides_table.c.erp_instance_id == erp_instance_id,
                    erp_instance_overrides_table.c.version == version,
                )
                .values(status="live", approved_at=_parse_dt(approved_at), approved_by=approver)
            )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def list_for_type(self, erp_type: str) -> list[InstanceOverride]:
        session = self._session_factory()
        try:
            rows = session.execute(
                select(erp_instance_overrides_table).where(
                    erp_instance_overrides_table.c.erp_type == erp_type
                )
            ).all()
        finally:
            session.close()
        return [_override_to_model(row) for row in rows]
