"""Import the fictional company release and inspect with a restricted SQL role."""
from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit, urlunsplit

from dotenv import dotenv_values, set_key
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from audit_storage.settings import ROOT, Settings
from .validation import PRIMARY_KEYS, validate_data


INSPECTOR_TABLES = tuple(name for name in PRIMARY_KEYS if name.startswith('directory_')) + ('knowledge_document_versions',)
ROLE_KEYS = {'datn_chatbot': 'POSTGRES_CHATBOT_DSN', 'datn_inspector': 'POSTGRES_INSPECTOR_DSN'}
EXTRA_SCHEMA = """
CREATE TABLE IF NOT EXISTS knowledge.document_releases (
    version_id text PRIMARY KEY REFERENCES knowledge.document_versions(version_id),
    directory_facts jsonb NOT NULL CHECK (jsonb_typeof(directory_facts) = 'array')
);
CREATE TABLE IF NOT EXISTS knowledge.inspection_reports (
    report_key text PRIMARY KEY,
    input_digest text NOT NULL,
    aggregate_report jsonb NOT NULL,
    computed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
REVOKE ALL ON knowledge.document_releases, knowledge.inspection_reports FROM PUBLIC, datn_chatbot;
GRANT SELECT ON knowledge.document_releases, knowledge.inspection_reports TO datn_inspector;
GRANT INSERT, UPDATE, DELETE ON knowledge.audit_findings TO datn_inspector;
"""


def table_identifier(stem):
    for schema in ('directory', 'hr_private', 'knowledge', 'evaluation'):
        if stem.startswith(schema + '_'):
            return sql.Identifier(schema, stem[len(schema) + 1:])
    raise ValueError('Unknown dataset table')


def role_dsn(role: str) -> str:
    values = dotenv_values(ROOT / '.env.storage')
    key = ROLE_KEYS[role]
    result = os.environ.get(key, values.get(key))
    if not result:
        raise RuntimeError('Company dataset roles are not configured; run its database import first.')
    return result


def provision_roles(settings: Settings) -> None:
    path = ROOT / '.env.storage'
    values = dotenv_values(path)
    parsed = urlsplit(settings.postgres_admin_dsn)
    if parsed.scheme not in {'postgres', 'postgresql'} or '@' not in parsed.netloc:
        raise ValueError('Local role provisioning requires the configured PostgreSQL URI.')
    pending = {}
    with psycopg.connect(settings.postgres_admin_dsn, connect_timeout=5) as c:
        for role, key in ROLE_KEYS.items():
            configured = os.environ.get(key, values.get(key))
            exists = c.execute('SELECT rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolbypassrls FROM pg_roles WHERE rolname=%s', (role,)).fetchone()
            if exists:
                if configured:
                    continue
                if exists[0] or any(exists[1:]):
                    raise ValueError('An existing company role has no local credential configuration.')
            password = secrets.token_urlsafe(32)
            if exists:
                c.execute(sql.SQL('ALTER ROLE {} LOGIN PASSWORD {} NOINHERIT').format(sql.Identifier(role), sql.Literal(password)))
            else:
                c.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS').format(sql.Identifier(role), sql.Literal(password)))
            pending[key] = urlunsplit(parsed._replace(netloc=role + ':' + password + '@' + parsed.netloc.rsplit('@', 1)[1]))
    for key, value in pending.items():
        set_key(str(path), key, value, quote_mode='never')


def _inputs(folder):
    return [json.loads(line) for line in (folder / 'inspector_inputs.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]


def import_data(folder: Path | str, settings: Settings | None = None) -> dict:
    folder = Path(folder).resolve()
    validation = validate_data(folder)
    settings = settings or Settings.from_env()
    provision_roles(settings)
    with psycopg.connect(settings.postgres_admin_dsn, connect_timeout=5) as c:
        c.execute('SELECT pg_advisory_xact_lock(%s)', (424218060,))
        c.execute((ROOT / 'schema.sql').read_text(encoding='utf-8'))
        c.execute(EXTRA_SCHEMA)
        tables = [table_identifier(name) for name in PRIMARY_KEYS]
        tables += [sql.Identifier('knowledge', 'inspection_reports')]
        # Explicit table list, without CASCADE, cannot empty unrelated demo stores.
        c.execute(sql.SQL('TRUNCATE TABLE {}').format(sql.SQL(', ').join(tables)))
        for stem in PRIMARY_KEYS:
            with (folder/(stem+'.csv')).open(encoding='utf-8-sig',newline='') as f:
                columns = next(csv.reader(f))
            with c.cursor().copy(sql.SQL('COPY {} ({}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE, ENCODING \'UTF8\')').format(table_identifier(stem),sql.SQL(',').join(sql.Identifier(name) for name in columns))) as writer:
                with (folder / (stem + '.csv')).open('rb') as stream:
                    for block in iter(lambda: stream.read(65536), b''):
                        writer.write(block)
        for row in _inputs(folder):
            if 'directory_facts' in row:
                c.execute('INSERT INTO knowledge.document_releases(version_id,directory_facts) VALUES (%s,%s) ON CONFLICT(version_id) DO UPDATE SET directory_facts=EXCLUDED.directory_facts', (row['version_id'], Jsonb(row['directory_facts'])))
        c.execute('REVOKE ALL ON ALL TABLES IN SCHEMA hr_private, evaluation FROM PUBLIC, datn_chatbot, datn_inspector')
    return {'status': 'imported', 'database': 'datn_demo', 'counts': validation['counts']}


def _json_rows(rows):
    return [{key: ('' if value is None else value.isoformat() if hasattr(value, 'isoformat') else str(value)) for key, value in row.items()} for row in rows]


def inspector_snapshot() -> tuple[dict, list, int, str]:
    tables = {}
    with psycopg.connect(role_dsn('datn_inspector'), connect_timeout=5, row_factory=dict_row) as c:
        c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        for stem in INSPECTOR_TABLES:
            order = sql.SQL(', ').join(sql.Identifier(k) for k in PRIMARY_KEYS[stem])
            rows = c.execute(sql.SQL('SELECT * FROM {} ORDER BY {}').format(table_identifier(stem), order)).fetchall()
            tables[stem] = _json_rows(rows)
        releases = {row['version_id']: row['directory_facts'] for row in c.execute('SELECT version_id,directory_facts FROM knowledge.document_releases').fetchall()}
        metadata = c.execute("SELECT seed,profile FROM knowledge.dataset_metadata WHERE dataset_id='company_rag'").fetchone()
    inputs = [{**doc, **({'directory_facts': releases[doc['version_id']]} if doc['version_id'] in releases else {})} for doc in tables['knowledge_document_versions']]
    return tables, inputs, metadata['seed'], metadata['profile']


def chatbot_chunks() -> dict:
    """Exercise the chatbot credential: no staging query is available here."""
    with psycopg.connect(role_dsn('datn_chatbot'), connect_timeout=5, row_factory=dict_row) as c:
        c.execute('SET TRANSACTION READ ONLY')
        rows = c.execute('SELECT chunk_id,version_id,chunk_index,chunk_text FROM knowledge.document_chunks ORDER BY version_id,chunk_index').fetchall()
    return {'role': 'datn_chatbot', 'embedding_status': 'not_generated', 'chunks': rows}


def inspect_database() -> dict:
    from .scoring import snapshot_digest
    tables, inputs, seed, profile = inspector_snapshot()
    digest = snapshot_digest(tables, inputs, seed=seed, profile=profile)
    with psycopg.connect(role_dsn('datn_inspector'), connect_timeout=5, row_factory=dict_row) as c:
        row = c.execute("SELECT input_digest,aggregate_report FROM knowledge.inspection_reports WHERE report_key='inspection'").fetchone()
    if not row or row['input_digest'] != digest:
        raise RuntimeError('The current company input has not been scored; run company_rag.storage score.')
    result = row['aggregate_report']
    result['storage_backend'] = 'postgresql'
    return result


def compute_and_store(folder: Path | str, settings: Settings | None = None) -> dict:
    from .scoring import evaluate_inspection, snapshot_digest, ALLOWED_TABLES
    folder = Path(folder)
    settings = settings or Settings.from_env()
    manifest = json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    file_tables = {}
    for stem in ALLOWED_TABLES:
        with (folder/(stem+'.csv')).open(encoding='utf-8-sig',newline='') as f:
            file_tables[stem] = list(csv.DictReader(f))
    file_digest = snapshot_digest(file_tables,_inputs(folder),seed=manifest['seed'],profile=manifest.get('profile','demo'))
    tables, inputs, seed, profile = inspector_snapshot()
    from .scoring import inspect_records
    if snapshot_digest(tables,inputs,seed=seed,profile=profile) != file_digest:
        raise ValueError('Imported inspector evidence differs from generated files.')
    result = inspect_records(tables, inspector_inputs=inputs, seed=seed, profile=profile)
    evaluation = evaluate_inspection(folder, result)
    with psycopg.connect(role_dsn('datn_inspector'), connect_timeout=5) as c:
        c.execute('DELETE FROM knowledge.audit_findings')
        i = 0
        for document in result['documents']:
            for finding in document.get('findings', []):
                i += 1
                c.execute('INSERT INTO knowledge.audit_findings(finding_id,version_id,masked_key,candidate_employee_id,score,evidence,decision) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                          (f'F{i:04d}', document['version_id'], finding.get('masked_key') or None,
                           finding.get('candidate_employee_id'), finding.get('score'), Jsonb(finding.get('evidence', [])), finding['decision']))
    with psycopg.connect(settings.postgres_admin_dsn, connect_timeout=5) as c:
        c.execute("INSERT INTO knowledge.inspection_reports(report_key,input_digest,aggregate_report) VALUES ('current',%s,%s) ON CONFLICT(report_key) DO UPDATE SET input_digest=EXCLUDED.input_digest,aggregate_report=EXCLUDED.aggregate_report,computed_at=clock_timestamp()", (result['input_digest'], Jsonb(evaluation)))
        c.execute("INSERT INTO knowledge.inspection_reports(report_key,input_digest,aggregate_report) VALUES ('inspection',%s,%s) ON CONFLICT(report_key) DO UPDATE SET input_digest=EXCLUDED.input_digest,aggregate_report=EXCLUDED.aggregate_report,computed_at=clock_timestamp()", (result['input_digest'], Jsonb({**result,'evaluation':evaluation})))
    output = ROOT / 'reports/company_rag_inspection.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({**result, 'evaluation': evaluation}, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {'status': 'scored', 'summary': result['summary'], 'evaluation': evaluation, 'findings': i}


def verify_permissions() -> dict:
    checks = {}
    for role in ROLE_KEYS:
        with psycopg.connect(role_dsn(role), autocommit=True, connect_timeout=5) as c:
            checks[role] = {'directory_employees': c.execute('SELECT count(*) FROM directory.employees').fetchone()[0],
                            'approved_chunks': c.execute('SELECT count(*) FROM knowledge.document_chunks').fetchone()[0]}
            denied = ['hr_private.payroll', 'hr_private.hr_requests', 'evaluation.link_ground_truth', 'evaluation.qa_tests']
            if role == 'datn_chatbot':
                denied += ['knowledge.document_versions', 'knowledge.document_releases', 'knowledge.audit_findings']
            else:
                checks[role]['staging_documents'] = c.execute("SELECT count(*) FROM knowledge.document_versions WHERE status='draft'").fetchone()[0]
            for table in denied:
                try:
                    c.execute(sql.SQL('SELECT 1 FROM {} LIMIT 1').format(sql.Identifier(*table.split('.'))))
                except psycopg.errors.InsufficientPrivilege:
                    checks[role][table] = 'denied'
                else:
                    raise ValueError('Unexpected permission to a restricted company table.')
    return {'status': 'passed', 'roles': checks}


def main():
    import sys
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('import', 'score', 'verify-permissions'))
    parser.add_argument('--data', default=str(ROOT / 'data/company_rag'))
    args = parser.parse_args()
    try:
        result = import_data(args.data) if args.command == 'import' else compute_and_store(args.data) if args.command == 'score' else verify_permissions()
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as error:
        print(json.dumps({'status': 'failed', 'error_type': type(error).__name__, 'message': 'Xem cấu hình và kiểm tra dữ liệu; thông tin xác thực không được in.'}, ensure_ascii=False))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
