"""Import and verify v3.2 release snapshots in project-local Neo4j."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from audit_storage.local import NEO_PORT
from audit_storage.neo4j_store import Neo4jStore
from audit_storage.settings import Settings

from .two_key_dataset import STANDARD, destination_for, read_dataset
from .two_key_validation import validate_dataset
from .v3_dataset import json_bytes


def sync_releases(folder, *, write=False):
    validate_dataset(folder, reproduce=False)
    manifest, files = read_dataset(folder)
    settings = Settings.from_env()
    uri = urlsplit(settings.neo4j_uri)
    if uri.hostname not in {"localhost", "127.0.0.1", "::1"} or uri.port != NEO_PORT:
        raise ValueError("Snapshot hai khóa phải dùng Neo4j localhost của dự án.")
    store = Neo4jStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password, settings.neo4j_database)
    snapshot_rows = []
    release_id = sha256(json_bytes(manifest)).hexdigest()
    try:
        if write:
            store.init_schema()
        for corpus in manifest["corpora"]:
            relative = f"release/{corpus}.json"
            graph = json.loads(files[relative])
            nodes, triples = graph["nodes"], list(map(tuple, graph["triples"]))
            artifact_hash = manifest["files"][relative]["sha256"]
            key = (f'{manifest["dataset"]}:v3.2:{manifest["variant"]}:{manifest["seed"]}:'
                   f'{corpus}:{manifest["plan_sha256"]}:{artifact_hash}')
            triple_hash = sha256("".join("\t".join(triple) + "\n" for triple in triples).encode()).hexdigest()
            meta = {"graph_key": key, "dataset": manifest["dataset"], "corpus": corpus,
                    "release_id": release_id, "graph_hash": triple_hash,
                    "node_count": len(nodes), "edge_count": len(triples)}
            if write:
                store.import_graph(meta, nodes, triples)
            stored = store.read_graph(key)
            if (any(stored["metadata"].get(field) != value for field, value in meta.items())
                    or stored["entities"] != nodes or stored["triples"] != triples):
                raise ValueError("Snapshot Neo4j không khớp bản phát hành v3.2.")
            snapshot_rows.append({"corpus": corpus, "artifact_sha256": artifact_hash, "node_count": len(nodes),
                                  "edge_count": len(triples)})
    finally:
        store.close()
    return {"status": "imported" if write else "verified", "seed": manifest["seed"],
            "variant": manifest["variant"], "snapshots": snapshot_rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("import", "verify"))
    parser.add_argument("--seed", type=int, default=4242)
    parser.add_argument("--variant", default=STANDARD)
    parser.add_argument("--data", type=Path)
    args = parser.parse_args()
    try:
        result = sync_releases(args.data or destination_for(args.seed, args.variant), write=args.operation == "import")
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Không đồng bộ được snapshot v3.2. {error}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
