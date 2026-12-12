"""Launch the local Audit/Explorer UI, with file or configured database storage."""
from __future__ import annotations

import argparse


def main():
    parser = argparse.ArgumentParser(description="Serve local Audit & Explorer from public graph snapshots")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    import uvicorn
    from .app import app

    app.state.offline_auditoring = args.host in {"127.0.0.1", "localhost", "::1"}
    uvicorn.run(app, host=args.host, port=args.port, proxy_headers=not app.state.offline_auditoring)


if __name__ == "__main__":
    main()
