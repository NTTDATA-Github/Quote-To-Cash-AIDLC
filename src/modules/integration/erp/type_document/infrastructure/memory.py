"""In-memory repositories — the memory composition profile, and unit tests."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..domain.models import InstanceOverride, TypeDocumentVersion


class MemoryTypeDocumentRepository:
    def __init__(self) -> None:
        self._versions: dict[str, list[TypeDocumentVersion]] = {}

    def get_live(self, erp_type: str) -> TypeDocumentVersion | None:
        return next((v for v in self._versions.get(erp_type, []) if v.status == "live"), None)

    def get_draft(self, erp_type: str) -> TypeDocumentVersion | None:
        drafts = [v for v in self._versions.get(erp_type, []) if v.status == "draft"]
        return max(drafts, key=lambda v: v.version) if drafts else None

    def get_version(self, erp_type: str, version: int) -> TypeDocumentVersion | None:
        return next((v for v in self._versions.get(erp_type, []) if v.version == version), None)

    def list_versions(self, erp_type: str) -> list[TypeDocumentVersion]:
        return sorted(self._versions.get(erp_type, []), key=lambda v: v.version)

    def max_version(self, erp_type: str) -> int:
        return max((v.version for v in self._versions.get(erp_type, [])), default=0)

    def add(self, doc: TypeDocumentVersion) -> None:
        self._versions.setdefault(doc.erp_type, []).append(doc)

    def mark_live(self, erp_type: str, version: int, approver: str, approved_at: str) -> None:
        rows = self._versions.get(erp_type, [])
        for index, row in enumerate(rows):
            if row.status == "live":
                rows[index] = row.model_copy(update={"status": "retired"})
            elif row.version == version:
                rows[index] = row.model_copy(
                    update={"status": "live", "approved_at": approved_at, "approved_by": approver}
                )


class MemoryInstanceOverrideRepository:
    def __init__(self) -> None:
        self._overrides: dict[str, InstanceOverride] = {}

    def get(self, erp_instance_id: str) -> InstanceOverride | None:
        return self._overrides.get(erp_instance_id)

    def save(self, override: InstanceOverride) -> None:
        self._overrides[override.erp_instance_id] = override

    def list_for_type(self, erp_type: str) -> list[InstanceOverride]:
        return [o for o in self._overrides.values() if o.erp_type == erp_type]
