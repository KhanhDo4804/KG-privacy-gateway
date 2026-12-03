"""Download pinned public Qwen weights and verified Windows llama.cpp binaries."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import time
import zipfile

import httpx

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "tmp/llama-runtime/qwen3"
MODEL_DIR = ROOT / "data/models/qwen3-8b"
MODEL_REPO = "Qwen/Qwen3-8B-GGUF"
REVISION = "7c41481f57cb95916b40956ab2f0b139b296d974"
MODEL_FILE = "Qwen3-8B-Q4_K_M.gguf"
MODEL_SIZE = 5_027_783_488
MODEL_SHA256 = "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785"
RELEASE = "b12210"
ARCHIVES = (f"llama-{RELEASE}-bin-win-vulkan-x64.zip",)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, destination: Path, expected_size: int, expected_sha256: str) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.stat().st_size == expected_size and sha256(destination) == expected_sha256:
            print(f"Verified existing {destination.name}", flush=True)
            return {"path": str(destination), "size": expected_size, "sha256": expected_sha256, "url": url}
        raise ValueError(f"Existing file failed verification: {destination.name}")
    partial = destination.with_suffix(destination.suffix + ".part")
    for attempt in range(4):
        offset = partial.stat().st_size if partial.exists() else 0
        if offset == expected_size:
            break
        if offset > expected_size:
            raise ValueError(f"Partial file is larger than expected: {destination.name}")
        try:
            headers = {"Range": f"bytes={offset}-"} if offset else {}
            with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(90, connect=30)) as client:
                with client.stream("GET", url, headers=headers) as response:
                    response.raise_for_status()
                    append = offset > 0 and response.status_code == 206
                    if append and not response.headers.get("content-range", "").startswith(f"bytes {offset}-"):
                        raise ValueError("Download resume returned an unexpected range")
                    count = offset if append else 0
                    last_notice = count
                    print(f"Downloading {destination.name} ({count / 1048576:.0f}/{expected_size / 1048576:.0f} MiB)", flush=True)
                    with partial.open("ab" if append else "wb") as stream:
                        for chunk in response.iter_bytes(4 * 1024 * 1024):
                            stream.write(chunk)
                            count += len(chunk)
                            if count > expected_size:
                                raise ValueError("Download exceeds the expected file size")
                            if count - last_notice >= 128 * 1024 * 1024:
                                print(f"{destination.name}: {100 * count / expected_size:.1f}% ({count / 1048576:.0f} MiB)", flush=True)
                                last_notice = count
            if partial.stat().st_size != expected_size:
                raise OSError("Incomplete download")
            break
        except (httpx.HTTPError, OSError) as error:
            print(f"Retry {attempt + 1}/4 for {destination.name}: {type(error).__name__}", flush=True)
            if attempt == 3:
                raise RuntimeError(f"Download failed: {destination.name}") from None
            time.sleep(min(2 ** attempt, 8))
    print(f"Checking SHA-256: {destination.name}", flush=True)
    if partial.stat().st_size != expected_size or sha256(partial) != expected_sha256:
        raise ValueError(f"Downloaded file failed SHA-256 verification: {destination.name}")
    partial.replace(destination)
    print(f"Ready: {destination.name}", flush=True)
    return {"path": str(destination), "size": expected_size, "sha256": expected_sha256, "url": url}


def unpack(archive: Path, target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            resolved = (root / info.filename).resolve()
            if not resolved.is_relative_to(root):
                raise ValueError("Archive contains a path outside its runtime directory")
        bundle.extractall(root)


def download_archive(url: str, destination: Path, expected_size: int, expected_sha256: str) -> dict:
    """Use bounded HTTP byte ranges for the small runtime archive when supported."""
    if destination.exists():
        return download(url, destination, expected_size, expected_sha256)
    with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(90, connect=30)) as client:
        with client.stream("GET", url, headers={"Range": "bytes=0-0"}) as probe:
            supported = probe.status_code == 206 and probe.headers.get("content-range", "").startswith("bytes 0-0/")
    if not supported:
        return download(url, destination, expected_size, expected_sha256)
    destination.parent.mkdir(parents=True, exist_ok=True)
    segment_dir = destination.parent / (destination.name + ".segments")
    segment_dir.mkdir(exist_ok=True)
    block = 4 * 1024 * 1024
    ranges = [(start, min(expected_size - 1, start + block - 1)) for start in range(0, expected_size, block)]

    def fetch(pair: tuple[int, int]) -> Path:
        start, end = pair
        path = segment_dir / f"{start:012d}.part"
        for attempt in range(4):
            try:
                with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(90, connect=30)) as client:
                    response = client.get(url, headers={"Range": f"bytes={start}-{end}"})
                    response.raise_for_status()
                    if (response.status_code != 206
                            or response.headers.get("content-range") != f"bytes {start}-{end}/{expected_size}"
                            or len(response.content) != end - start + 1):
                        raise ValueError("Runtime archive range did not match the requested bytes")
                    path.write_bytes(response.content)
                    return path
            except httpx.HTTPError:
                if attempt == 3:
                    raise RuntimeError("A runtime archive segment could not be downloaded") from None
                time.sleep(min(2 ** attempt, 8))
        raise RuntimeError("Runtime archive segment was not created")

    print(f"Downloading runtime in 8 parallel ranges: {destination.name}", flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fetch, pair) for pair in ranges]
        done = 0
        for future in as_completed(futures):
            done += future.result().stat().st_size
            print(f"Runtime archive: {done / 1048576:.1f}/{expected_size / 1048576:.1f} MiB", flush=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    with partial.open("wb") as stream:
        for start, _ in ranges:
            with (segment_dir / f"{start:012d}.part").open("rb") as segment:
                shutil.copyfileobj(segment, stream)
    return download(url, destination, expected_size, expected_sha256)


def setup_model() -> dict:
    RUNTIME.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=30) as client:
        response = client.get(f"https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{RELEASE}")
        response.raise_for_status()
        assets = {asset["name"]: asset for asset in response.json()["assets"]}
    jobs = [(f"https://huggingface.co/{MODEL_REPO}/resolve/{REVISION}/{MODEL_FILE}?download=true",
             MODEL_DIR / MODEL_FILE, MODEL_SIZE, MODEL_SHA256)]
    for name in ARCHIVES:
        asset = assets[name]
        digest = asset.get("digest", "")
        if not digest.startswith("sha256:") or len(digest) != 71:
            raise ValueError(f"Official archive is missing a SHA-256 digest: {name}")
        jobs.append((asset["browser_download_url"], RUNTIME / "downloads" / name, asset["size"], digest[7:]))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(download, *jobs[0])]
        futures.extend(pool.submit(download_archive, *job) for job in jobs[1:])
        records = [future.result() for future in futures]
    binary_root = RUNTIME / "bin"
    for name in ARCHIVES:
        unpack(RUNTIME / "downloads" / name, binary_root)
    servers = list(binary_root.rglob("llama-server.exe"))
    if len(servers) != 1:
        raise ValueError("Expected exactly one llama-server.exe in the verified runtime")
    server = servers[0]
    for library in binary_root.rglob("*.dll"):
        destination = server.parent / library.name
        if library.resolve() != destination.resolve():
            if destination.exists() and sha256(destination) != sha256(library):
                raise ValueError("Runtime contains conflicting DLLs")
            if not destination.exists():
                shutil.copy2(library, destination)
    manifest = {"model_name": "qwen3-8b-q4_k_m", "model_path": str(MODEL_DIR / MODEL_FILE),
                "model_repo": MODEL_REPO, "model_revision": REVISION, "model_sha256": MODEL_SHA256,
                "server_path": str(server), "release": RELEASE, "backend": "Vulkan",
                "created_at": datetime.now(timezone.utc).isoformat(), "downloads": records}
    (RUNTIME / "runtime.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Local Qwen runtime and model are ready.", flush=True)
    return manifest


if __name__ == "__main__":
    setup_model()
