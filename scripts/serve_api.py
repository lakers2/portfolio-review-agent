from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from portfolio_review_agent.api_server import run


DEFAULT_WATCH_PATHS = ("src", "scripts")


def iter_watch_files(paths: list[str] | tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_file() and path.suffix == ".py":
            files.append(path)
            continue
        if not path.exists():
            continue
        files.extend(
            item
            for item in path.rglob("*.py")
            if "__pycache__" not in item.parts and ".venv" not in item.parts
        )
    return sorted(set(files))


def watch_signature(paths: list[str] | tuple[str, ...]) -> tuple[tuple[str, int, int], ...]:
    signature = []
    for path in iter_watch_files(paths):
        try:
            stat = path.stat()
        except OSError:
            continue
        signature.append((str(path), stat.st_mtime_ns, stat.st_size))
    return tuple(signature)


def serve_with_reload(host: str, port: int, watch_paths: list[str], poll_interval: float) -> None:
    script = Path(__file__).resolve()
    child_args = [sys.executable, str(script), "--host", host, "--port", str(port)]
    last_signature = watch_signature(watch_paths)
    process = subprocess.Popen(child_args)
    print(f"reload=on watching={','.join(watch_paths)}")
    try:
        while True:
            time.sleep(poll_interval)
            if process.poll() is not None:
                process = subprocess.Popen(child_args)
                last_signature = watch_signature(watch_paths)
                continue
            current_signature = watch_signature(watch_paths)
            if current_signature != last_signature:
                print("change detected; restarting server")
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                process = subprocess.Popen(child_args)
                last_signature = current_signature
    except KeyboardInterrupt:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve Portfolio Review Agent API and UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--reload", action="store_true", help="Restart the local server when Python source files change.")
    parser.add_argument("--reload-interval", type=float, default=1.0, help="Polling interval for --reload, in seconds.")
    parser.add_argument(
        "--reload-path",
        action="append",
        dest="reload_paths",
        help="File or directory to watch. Can be passed multiple times.",
    )
    args = parser.parse_args()
    if args.reload:
        serve_with_reload(args.host, args.port, args.reload_paths or list(DEFAULT_WATCH_PATHS), args.reload_interval)
        return 0
    run(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
