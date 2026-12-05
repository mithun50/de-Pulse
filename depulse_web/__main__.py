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
    ap.add_argument("--public-host", action="append", default=[], metavar="HOST",
                    help="also accept this host name, for a tunnel such as abc.trycloudflare.com "
                         "(testers still need the token link; use dummy data only)")
    a = ap.parse_args()
    import uvicorn

    from . import jobs
    from .app import LOCAL_HOSTS, create_app

    if a.runs_dir:
        from pathlib import Path
        jobs.RUNS = Path(a.runs_dir).resolve()

    # A fresh random token per start: only someone holding this link can use the console.
    token = secrets.token_urlsafe(24)
    url = f"http://127.0.0.1:{a.port}/?token={token}"
    print("de-Pulse console (local only). Open this link; it works until the console stops:")
    print(f"  {url}")
    hosts = tuple(h.strip().lower() for h in a.public_host if h.strip())
    for h in hosts:
        print(f"  https://{h}/?token={token}   (through the tunnel: dummy data only)")
    print("Press Ctrl+C to stop.")
    if a.open:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    # Bound to 127.0.0.1 only: the console shows original patient files. A tunnel reaches it only
    # when its host is named with --public-host, and every request still needs the token.
    uvicorn.run(create_app(token=token, allowed_hosts=LOCAL_HOSTS + hosts), host="127.0.0.1",
                port=a.port, log_level="warning", access_log=False, server_header=False)


if __name__ == "__main__":
    main()
