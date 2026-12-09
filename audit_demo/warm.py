"""Nạp sẵn các corpus của Luồng bài báo vào bộ nhớ máy chủ trước khi trình chiếu.

Lần đầu máy chủ đọc một corpus (từ Neo4j/PostgreSQL hoặc từ tệp) mất khoảng một phút.
Nếu không nạp sẵn, lần bấm "Hiện đáp án" đầu tiên ở bước 6 phải chờ chừng ấy thời gian.
Lệnh này chỉ gọi các endpoint công khai (/api/paper-flow/cases, /api/explorer) và bỏ
qua nội dung trả về. Chạy sau khi máy chủ đã bật:

    python -m audit_demo.warm [--base http://127.0.0.1:8080]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request


def get(url: str, timeout: float):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read())


def main(argv=None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Nạp sẵn corpus của Luồng bài báo trước khi trình chiếu")
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    parser.add_argument("--timeout", type=float, default=600, help="Số giây chờ tối đa cho mỗi corpus")
    args = parser.parse_args(argv)
    base = args.base.rstrip("/")
    first: dict[str, str] = {}
    for case in get(base + "/api/paper-flow/cases", 30)["cases"]:
        first.setdefault(case["corpus"], case["target"])
    for corpus, target in first.items():
        started = time.monotonic()
        query = urllib.parse.urlencode({"dataset": "fb15k_237", "corpus": corpus, "target": target,
                                        "method": "resource_allocation"})
        get(f"{base}/api/explorer?{query}", args.timeout)
        print(f"Đã nạp corpus {corpus} trong {time.monotonic() - started:.1f} giây.", flush=True)


if __name__ == "__main__":
    main()
