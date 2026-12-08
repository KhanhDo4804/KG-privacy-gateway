"""Deterministic, aggregate-only knowledge compiled from Minh Hòa v3."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import re
import unicodedata

from llm_client import guard_prompt

from .v3_dataset import DATASET, DEFAULT_OUTPUT, VERSION, fingerprint, json_bytes


CHAT_DATASET = "company_minh_hoa_chat"
FORMAT = 1
MIN_GROUP = 10
TOPICS = {
    "organization": ("nhân sự", "nhân viên", "quy mô", "bao nhiêu người", "tổng số"),
    "branches": ("chi nhánh",),
    "departments": ("phòng ban", "bộ phận", "nhân sự phòng"),
    "projects": ("dự án", "đang hoạt động", "hoàn thành"),
    "skills": ("kỹ năng", "chuyên môn"),
    "sharing": ("chia sẻ", "phát hành", "quy trình", "kiểm toán", "phê duyệt"),
}


def normalized(text: str) -> str:
    folded = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join(re.findall("[a-z0-9]+", "".join(char for char in folded if not unicodedata.combining(char))))


def _count_rows(entities: list[dict], kind: str, counts: Counter) -> str:
    return "; ".join(f"{row['label']} ({counts[row['id']]} người)" for row in
                     sorted(entities, key=lambda row: row["id"])
                     if row["type"] == kind and counts[row["id"]] >= MIN_GROUP)


def read_source(seed: int) -> tuple[bytes, dict]:
    directory = (DEFAULT_OUTPUT / str(seed)).resolve()
    manifest_path, source_path = (directory / name for name in ("manifest.json", "source.json"))
    if any(not path.resolve().is_relative_to(directory) for path in (manifest_path, source_path)):
        raise ValueError("Tệp nằm ngoài thư mục nguồn Minh Hòa v3.")
    manifest_raw, source_raw = manifest_path.read_bytes(), source_path.read_bytes()
    manifest = json.loads(manifest_raw)
    if ((manifest["dataset"], manifest["profile"], manifest["version"], manifest["seed"])
            != (DATASET, "v3", VERSION, seed) or manifest["files"]["source.json"] != fingerprint(source_raw)):
        raise ValueError("Nguồn Minh Hòa v3 không khớp manifest hoặc seed.")
    return manifest_raw, json.loads(source_raw)


def build_knowledge(seed: int, manifest_raw: bytes, source: dict) -> dict:
    employees = source["employees"]
    entities = source["entities"]
    branches = _count_rows(entities, "branch", Counter(row["branch"] for row in employees))
    departments = _count_rows(entities, "department", Counter(row["department"] for row in employees))
    skills = _count_rows(entities, "skill", Counter(skill for row in employees for skill in set(row["skills"])))
    projects = Counter(row["status"] for row in source["projects"])
    rows = [
        ("organization", "Quy mô Minh Hòa", f"Công ty Minh Hòa có {len(employees)} nhân viên trong bộ dữ liệu mô phỏng."),
        ("branches", "Chi nhánh Minh Hòa", f"Nhân sự theo chi nhánh có ít nhất {MIN_GROUP} người: {branches}."),
        ("departments", "Phòng ban Minh Hòa", f"Nhân sự theo phòng ban có ít nhất {MIN_GROUP} người: {departments}."),
        ("projects", "Tình trạng dự án", f"Minh Hòa có {sum(projects.values())} dự án, gồm {projects['active']} "
         f"dự án đang hoạt động và {projects['completed']} dự án đã hoàn thành."),
        ("skills", "Kỹ năng tại Minh Hòa", f"Kỹ năng có ít nhất {MIN_GROUP} nhân viên: {skills}."),
        ("sharing", "Quy trình chia sẻ dữ liệu", "Cấu hình mục đích chia sẻ, duyệt phân loại quan hệ, dựng đồ thị, "
         "đánh giá rủi ro, điều tra bằng chứng và duyệt giảm thiểu. Kiểm toán lại trước khi qua cổng phát hành."),
    ]
    chunks = [{"id": f"MH-{index:02}", "topic": topic, "title": title, "text": content}
              for index, (topic, title, content) in enumerate(rows, 1)]
    guard_prompt([{"role": "user", "content": json_bytes(chunks).decode()}], "company_rag")
    return {"format": FORMAT, "seed": seed, "source_manifest_sha256": sha256(manifest_raw).hexdigest(),
            "chunks": chunks}


def digest(document: dict) -> str:
    return sha256(json_bytes(document)).hexdigest()


def retrieve(document: dict, question: str, limit: int = 3) -> list[dict]:
    query = f" {normalized(question)} "
    ranked = []
    for chunk in document["chunks"]:
        terms = [normalized(term) for term in TOPICS[chunk["topic"]]]
        score = sum(len(term.split()) for term in terms if f" {term} " in query)
        if score:
            if chunk["topic"] != "organization":
                score += 5
            ranked.append((score, chunk["id"], chunk))
    return [chunk for _, _, chunk in sorted(ranked, key=lambda item: (-item[0], item[1]))[:limit]]
