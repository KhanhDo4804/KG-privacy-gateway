"""Launch the local Audit/Explorer UI, with file or configured database storage."""
from __future__ import annotations

import argparse


def main():
    parser = argparse.ArgumentParser(description="Serve local Audit & Explorer from public graph snapshots")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    import uvicorn
    uvicorn.run("audit_demo.app:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
