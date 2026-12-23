from __future__ import annotations


class TypeDocumentNotFound(Exception):
    pass


class StaleVersion(Exception):
    """`base_version` didn't match the current highest version — someone else saved first."""

    def __init__(self, expected: int, got: int) -> None:
        super().__init__(f"expected base_version {expected}, got {got}")
        self.expected = expected
        self.got = got


class InvalidDocument(Exception):
    """JSON or schema validation failed — carries the same message the `syntax`/`schema`
    checks show."""


class InstanceOverrideNotFound(Exception):
    pass
