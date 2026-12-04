"""Serve the built web app and the API on one port: `python -m saakshi.serve`.

The web app calls `/api/...`; in development Vite proxies that prefix to this
API, and here the same prefix is stripped before routing, so one URL works in
both places. Everything else is served from `web/dist` (build it first with
`cd web && npm run build`).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .api.main import create_app

DEFAULT_WEB_DIST = "web/dist"
DEFAULT_PORT = 8000
API_PREFIX = "/api"


class StripApiPrefix:
    """ASGI middleware: `/api/inspections` -> `/inspections` for the API routes."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            path = scope.get("path", "")
            if path == API_PREFIX or path.startswith(API_PREFIX + "/"):
                scope = dict(scope)
                scope["path"] = path[len(API_PREFIX) :] or "/"
                raw_path = scope.get("raw_path")
                if isinstance(raw_path, bytes):
                    scope["raw_path"] = raw_path[len(API_PREFIX) :] or b"/"
        await self.app(scope, receive, send)


def create_server_app(
    web_dist: str | Path = DEFAULT_WEB_DIST, data_dir: str | Path | None = None
) -> FastAPI:
    dist = Path(web_dist)
    if not (dist / "index.html").is_file():
        raise SystemExit(
            f"No built web app at {dist}. Run `cd web && npm install && npm run build` first."
        )
    app = create_app(data_dir)
    app.add_middleware(StripApiPrefix)
    # Mounted last: the API routes above win, everything else is the static app.
    app.mount("/", StaticFiles(directory=str(dist), html=True), name="web")
    return app


def print_phone_url(port: int) -> str | None:
    """SPEC-011: show the LAN URL, plus a terminal QR code when `qrcode` is installed."""
    from .doctor import lan_ip

    address = lan_ip()
    if not address:
        print("No LAN address found. Open the PC's Wi-Fi IP on port", port, "from the phone.")
        return None
    url = f"http://{address}:{port}"
    print(f"Open on your phone (same Wi-Fi): {url}")
    print("Windows Firewall may ask once to allow Python on private networks: allow it.")
    try:
        import qrcode  # optional extra

        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        qr.print_ascii(invert=True)
    except ImportError:
        pass
    return url


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Serve the Saakshi web app and API on one port.")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("SAAKSHI_PORT") or DEFAULT_PORT),
        help=f"port to listen on (default: SAAKSHI_PORT or {DEFAULT_PORT})",
    )
    parser.add_argument("--host", default=os.environ.get("SAAKSHI_HOST") or "127.0.0.1")
    parser.add_argument("--web-dist", default=DEFAULT_WEB_DIST)
    parser.add_argument(
        "--lan", action="store_true", help="listen on all interfaces and print the phone URL"
    )
    args = parser.parse_args(argv)

    app = create_server_app(args.web_dist)
    if args.lan:
        args.host = "0.0.0.0"
        print_phone_url(args.port)
    print(f"Saakshi on http://{args.host}:{args.port} (app + API, data in SAAKSHI_DATA_DIR)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
