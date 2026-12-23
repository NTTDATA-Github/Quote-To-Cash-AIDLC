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


class StaleOverride(Exception):
    """`base_token` didn't match the current override's `updated_at` — someone else saved
    first since the proposal was made. Overrides carry no version number, unlike a type
    document, so `None` stands for "no override existed yet when the proposal was made"."""

    def __init__(self, expected: str | None, got: str | None) -> None:
        super().__init__(f"expected base_token {expected!r}, got {got!r}")
        self.expected = expected
        self.got = got
