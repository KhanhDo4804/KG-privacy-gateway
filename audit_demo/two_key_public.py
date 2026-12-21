"""Read a JSON artifact under a fixed root, checked against its SHA-256."""
from hashlib import sha256
import json

from .service import DataError


def read_checked(root, relative, digest=None):
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()):
        raise DataError("Đường dẫn bản chiếu không hợp lệ.", 404)
    try:
        raw = path.read_bytes()
        if digest is not None and sha256(raw).hexdigest() != digest:
            raise ValueError("hash")
        return json.loads(raw)
    except (OSError, ValueError):
        raise DataError("Bản chiếu hai khóa chưa sẵn sàng. Hãy chuẩn bị dữ liệu offline.", 503) from None
