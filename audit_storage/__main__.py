"""Manage the local Neo4j/PostgreSQL storage without printing credentials."""
from __future__ import annotations

import argparse
import json
import sys
from .settings import Settings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Manage graph, vault and audit storage")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("setup-local", "start-local", "stop-local", "migrate", "status"):
        commands.add_parser(name)
    commands.add_parser("import-gateway", aliases=["migrate-gateway"], help="Nhập dữ liệu cũ vào Gateway đã tạo bằng SQL")
    for name in ("import", "verify"):
        command = commands.add_parser(name)
        command.add_argument("--dataset", choices=("all", "fb15k_237"), default="all")
    retire = commands.add_parser("purge-company-x", help="Kiểm kê snapshot Công ty X đã ngừng sử dụng")
    retire.add_argument("--confirm", action="store_true", help="Xác nhận xóa snapshot sau khi kiểm tra bản sao lưu")
    args = parser.parse_args(argv)
    try:
        if args.command in ("setup-local", "start-local"):
            from .local import setup_local
            settings = setup_local()
            result = {"status": "ready", **settings.safe_description()}
        elif args.command == "stop-local":
            from .local import stop_local
            stop_local()
            result = {"status": "stopped"}
        elif args.command in ("import-gateway", "migrate-gateway"):
            from .gateway import GatewayStorageError, import_gateway
            try:
                result = {"status": "imported", **import_gateway()}
            except GatewayStorageError as error:
                print(str(error), file=sys.stderr)
                return 1
        else:
            settings = Settings.from_env()
            settings.require_database(admin=args.command in ("migrate", "import", "purge-company-x"))
            if args.command == "purge-company-x":
                from .retirement import purge_company_x
                result = purge_company_x(settings, confirm=args.confirm)
            elif args.command == "migrate":
                from .postgres import PostgresStore
                from .neo4j_store import Neo4jStore
                postgres = PostgresStore(settings.postgres_admin_dsn)
                postgres.migrate()
                with_neo = Neo4jStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password, settings.neo4j_database)
                try:
                    with_neo.init_schema()
                finally:
                    with_neo.close()
                result = {"status": "migrated"}
            elif args.command in ("import", "verify"):
                from audit_demo.service import DATASET_SPECS
                from .importer import import_datasets, verify_datasets
                datasets = [key for key, spec in DATASET_SPECS.items() if not spec.get("retired")] if args.dataset == "all" else [args.dataset]
                result = (import_datasets if args.command == "import" else verify_datasets)(settings, datasets)
                if args.command == "import":
                    from .local import enable_database
                    enable_database()
                    result["backend"] = "database"
            else:
                from .runtime import create_database_service
                service = create_database_service(settings)
                try:
                    result = service.storage_health()
                    if result["status"] == "ok":
                        corpora = service.public_store.list_corpora()
                        result.update({"datasets": len({row["dataset"] for row in corpora}),
                                       "corpora": len(corpora), "nodes": sum(row["node_count"] for row in corpora),
                                       "edges": sum(row["edge_count"] for row in corpora)})
                finally:
                    service.close()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception:
        # DB exceptions can contain connection info or bound private fields.
        # Dedicated stores expose sanitized errors, but the CLI is conservative
        # even when setup fails before those wrappers have been initialized.
        print("Storage operation failed. Check database status, configuration and private logs; no credentials were printed.")
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
