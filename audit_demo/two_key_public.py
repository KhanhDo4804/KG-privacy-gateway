"""Public paths and labels for the two-key demo, with no dependency on the vault."""
from hashlib import sha256
import json
from pathlib import Path
import re

from .service import DataError
from .v3_state import project_namespace


PUBLIC_RELATIVE = Path("data/public/company_v3_2")
CORPORA = ("00", "05", "10", "15", "15_nested", "fix1", "fix2", "fix3")
EXPOSURES = ("none", "low", "mid", "high")
UPPER_LABEL = "Cận trên — giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người"
DEFAULT_PROJECT = "minh_hoa_v32"


def project_id():
    return project_namespace("MACH_TWO_KEY_PROJECT", DEFAULT_PROJECT)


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


def version_folder(root, project, version):
    if not re.fullmatch(r"[0-9a-f]{64}", version):
        raise DataError("Mã phiên bản không hợp lệ.", 404)
    path = root / "versions" / project / version
    if not path.resolve().is_relative_to(root.resolve()):
        raise DataError("Đường dẫn phiên bản không hợp lệ.", 404)
    return path
