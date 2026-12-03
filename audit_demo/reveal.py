"""Opt-in presentation of identities, separate from graph/ranking inputs.

Prepare a private, snapshot-bound name/answer package offline with:
    python -m audit_demo.reveal
Only the explicit reveal endpoint reads this package. It is never served as a
static file, imported into the public database, or passed to an attack.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .service import DATASET_SPECS, ROOT, DataError


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def require(condition, message="Mapping không khớp bản dữ liệu đang dùng."):
    if not condition:
        raise ValueError(message)


def fb_mapping(root: Path, public: Path) -> tuple[dict, dict]:
    from fb15k_demo.common import CORPORA

    private = root / "data/private"
    identity = read(private / "identity_map.json")
    aliases = identity["aliases"]
    source = private / "reproduction/data"
    base = source / CORPORA["00"] / "train.txt"
    require(sha(base.read_bytes()) == identity["source_graph_sha256"])
    names = {aliases[code]: name for code, name in read(source / "FB15k-237-id-base_KEY.json").items()}
    answers = {}
    # Check the actual renamed graph, not just matching subject counts.
    for corpus, folder in CORPORA.items():
        exported = public / "corpora" / corpus
        if not (exported / "triples.tsv").is_file():
            continue
        digest = hashlib.sha256()
        with (source / folder / "train.txt").open(encoding="utf-8") as stream:
            for line in stream:
                h, relation, t = line.rstrip("\n").split("\t")
                digest.update(f"{aliases.get(h, h)}\t{relation}\t{aliases.get(t, t)}\n".encode("utf-8"))
        require(digest.hexdigest() == sha((exported / "triples.tsv").read_bytes()))
        current = {aliases[masked]: aliases[identified]
                   for masked, identified in read(source / folder / "victims.json").items()}
        require(not answers or current == answers)
        answers = current
    return names, answers


def company_mapping(root: Path, dataset: str, public: Path) -> tuple[dict, dict]:
    from company_x.generator import verify_source

    source = root / "data/private" / dataset
    verify_source(source)
    manifest = read(source / "graph_manifest.json")
    require(manifest["demo_manifest_sha256"] == sha((public / "manifest.json").read_bytes()))
    require(manifest["source_manifest_sha256"] == sha((source / "manifest.json").read_bytes()))
    for name in ("evaluation/answer_keys.jsonl", "vault/release_aliases.jsonl"):
        require(manifest["private_files"][name]["sha256"] == sha((source / name).read_bytes()))
    source_names = {}
    for table, kind, key, field in (("employees", "employee", "employee_id", "full_name"),
                                   ("customer_contacts", "contact", "contact_id", "full_name"),
                                   ("customers", "customer", "customer_id", "organization_name")):
        for row in rows(source / f"source/{table}.jsonl"):
            source_names[kind, row[key]] = row[field]
    names = {row["identified_key"]: source_names[row["entity_type"], row["source_id"]]
             for row in rows(source / "vault/release_aliases.jsonl")
             if (row["entity_type"], row["source_id"]) in source_names}
    answers = {row["masked_key"]: row["identified_key"] for row in rows(source / "evaluation/answer_keys.jsonl")}
    return names, answers


def prepare(root: Path = ROOT) -> dict:
    datasets = {}
    counts = {}
    for dataset, spec in DATASET_SPECS.items():
        public = root / spec["relative"]
        if not (public / "manifest.json").is_file():
            continue
        names, answers = (fb_mapping(root, public) if dataset == "fb15k_237"
                          else company_mapping(root, dataset, public))
        snapshots = {}
        for corpus in spec["corpora"]:
            folder = public / "corpora" / corpus
            if not (folder / "attacks.jsonl").is_file():
                continue
            subjects = read(folder / "subjects.json")
            subjects = {item if isinstance(item, str) else item["masked_key"] for item in subjects}
            entities = {row["id"] for row in rows(folder / "entities.jsonl")}
            require(subjects == set(answers))
            require(set(answers.values()) <= entities)
            snapshots[corpus] = sha((folder / "triples.tsv").read_bytes())
        datasets[dataset] = {"names": names, "answers": answers, "snapshots": snapshots,
                             "manifest_sha256": sha((public / "manifest.json").read_bytes())}
        counts[dataset] = {"names": len(names), "subjects": len(answers), "corpora": len(snapshots)}
    require(bool(datasets), "Chưa có dữ liệu để chuẩn bị danh tính.")
    output = root / "data/private/presentation/identities.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps({"version": 1, "datasets": datasets}, ensure_ascii=False), encoding="utf-8")
    temporary.replace(output)
    return counts


class IdentityReveal:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root)

    def _entry(self, context: dict) -> dict:
        dataset, corpus = context["dataset"], context["corpus"]
        try:
            package = read(self.root / "data/private/presentation/identities.json")
        except (OSError, ValueError):
            raise DataError("Chưa có mapping trình diễn. Chạy python -m audit_demo.reveal rồi thử lại.", 409) from None
        try:
            require(package["version"] == 1)
            entry = package["datasets"][dataset]
            require(entry["snapshots"][corpus] == context["graph_hash"])
            manifest = self.root / DATASET_SPECS[dataset]["relative"] / "manifest.json"
            require(entry["manifest_sha256"] == sha(manifest.read_bytes()))
            return entry
        except (OSError, KeyError, ValueError, TypeError):
            raise DataError("Mapping danh tính không khớp phiên bản đồ thị. Chạy lại python -m audit_demo.reveal.", 409) from None

    def matching_targets(self, graph, method: str, correctness: str) -> frozenset[str]:
        entry = self._entry({"dataset": graph.dataset, "corpus": graph.corpus, "graph_hash": graph.graph_hash})
        try:
            answers = entry["answers"]
            require(set(graph.subjects) <= set(answers))
            return frozenset(target for target in graph.subjects
                if (prediction := graph.predictions.get(target, {}).get("methods", {}).get(method, {}).get("prediction")) is not None
                and (prediction == answers[target]) == (correctness == "correct"))
        except (KeyError, ValueError, TypeError):
            raise DataError("Mapping đáp án không đầy đủ cho corpus đang chọn.", 409) from None

    def reveal(self, explorer: dict) -> dict:
        context = explorer["context"]
        dataset = context["dataset"]
        entry = self._entry(context)
        try:
            target = explorer["subject"]["id"]
            identified = entry["answers"][target]
            names = entry["names"]
            method = next(item for item in explorer["methods"] if item["id"] == context["method"])
            prediction = method["prediction"]
            selected = explorer["selected_candidate"]
            # Return only names relevant to this view, not the entire answer key.
            visible = {node["id"] for node in explorer["graph"]["nodes"]}
            visible.update(item["candidate"] for item in method["ranking"])
            visible.update(item["prediction"] for item in explorer["methods"] if item["prediction"])
            labels = {key: names[key] for key in visible if key in names}
            if identified in names:
                labels[target] = names[identified]
            result = {"context": context, "target": target, "identified": identified,
                      "name": names.get(identified), "labels": labels,
                      "prediction": prediction,
                      "prediction_correct": prediction == identified if prediction else None,
                      "selected_candidate": selected,
                      "selected_correct": selected == identified if selected else None,
                      "synthetic": dataset != "fb15k_237"}
            return result
        except (OSError, KeyError, ValueError, TypeError, StopIteration):
            raise DataError("Mapping danh tính không khớp phiên bản đồ thị. Chạy lại python -m audit_demo.reveal.", 409) from None


if __name__ == "__main__":
    print(json.dumps(prepare(), ensure_ascii=False, indent=2))
