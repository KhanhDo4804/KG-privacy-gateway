"""Project-local Windows databases; never modify existing system clusters."""
from __future__ import annotations

import hashlib
import base64
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import time
from urllib.request import urlopen
from zipfile import ZipFile

from .settings import ROOT, Settings

STATE = ROOT / "data/private/storage"
RUNTIME = ROOT / "tmp/storage-runtime"
PG_BIN = Path("C:/Program Files/PostgreSQL/17/bin")
JAVA = Path("C:/Program Files/Eclipse Adoptium/jdk-17.0.20.101-hotspot/bin/java.exe")
NEO_VERSION = "5.26.32"
NEO_HOME = RUNTIME / f"neo4j-community-{NEO_VERSION}"
PG_PORT, NEO_PORT, HTTP_PORT = 55432, 17687, 17474


def _owned(path: Path) -> Path:
    path = path.resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError("Storage path must stay in the project workspace")
    return path


def _hidden() -> dict:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _run(command: list[str], *, env=None, input_text=None, label="Database command") -> str:
    STATE.mkdir(parents=True, exist_ok=True)
    # Windows database daemons can inherit pipes from pg_ctl. Regular files
    # avoid waiting for EOF from a server intended to outlive this command.
    with tempfile.TemporaryFile(dir=STATE) as output, tempfile.TemporaryFile(dir=STATE) as errors:
        options = {"input": input_text} if input_text is not None else {"stdin": subprocess.DEVNULL}
        try:
            result = subprocess.run(command, text=True, encoding="utf-8", errors="replace",
                                    stdout=output, stderr=errors, env=env, timeout=60,
                                    **options, **_hidden())
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"{label} timed out; inspect the private database logs") from None
        if result.returncode:
            # Commands can contain passwords: never include argv or raw stderr.
            raise RuntimeError(f"{label} failed (exit {result.returncode}); inspect the private database logs")
        output.seek(0)
        return output.read().decode("utf-8", errors="replace")


def _listening(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=.5):
            return True
    except OSError:
        return False


def create_settings() -> Settings:
    path = ROOT / ".env.storage"
    if path.exists():
        settings = Settings.from_env()
        settings.require_database(admin=True, vault=True)
        return settings
    from cryptography.fernet import Fernet
    passwords = {role: secrets.token_urlsafe(30) for role in ("datn_admin", "mach_audit", "mach_vault")}
    settings = Settings(
        backend="files", neo4j_password=secrets.token_urlsafe(30),
        postgres_admin_dsn=f"postgresql://datn_admin:{passwords['datn_admin']}@127.0.0.1:{PG_PORT}/datn_demo",
        postgres_audit_dsn=f"postgresql://mach_audit:{passwords['mach_audit']}@127.0.0.1:{PG_PORT}/datn_demo",
        postgres_vault_dsn=f"postgresql://mach_vault:{passwords['mach_vault']}@127.0.0.1:{PG_PORT}/datn_demo",
        vault_encryption_key=Fernet.generate_key().decode(),
    )
    values = {
        "AUDIT_STORAGE_BACKEND": settings.backend, "NEO4J_URI": settings.neo4j_uri,
        "NEO4J_USER": settings.neo4j_user, "NEO4J_PASSWORD": settings.neo4j_password,
        "NEO4J_DATABASE": settings.neo4j_database,
        "POSTGRES_ADMIN_DSN": settings.postgres_admin_dsn,
        "POSTGRES_AUDIT_DSN": settings.postgres_audit_dsn,
        "POSTGRES_VAULT_DSN": settings.postgres_vault_dsn,
        "VAULT_ENCRYPTION_KEY": settings.vault_encryption_key,
    }
    with path.open("x", encoding="utf-8") as stream:
        stream.write("# Local database credentials. Keep this file private and back up the vault key.\n")
        stream.writelines(f"{key}={value}\n" for key, value in values.items())
    return settings


def enable_database() -> None:
    from dotenv import set_key
    set_key(str(ROOT / ".env.storage"), "AUDIT_STORAGE_BACKEND", "database", quote_mode="never")


def download_neo4j() -> Path:
    if (NEO_HOME / "lib").is_dir():
        return NEO_HOME
    RUNTIME.mkdir(parents=True, exist_ok=True)
    filename = f"neo4j-community-{NEO_VERSION}-windows.zip"
    base = f"https://dist.neo4j.org/{filename}"
    checksum_text = urlopen(base + ".sha256", timeout=45).read().decode().strip()
    expected = checksum_text.split()[0].lower()
    if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        raise ValueError("Invalid official Neo4j checksum")
    archive = RUNTIME / filename
    if not archive.exists():
        print(f"Downloading Neo4j Community {NEO_VERSION} from the official archive…", flush=True)
        pending = archive.with_suffix(".partial")
        with urlopen(base, timeout=90) as response, pending.open("wb") as output:
            while block := response.read(1024 * 1024):
                output.write(block)
        pending.replace(archive)
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual != expected:
        raise ValueError("Neo4j archive checksum mismatch")
    with ZipFile(archive) as zipped:
        for item in zipped.infolist():
            target = _owned(RUNTIME / item.filename)
            if not target.is_relative_to(RUNTIME.resolve()):
                raise ValueError("Neo4j archive path escapes the runtime directory")
        zipped.extractall(RUNTIME)
    (RUNTIME / "download_manifest.json").write_text(json.dumps({
        "neo4j_version": NEO_VERSION, "url": base, "sha256": expected,
    }, indent=2) + "\n", encoding="utf-8")
    return NEO_HOME


def _neo_environment() -> dict:
    environment = dict(os.environ)
    environment["NEO4J_HOME"] = str(NEO_HOME)
    environment["NEO4J_CONF"] = str(STATE / "neo4j/conf")
    environment["JAVA_HOME"] = str(JAVA.parent.parent)
    return environment


def _neo_command(admin=False) -> list[str]:
    launcher = "org.neo4j.server.startup.Neo4jAdminBoot" if admin else "org.neo4j.server.startup.Neo4jBoot"
    return [str(JAVA), "-cp", str(NEO_HOME / "lib/*"), f"-Dbasedir={NEO_HOME}", launcher]


def _owns_neo4j_command(command: str) -> bool:
    """Match both exact project directories, never merely a Java process name."""
    normalized = command.replace("\\", "/").casefold()
    if not normalized.startswith("org.neo4j.server.communityentrypoint "):
        return False
    for name, path in (("--home-dir", NEO_HOME), ("--config-dir", STATE / "neo4j/conf")):
        expected = re.escape(_owned(path).as_posix().casefold())
        if not re.search(r"(?:^|\s)" + re.escape(name) + r'=(?:"' + expected + r'"|' + expected
                         + r")(?=\s--|$)", normalized):
            return False
    return True


def _neo4j_processes() -> list[int]:
    """Inspect JVM display names through the installed, same-user JDK tools."""
    command = JAVA.parent / "jcmd.exe"
    if not command.is_file():
        raise RuntimeError("The project Neo4j lifecycle needs the installed JDK jcmd tool")
    output = _run([str(command), "-l"], label="Neo4j process ownership inspection")
    result = []
    for line in output.splitlines():
        match = re.match(r"^(\d+)\s+(.+)$", line.strip())
        if match and _owns_neo4j_command(match.group(2)):
            result.append(int(match.group(1)))
    return result


def _shutdown_agent() -> Path:
    """Compile the small owned-process shutdown helper inside the workspace."""
    source = ROOT / "audit_storage/java"
    build = _owned(RUNTIME / "lifecycle")
    build.mkdir(parents=True, exist_ok=True)
    sources = [source / "MachNeo4jStop.java", source / "MachNeo4jShutdownAgent.java"]
    digest = hashlib.sha256(b"".join(path.read_bytes() for path in sources)).hexdigest()
    archive = build / "mach-neo4j-lifecycle.jar"
    marker = build / "source.sha256"
    if archive.is_file() and marker.is_file() and marker.read_text().strip() == digest:
        return archive
    classes = build / "classes"
    classes.mkdir(exist_ok=True)
    _run([str(JAVA.parent / "javac.exe"), "--add-modules", "jdk.attach", "-encoding", "UTF-8",
          "-d", str(classes), *[str(path) for path in sources]], label="Neo4j lifecycle helper compilation")
    manifest = build / "MANIFEST.MF"
    manifest.write_text("Manifest-Version: 1.0\nAgent-Class: mach.storage.MachNeo4jShutdownAgent\n"
                        "Can-Redefine-Classes: false\nCan-Retransform-Classes: false\n\n", encoding="utf-8")
    _run([str(JAVA.parent / "jar.exe"), "--create", "--file", str(archive), "--manifest", str(manifest),
          "-C", str(classes), "."], label="Neo4j lifecycle helper packaging")
    marker.write_text(digest + "\n", encoding="ascii")
    return archive


def stop_neo4j() -> dict:
    """Request normal shutdown of the exact project-owned Community JVM.

    Neo4j's Windows ``stop`` command controls an installed Windows service,
    whereas this demo deliberately uses a hidden console process. Attaching a
    tiny agent and calling System.exit executes its registered shutdown hooks.
    The agent rechecks ownership inside the target to protect against PID reuse.
    """
    if not (NEO_HOME / "lib").is_dir() or not (STATE / "neo4j/conf/neo4j.conf").is_file():
        return {"status": "not_running"}
    processes = _neo4j_processes()
    if not processes:
        if _listening(NEO_PORT) or _listening(HTTP_PORT):
            raise RuntimeError("Neo4j ports are in use but their owner is not this project; refusing to stop another process")
        return {"status": "not_running"}
    if len(processes) != 1:
        raise RuntimeError("More than one JVM uses this project's Neo4j directories; inspect the private launcher state")
    if os.name != "nt":
        raise RuntimeError("The local hidden-process Neo4j lifecycle is implemented for Windows")
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel.GetExitCodeProcess.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    pid = processes[0]
    handle = kernel.OpenProcess(0x00100000 | 0x1000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
    if not handle:
        raise RuntimeError("Cannot monitor the project-owned Neo4j process for a graceful exit")
    try:
        agent = _shutdown_agent()
        token = ".".join(base64.urlsafe_b64encode(str(_owned(path)).encode("utf-8")).decode("ascii")
                         for path in (NEO_HOME, STATE / "neo4j/conf"))
        _run([str(JAVA), "--add-modules", "jdk.attach", "-cp", str(agent),
              "mach.storage.MachNeo4jStop", str(pid), str(agent), token],
             label="Project-owned Neo4j graceful shutdown")
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            if kernel.WaitForSingleObject(handle, 0) == 0:
                exit_code = wintypes.DWORD()
                if not kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code)) or exit_code.value != 0:
                    raise RuntimeError("Neo4j did not exit normally; inspect the private database logs")
                if _listening(NEO_PORT) or _listening(HTTP_PORT):
                    raise RuntimeError("Neo4j exited but its ports are still in use; no other process was stopped")
                return {"status": "stopped", "process_id": pid, "exit_code": 0, "mode": "graceful_jvm_shutdown"}
            time.sleep(.25)
        raise RuntimeError("Neo4j has not finished its graceful shutdown; it was not force-killed")
    finally:
        kernel.CloseHandle(handle)


def start_postgres(settings: Settings) -> None:
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    data = _owned(STATE / "postgres")
    STATE.mkdir(parents=True, exist_ok=True)
    if not (PG_BIN / "initdb.exe").is_file():
        raise RuntimeError("PostgreSQL 17 binaries are not available at the configured path")
    admin = conninfo_to_dict(settings.postgres_admin_dsn)
    if not (data / "PG_VERSION").is_file():
        if data.exists() and any(data.iterdir()):
            raise ValueError("Storage directory has unexpected files; it will not be replaced")
        password_file = _owned(STATE / "postgres-bootstrap.pw")
        password_file.write_text(admin["password"], encoding="utf-8")
        try:
            _run([str(PG_BIN / "initdb.exe"), "-D", str(data), "-U", admin["user"],
                  "--pwfile", str(password_file), "--auth=scram-sha-256", "--encoding=UTF8", "--locale=C"],
                 label="PostgreSQL initialization")
        finally:
            password_file.unlink(missing_ok=True)
    if not _listening(PG_PORT):
        _run([str(PG_BIN / "pg_ctl.exe"), "start", "-D", str(data), "-l", str(STATE / "postgres.log"),
              "-o", f"-p {PG_PORT} -h 127.0.0.1", "-w", "-t", "40"], label="PostgreSQL startup")
    bootstrap = make_conninfo(**{**admin, "dbname": "postgres"})
    with psycopg.connect(bootstrap, autocommit=True, connect_timeout=5) as connection:
        if not connection.execute("SELECT 1 FROM pg_database WHERE datname=%s", (admin["dbname"],)).fetchone():
            connection.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8'").format(
                sql.Identifier(admin["dbname"]), sql.Identifier(admin["user"])))
        connection.execute(sql.SQL("ALTER DATABASE {} SET log_parameter_max_length_on_error = 0").format(
            sql.Identifier(admin["dbname"])))
        for dsn in (settings.postgres_audit_dsn, settings.postgres_vault_dsn):
            role = conninfo_to_dict(dsn)
            if not connection.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role["user"],)).fetchone():
                connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT").format(
                    sql.Identifier(role["user"]), sql.Literal(role["password"])))


def start_neo4j(settings: Settings) -> None:
    from neo4j import GraphDatabase
    if not JAVA.is_file():
        raise RuntimeError("A compatible Java 17 runtime is not available at the configured path")
    if not all((JAVA.parent / name).is_file() for name in ("jcmd.exe", "javac.exe", "jar.exe")):
        raise RuntimeError("Local Neo4j start/stop requires a full Java 17 JDK with jcmd, javac and jar")
    # Check the shutdown path before creating a background server, so a
    # missing compiler/helper cannot leave a newly started JVM unmanaged.
    _shutdown_agent()
    download_neo4j()
    neo = _owned(STATE / "neo4j")
    for name in ("conf", "data", "logs", "run", "import", "plugins"):
        (neo / name).mkdir(parents=True, exist_ok=True)
    config = {
        "server.default_listen_address": "127.0.0.1",
        "server.bolt.listen_address": f"127.0.0.1:{NEO_PORT}",
        "server.bolt.advertised_address": f"localhost:{NEO_PORT}",
        "server.http.listen_address": f"127.0.0.1:{HTTP_PORT}",
        "server.http.advertised_address": f"localhost:{HTTP_PORT}",
        "server.bolt.enabled": "true", "server.http.enabled": "true", "server.https.enabled": "false",
        "dbms.security.auth_enabled": "true", "dbms.usage_report.enabled": "false",
        "server.memory.heap.initial_size": "256m", "server.memory.heap.max_size": "768m",
        "server.memory.pagecache.size": "256m",
    }
    config.update({f"server.directories.{name}": (neo / name).as_posix()
                   for name in ("data", "logs", "run", "import", "plugins")})
    (neo / "conf/neo4j.conf").write_text("\n".join(f"{key}={value}" for key, value in config.items()) + "\n", encoding="utf-8")
    environment = _neo_environment()
    if not (neo / "data/dbms/auth.ini").exists() and not (neo / "data/databases/system").exists():
        _run([*_neo_command(admin=True), "dbms", "set-initial-password", "--", settings.neo4j_password],
             env=environment, label="Neo4j initial authentication")
    if not _listening(NEO_PORT):
        with (neo / "logs/console.log").open("ab") as output:
            process = subprocess.Popen([*_neo_command(), "console"], env=environment,
                                       stdout=output, stderr=output, stdin=subprocess.DEVNULL, **_hidden())
        (neo / "launcher.json").write_text(json.dumps({"pid": process.pid}), encoding="utf-8")
    elif len(_neo4j_processes()) != 1:
        raise RuntimeError("Neo4j port is already used by a JVM outside this project's directories")
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        try:
            with GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password),
                                      connection_timeout=2) as driver:
                driver.verify_connectivity()
            servers = _neo4j_processes()
            if len(servers) != 1:
                raise RuntimeError("Cannot verify the project-owned Neo4j JVM after startup")
            launcher_path = neo / "launcher.json"
            launcher = json.loads(launcher_path.read_text(encoding="utf-8")) if launcher_path.is_file() else {}
            launcher.update({"server_pid": servers[0], "mode": "hidden_console",
                             "home": str(NEO_HOME), "config": str(neo / "conf")})
            launcher_path.write_text(json.dumps(launcher), encoding="utf-8")
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError("Neo4j did not become ready; inspect data/private/storage/neo4j/logs/console.log")


def setup_local() -> Settings:
    if os.name != "nt":
        raise RuntimeError("This local bootstrap targets Windows; configure existing database services elsewhere")
    settings = create_settings()
    start_postgres(settings)
    start_neo4j(settings)
    print("Project-local PostgreSQL and Neo4j are ready (loopback interfaces only).", flush=True)
    return settings


def stop_local() -> dict:
    # Stop Neo4j first. If ownership cannot be verified, PostgreSQL remains
    # available instead of leaving the stack half-stopped before reporting it.
    result = {"neo4j": stop_neo4j(), "postgresql": {"status": "not_running"}}
    if (STATE / "postgres/PG_VERSION").is_file():
        status = subprocess.run([str(PG_BIN / "pg_ctl.exe"), "status", "-D", str(_owned(STATE / "postgres"))],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=15, **_hidden())
        if status.returncode == 0:
            _run([str(PG_BIN / "pg_ctl.exe"), "stop", "-D", str(_owned(STATE / "postgres")),
                  "-m", "fast", "-w", "-t", "30"], label="PostgreSQL shutdown")
            result["postgresql"] = {"status": "stopped"}
        elif status.returncode != 3:
            raise RuntimeError("Cannot determine the project-owned PostgreSQL cluster state")
    return result
