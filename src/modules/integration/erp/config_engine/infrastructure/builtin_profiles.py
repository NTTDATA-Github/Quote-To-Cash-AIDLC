"""The engine's built-in `Profile`s, shipped as JSON under `builtin_profiles/` so the
MCP server (no database) and a fresh deployment (no profile rows yet) both work out of the
box. A `ProfileRepository` backed by Postgres should fall back to these when a given
`erp_type` has no stored row — see `infrastructure/postgres_profiles.py`."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..domain.models import Profile

_DIR = Path(__file__).parent / "builtin_profiles"


@lru_cache
def _load(erp_type: str) -> Profile | None:
    path = _DIR / f"{erp_type.lower()}.json"
    if not path.is_file():
        return None
    return Profile.model_validate(json.loads(path.read_text(encoding="utf-8")))


class BuiltinProfileRepository:
    """`ProfileRepository` over the shipped JSON profiles — every `erp_type` this engine
    knows about, with no database involved."""

    def get(self, erp_type: str, connection_id: str | None = None) -> Profile | None:
        return _load(erp_type)
