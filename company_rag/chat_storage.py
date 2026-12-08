"""Import the approved knowledge and keep contact records in the encrypted vault."""
from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

from psycopg.types.json import Jsonb

from audit_storage.postgres import PostgresStorageError, PostgresStore
from audit_storage.settings import Settings

from .knowledge import CHAT_DATASET, FORMAT, build_knowledge, digest, read_source


CONTACT_FIELDS = ("full_name", "email")


def contact_id(version: str, employee: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{CHAT_DATASET}/{version}/{employee}"))


class KnowledgeStore(PostgresStore):
    def load(self, seed: int) -> tuple[str, dict]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT s.release_id, s.document FROM knowledge.active_snapshots a "
                "JOIN knowledge.snapshots s USING (seed, release_id) WHERE a.seed=%s", (seed,),
            ).fetchone()
        if not row:
            raise PostgresStorageError("Chưa nạp kho tri thức cho seed này.")
        version, document = row["release_id"], row["document"]
        if document["format"] != FORMAT or document["seed"] != seed or version != digest(document):
            raise PostgresStorageError("Kho tri thức không khớp định dạng hoặc SHA-256.")
        return version, document

    def contains_contact(self, version: str, source_id: str) -> bool:
        with self._connect() as connection:
            return connection.execute(
                "SELECT 1 FROM vault.pii_entities WHERE dataset=%s AND release_id=%s "
                "AND entity_type='employee' AND source_id=%s", (CHAT_DATASET, version, source_id),
            ).fetchone() is not None


def prepare(seed: int, settings: Settings) -> dict:
    manifest_raw, source = read_source(seed)
    document = build_knowledge(seed, manifest_raw, source)
    version = digest(document)
    admin = PostgresStore(settings.postgres_admin_dsn)
    vault = PostgresStore(settings.postgres_vault_dsn, settings.vault_encryption_key)
    entities, aliases = [], []
    for row in source["employees"]:
        source_id = contact_id(version, row["id"])
        entities.append({"entity_type": "employee", "source_id": source_id,
                         "fields": {field: row[field] for field in CONTACT_FIELDS}})
        aliases.append({"entity_type": "employee", "source_id": source_id,
                        "identified_key": f"DIR_{source_id.replace('-', '')}"})

    with admin._connect() as connection:
        # Serialize imports for the same seed. Publish only after the vault commit.
        connection.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{CHAT_DATASET}/{seed}",))
        admin.register_release(CHAT_DATASET, version, version)
        imported = vault.import_vault(CHAT_DATASET, version, entities, aliases)
        connection.execute(
            "INSERT INTO knowledge.snapshots(dataset,release_id,seed,document) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING", (CHAT_DATASET, version, seed, Jsonb(document)),
        )
        stored = connection.execute("SELECT document FROM knowledge.snapshots WHERE release_id=%s", (version,)).fetchone()
        if stored["document"] != document:
            raise PostgresStorageError("Nội dung kho tri thức đã lưu không khớp phiên bản.")
        connection.execute(
            "INSERT INTO knowledge.active_snapshots(seed,release_id) VALUES (%s,%s) "
            "ON CONFLICT (seed) DO UPDATE SET release_id=EXCLUDED.release_id", (seed, version),
        )
    return {"status": "ready", "seed": seed, "knowledge_sha256": version,
            "source_manifest_sha256": document["source_manifest_sha256"], "documents": len(document["chunks"]),
            "contacts": imported["entities"]}
