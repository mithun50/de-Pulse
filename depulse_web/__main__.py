"""Start the de-Pulse web console: python -m depulse_web [--port 8765] [--open]."""
from __future__ import annotations

import argparse
import secrets
import threading
import webbrowser


def main() -> None:
    ap = argparse.ArgumentParser(prog="depulse_web", description="de-Pulse local web console")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--open", action="store_true", help="open the console in the default browser")
    ap.add_argument("--runs-dir", help="where runs are kept (default: runs/ui in the repository)")
    a = ap.parse_args()
    import uvicorn

    from . import jobs
    from .app import create_app

    if a.runs_dir:
        from pathlib import Path
        jobs.RUNS = Path(a.runs_dir).resolve()

    # A fresh random token per start: only someone holding this link can use the console.
    token = secrets.token_urlsafe(24)
    url = f"http://127.0.0.1:{a.port}/?token={token}"
    print("de-Pulse console (local only). Open this link; it works until the console stops:")
    print(f"  {url}")
    print("Press Ctrl+C to stop.")
    if a.open:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    # 127.0.0.1 only: the console shows original patient files and must never face a network.
    uvicorn.run(create_app(token=token), host="127.0.0.1", port=a.port, log_level="warning",
                access_log=False, server_header=False)


if __name__ == "__main__":
    main()
