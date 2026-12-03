"""Storage settings, kept separate from LLM credentials and safe to describe."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


@dataclass(repr=False)
class Settings:
    backend: str = "files"
    neo4j_uri: str = "bolt://127.0.0.1:17687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = field(default="", repr=False)
    neo4j_database: str = "neo4j"
    postgres_admin_dsn: str = field(default="", repr=False)
    postgres_audit_dsn: str = field(default="", repr=False)
    postgres_vault_dsn: str = field(default="", repr=False)
    vault_encryption_key: str = field(default="", repr=False)

    @classmethod
    def from_env(cls, env_file: Path | str | None = None) -> "Settings":
        path = Path(env_file) if env_file else ROOT / ".env.storage"
        values = dict(dotenv_values(path)) if path.is_file() else {}
        names = {
            "backend": "AUDIT_STORAGE_BACKEND", "neo4j_uri": "NEO4J_URI",
            "neo4j_user": "NEO4J_USER", "neo4j_password": "NEO4J_PASSWORD",
            "neo4j_database": "NEO4J_DATABASE", "postgres_admin_dsn": "POSTGRES_ADMIN_DSN",
            "postgres_audit_dsn": "POSTGRES_AUDIT_DSN", "postgres_vault_dsn": "POSTGRES_VAULT_DSN",
            "vault_encryption_key": "VAULT_ENCRYPTION_KEY",
        }
        result = cls(**{key: os.environ.get(name, values.get(name)) for key, name in names.items()
                        if os.environ.get(name, values.get(name)) is not None})
        if result.backend not in {"files", "database"}:
            raise ValueError("AUDIT_STORAGE_BACKEND must be files or database")
        return result

    def require_database(self, *, admin=False, vault=False) -> None:
        required = [self.neo4j_password, self.postgres_audit_dsn]
        if admin:
            required.append(self.postgres_admin_dsn)
        if vault:
            required.extend([self.postgres_vault_dsn, self.vault_encryption_key])
        if not all(required):
            raise ValueError("Storage configuration is incomplete; run python -m audit_storage setup-local")

    def safe_description(self) -> dict:
        try:
            parsed = urlsplit(self.neo4j_uri)
            host = parsed.hostname or "localhost"
            if ":" in host:
                host = f"[{host}]"
            address = host + (f":{parsed.port}" if parsed.port else "")
            safe_uri = urlunsplit((parsed.scheme, address, "", "", ""))
        except ValueError:
            safe_uri = "<configured>"
        return {"backend": self.backend, "neo4j_uri": safe_uri,
                "neo4j_database": self.neo4j_database,
                "postgres_admin_configured": bool(self.postgres_admin_dsn),
                "postgres_audit_configured": bool(self.postgres_audit_dsn),
                "postgres_vault_configured": bool(self.postgres_vault_dsn),
                "vault_key_configured": bool(self.vault_encryption_key)}
