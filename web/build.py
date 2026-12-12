"""Build the local frontend with installed Node or the prepared demo runtime.

Run from the repository root: .venv/Scripts/python.exe web/build.py --install
No machine-wide settings or PowerShell execution policy changes are required.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Audit and Explorer")
    parser.add_argument("--install", action="store_true", help="Install exactly the npm lockfile first")
    parser.add_argument("--sync", action="store_true", help="Install new packages from package.json and update the lockfile")
    parser.add_argument("--test", action="store_true", help="Run frontend interaction tests before building")
    parser.add_argument("--dev", action="store_true", help="Run the Vite dev server with live reload instead of building")
    args = parser.parse_args()
    web = Path(__file__).resolve().parent
    installed = shutil.which("node")
    if installed:
        node = Path(installed).resolve()
    else:
        runtime_path = web.parent / "tmp/node-runtime/runtime.json"
        if not runtime_path.is_file():
            parser.exit(1, "Install Node.js LTS 22.12+ and run this command again.\n")
        runtime = json.loads(runtime_path.read_text(encoding="utf-8"))
        node = Path(runtime["directory"]) / "node.exe"
    npm_cli = node.parent / "node_modules/npm/bin/npm-cli.js"
    if not npm_cli.is_file():
        npm = shutil.which("npm")
        if npm and Path(npm).resolve().suffix == ".js":
            npm_cli = Path(npm).resolve()
        else:
            parser.exit(1, "Cannot find npm beside Node.js. Install the official Node.js LTS distribution.\n")
    environment = dict(os.environ)
    environment["PATH"] = str(node.parent) + os.pathsep + environment.get("PATH", "")
    commands = []
    if args.sync:
        commands.append(["install", "--no-audit", "--no-fund"])
    elif args.install:
        commands.append(["ci", "--no-audit", "--no-fund"])
    if args.test:
        commands.append(["test"])
    commands.append(["run", "dev"] if args.dev else ["run", "build"])
    for command in commands:
        subprocess.run([str(node), str(npm_cli), *command], cwd=web, env=environment, check=True)


if __name__ == "__main__":
    main()
