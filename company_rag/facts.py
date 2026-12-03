"""Identifiers for ordinary directory attributes; no HR or evaluation input."""
import hashlib
import unicodedata


def job_anchor(title: str) -> str:
    normalized = unicodedata.normalize('NFC', title.strip()).casefold()
    return 'JOB:' + hashlib.sha256(normalized.encode('utf-8')).hexdigest()[:12]


def date_anchor(value: str) -> str:
    return 'DATE:' + str(value)


def slot_anchor(value: str) -> str:
    return {'sáng': 'SLOT:morning', 'chiều': 'SLOT:afternoon', 'tối': 'SLOT:evening'}[value]
