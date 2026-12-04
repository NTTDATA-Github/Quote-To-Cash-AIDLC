"""The ERP types an operator can connect without a developer, and the fields each one asks for.

The UI builds its add/edit form from this list, so adding an ERP here (plus its adapter in
`integration/erp/infrastructure/registry.py`) is the whole change — no screen to write.
An ERP missing from this list can still be onboarded through the "Other" path.
"""

from __future__ import annotations

from dataclasses import dataclass

# Where a field's value goes when the connection is saved.
#   LABEL      -> instance_label          BASE_URL   -> base_url
#   CREDENTIAL -> credentials[key]        SECRET     -> the stored secret (never returned)
TARGET_LABEL = "LABEL"
TARGET_BASE_URL = "BASE_URL"
TARGET_CREDENTIAL = "CREDENTIAL"
TARGET_SECRET = "SECRET"


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    hint: str
    target: str
    secret: bool = False


@dataclass(frozen=True)
class ErpSpec:
    code: str  # the stored erp_type, e.g. "ODOO"
    name: str  # what the operator sees
    auth_type: str  # AuthType name, e.g. "BASIC"
    fields: tuple[FieldSpec, ...]


ERP_CATALOG: tuple[ErpSpec, ...] = (
    ErpSpec(
        code="ODOO",
        name="Odoo",
        auth_type="BASIC",
        fields=(
            FieldSpec(
                key="instance_label",
                label="Name",
                hint="What your team calls this system",
                target=TARGET_LABEL,
            ),
            FieldSpec(
                key="base_url",
                label="Web address",
                hint="The address you open in your browser, e.g. http://odoo.example.com:8069",
                target=TARGET_BASE_URL,
            ),
            FieldSpec(
                key="database",
                label="Database",
                hint="The database name shown when you sign in",
                target=TARGET_CREDENTIAL,
            ),
            FieldSpec(
                key="username",
                label="Login",
                hint="The user name you sign in with",
                target=TARGET_CREDENTIAL,
            ),
            FieldSpec(
                key="password",
                label="Password",
                hint="Stored encrypted; leave blank when editing to keep the current one",
                target=TARGET_SECRET,
                secret=True,
            ),
        ),
    ),
    ErpSpec(
        code="NETSUITE",
        name="NetSuite",
        # NetSuite's real auth is OAuth 1.0a request signing (TBA) — a fresh HMAC-SHA256
        # signature per request, not a static header any AuthType strategy can produce
        # (see erp_auth/strategies.py's module docstring). NONE here is honest, not a
        # placeholder: NetSuiteAdapter signs every request itself from `credentials`/
        # `secret` below, bypassing auth_type entirely, the same as delivery does.
        # "Test connection" (the generic probe) can't verify a NetSuite connection for the
        # same reason; use Submit order or Discover orders to prove it's reachable instead.
        auth_type="NONE",
        fields=(
            FieldSpec(
                key="instance_label",
                label="Name",
                hint="What your team calls this system",
                target=TARGET_LABEL,
            ),
            FieldSpec(
                key="base_url",
                label="Account URL",
                hint="Your NetSuite account's REST base address, e.g. https://1234567.suitetalk.api.netsuite.com",
                target=TARGET_BASE_URL,
            ),
            FieldSpec(
                key="account_id",
                label="Account ID",
                hint="The NetSuite account id, e.g. 1234567",
                target=TARGET_CREDENTIAL,
            ),
            FieldSpec(
                key="consumer_key",
                label="Consumer key",
                hint="From the NetSuite integration record",
                target=TARGET_CREDENTIAL,
            ),
            FieldSpec(
                key="token_id",
                label="Token ID",
                hint="From the NetSuite access token",
                target=TARGET_CREDENTIAL,
            ),
            FieldSpec(
                key="secret",
                label="Consumer + token secret",
                hint='Stored encrypted. Paste as JSON: {"consumer_secret": "...", '
                '"token_secret": "..."}',
                target=TARGET_SECRET,
                secret=True,
            ),
        ),
    ),
)


def find_erp(code: str) -> ErpSpec | None:
    return next((spec for spec in ERP_CATALOG if spec.code == code), None)
