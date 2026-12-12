"""Audit the published two-key corpora without access to the answer key."""

from collections import Counter
import subprocess
import sys

from risk_engine.scoring import METHODS, build_structures, predict_subject

from .over_masking import CORPORA
from .service import DataError
from .two_key_public import read_checked


AUDIT_SEED = 4242


def run_auditoring_worker(project_root, operation, corpus=None):
    command = [sys.executable, "-m", "risk_engine", "twokey", operation, "--seed", str(AUDIT_SEED)]
    if corpus is not None:
        command.extend(("--corpus", corpus))
    try:
        subprocess.run(
            command, cwd=project_root, check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as error:
        message = {"audit-fix": "Không hoàn tất được Fix.",
                   "audit-over-masking": "Không tạo lại được kịch bản Over-masking."}.get(
                       operation, "Không kiểm toán được dữ liệu đang dùng.")
        raise DataError(message, 503) from error


def published_corpus(corpus, graph_sha256, cell):
    subjects = cell["subjects"]
    if type(subjects) is not int or subjects <= 0:
        raise ValueError("Invalid audited subject count")
    methods = {}
    for method in METHODS:
        hits = cell["methods"][method]["hits"]
        if type(hits) is not int or not 0 <= hits <= subjects:
            raise ValueError("Invalid audited method count")
        methods[method] = {"hits": hits, "rho": hits / subjects}
    return {"corpus": corpus, "graph_sha256": graph_sha256, "subjects": subjects, "methods": methods}


def audit_run(root, catalog):
    seed = AUDIT_SEED
    available = catalog["datasets"].get(str(seed), {}).get("corpora", {})
    if not set(CORPORA) <= available.keys():
        raise DataError("Chưa có đủ corpus cho bảng tổng hợp kiểm toán.", 503)

    summary = []
    for corpus in CORPORA:
        try:
            graph_sha256 = available[corpus]["sha256"]
            release = read_checked(root, f"{seed}/release/{corpus}.json", graph_sha256)
            cell = read_checked(root, f"{seed}/metrics/{corpus}.json")["cells"]["none"]
            result = published_corpus(corpus, graph_sha256, cell)
            employees = [node for node in release["nodes"] if node["type"] == "employee"]
            candidates = [node["id"] for node in employees if node["key_role"] == "identified"]
            targets = [node["id"] for node in employees if node["key_role"] == "masked"]
            if len(targets) != result["subjects"]:
                raise ValueError("Mismatched audited subject count")

            graph = build_structures({"entities": release["nodes"], "triples": release["triples"],
                                      "candidates": {"employee": candidates}})["employee"]
            answered = Counter()
            for target in targets:
                predictions, _ = predict_subject(graph, target, "employee", seed, corpus)
                answered.update(method for method, result in predictions.items() if result["prediction"] is not None)

            # Confirmed hits come from the published offline evaluation.
            for method in METHODS:
                published_answered = cell["methods"][method]["answered"]
                if (type(published_answered) is not int or published_answered != answered[method]
                        or result["methods"][method]["hits"] > published_answered):
                    raise ValueError("Mismatched audited method counts")
        except (KeyError, TypeError, ValueError) as error:
            raise DataError(f"Số liệu kiểm toán của corpus {corpus} chưa hợp lệ.", 503) from error
        summary.append(result)
    return {"seed": seed, "corpora": summary}
