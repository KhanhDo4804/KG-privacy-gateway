"""Build and open deterministic, manifest-bound simulated-company v3 datasets."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


def legacy_data_path(root: Path, visibility: str, name: str) -> Path:
    archive = root / "data/superseded_full_mask" / visibility / name
    return archive if archive.is_dir() else root / "data" / visibility / name


def legacy_report_path(root: Path) -> Path:
    reports = root / "reports/v3"
    archive = reports / "superseded_full_mask"
    return archive if archive.is_dir() else reports


DEFAULT_OUTPUT = legacy_data_path(ROOT, "private", "company_v3_1")
PLAN = Path(__file__).with_name("plan_v3_1.json")
GEOGRAPHY = Path(__file__).with_name("geo_vn_v3.json")
DATASET = "company_minh_hoa"
VERSION = "3.1.0"
RELEASE_LEVELS = ("L0", "L1", "L2", "L3", "L2_plus_hometown", "L2_plus_born_in")
EXPOSURE_LEVELS = ("none", "low", "mid", "high")
SENSITIVE_RELATIONS = frozenset({
    "has_medical_condition", "receives_treatment", "has_disability_status", "salary_band",
})
REGULAR_RELATIONS = frozenset({
    "belongs_to_department", "member_of_team", "works_at_branch", "has_job_title", "has_level",
    "joined_year", "age_band", "works_on_project", "has_skill", "reports_to", "hometown", "born_in",
    "graduated_from",
})
ARTIFACT_NAMES = frozenset({
    "plan.json", "geography.json", "source.json", "evaluation/label_errors.json", "evaluation/public_identity.json",
    "public_web/entity_aliases.json", "policy/policy.json",
    *(f"release/{level}.json" for level in RELEASE_LEVELS),
    *(f"public_web/{level}.json" for level in EXPOSURE_LEVELS),
})


def json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode("utf-8")


def graph_key(seed: int, version: str, schema: str, variant: str) -> str:
    return f"{DATASET}:v3.1:{seed}:{version}:{schema}:{variant}"


def fingerprint(content: bytes) -> dict:
    return {"sha256": sha256(content).hexdigest(), "bytes": len(content)}


def build_artifacts(seed: int, plan_raw: bytes, geography_raw: bytes) -> tuple[dict, dict[str, bytes]]:
    from .v3_graphs import build_public_web, build_releases
    from .v3_source import build_source

    plan, geography = json.loads(plan_raw), json.loads(geography_raw)
    source = build_source(plan, geography, seed)
    releases, label_errors = build_releases(source, plan, seed)
    public_web, public_identity, aliases = build_public_web(source, plan, geography, seed)
    policy = {
        **plan["policy"],
        "status": "simulation",
        "approvals": [],
        "relation_labels": {**dict.fromkeys(REGULAR_RELATIONS, "regular"),
                            **dict.fromkeys(SENSITIVE_RELATIONS, "sensitive")},
    }
    objects = {
        "source.json": source,
        "evaluation/label_errors.json": label_errors,
        "evaluation/public_identity.json": public_identity,
        "public_web/entity_aliases.json": aliases,
        "policy/policy.json": policy,
        **{f"release/{level}.json": graph for level, graph in releases.items()},
        **{f"public_web/{level}.json": graph for level, graph in public_web.items()},
    }
    files = {"plan.json": plan_raw, "geography.json": geography_raw,
             **{name: json_bytes(value) for name, value in objects.items()}}
    if files.keys() != ARTIFACT_NAMES:
        raise ValueError("Các tệp dữ liệu không khớp danh mục của profile v3.")
    manifest = {"dataset": DATASET, "profile": "v3", "version": VERSION, "seed": seed,
                "requirement_change": plan["requirement_change"],
                "plan_sha256": sha256(plan_raw).hexdigest(),
                "geography_sha256": sha256(geography_raw).hexdigest(),
                "files": {name: fingerprint(files[name]) for name in sorted(files)}}
    return manifest, files


def read_dataset(data_dir: Path | str) -> tuple[dict, dict[str, bytes]]:
    root = Path(data_dir).resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.resolve().is_relative_to(root):
        raise ValueError("Manifest nằm ngoài thư mục dữ liệu v3.")
    manifest = json.loads(manifest_path.read_bytes())
    if (manifest.get("profile"), manifest.get("dataset"), manifest.get("version")) != ("v3", DATASET, VERSION):
        raise ValueError("Manifest không thuộc dữ liệu công ty giả lập v3.")
    if type(manifest.get("seed")) is not int or manifest["files"].keys() != ARTIFACT_NAMES:
        raise ValueError("Manifest thiếu seed hoặc danh mục tệp v3.")
    discovered = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    if discovered != ARTIFACT_NAMES | {"manifest.json"}:
        raise ValueError("Thư mục chứa tệp ngoài manifest hoặc thiếu tệp dữ liệu v3.")
    files = {}
    for name in sorted(ARTIFACT_NAMES):
        path = root / name
        if not path.resolve().is_relative_to(root):
            raise ValueError(f"Tệp nằm ngoài thư mục dữ liệu v3 ({name}).")
        content = path.read_bytes()
        if fingerprint(content) != manifest["files"][name]:
            raise ValueError(f"SHA-256 hoặc kích thước tệp sai ({name}).")
        files[name] = content
    if (manifest["plan_sha256"] != sha256(files["plan.json"]).hexdigest()
            or manifest["geography_sha256"] != sha256(files["geography.json"]).hexdigest()):
        raise ValueError("SHA-256 của kế hoạch hoặc địa danh sai.")
    return manifest, files


def load_dataset(data_dir: Path | str) -> tuple[dict, dict]:
    manifest, files = read_dataset(data_dir)
    return manifest, {name: json.loads(content) for name, content in files.items()}


def generate(seed: int | None = None, out: Path | str | None = None) -> dict:
    plan_raw, geography_raw = PLAN.read_bytes(), GEOGRAPHY.read_bytes()
    if seed is None:
        seed = json.loads(plan_raw)["default_seed"]
    if type(seed) is not int:
        raise ValueError("Seed phải là một số nguyên.")
    destination = Path(out) if out is not None else DEFAULT_OUTPUT / str(seed)
    manifest, files = build_artifacts(seed, plan_raw, geography_raw)
    return store_artifacts(destination, manifest, files, read_dataset)


def store_artifacts(destination, manifest, files, read_existing):
    """Publish one complete manifest-bound directory, or reuse matching data."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.is_dir() and not any(destination.iterdir()):
            destination.rmdir()
        else:
            existing_manifest, existing_files = read_existing(destination)
            if existing_manifest != manifest or existing_files != files:
                raise ValueError("Đầu ra đã có một bộ dữ liệu khác. Hãy chọn thư mục đầu ra mới.")
            return manifest
    with TemporaryDirectory(prefix=".company-v3-", dir=destination.parent) as scratch:
        stage = Path(scratch) / "dataset"
        stage.mkdir()
        for name, content in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (stage / "manifest.json").write_bytes(json_bytes(manifest))
        stage.rename(destination)
    return manifest
