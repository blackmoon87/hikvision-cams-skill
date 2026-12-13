#!/usr/bin/env python3
"""Lightweight Local Camera Frame Viewer Server for Hikvision Cameras & NVRs.

Serves a two-list web dashboard (Networks List + Cameras List) that refreshes
live ISAPI JPEG snapshots at selectable low-frame intervals (5s / 10s / 30s).
Zero third-party Python dependencies and zero ffmpeg required.
Binds to 127.0.0.1 by default.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hikvision_cams as hik  # noqa: E402

IP_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")
CH_RE = re.compile(r"^\d{1,4}$")
SKILL_ROOT = Path(__file__).resolve().parent.parent
WEB_INDEX = SKILL_ROOT / "web" / "index.html"


class CameraInventory:
    """Thread-safe cache of discovered networks, NVRs, and cameras."""

    def __init__(self, user: str, password: str, subnets_override: list[str] | None = None) -> None:
        self.user = user
        self.password = password
        self.subnets_override = subnets_override
        self._lock = threading.Lock()
        self._networks: list[dict[str, Any]] = []

    def get_networks(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Return cached networks/cameras or perform a fresh network scan."""
        with self._lock:
            if self._networks and not force_refresh:
                return self._networks
        discovered = self._discover_all()
        with self._lock:
            self._networks = discovered
        return discovered

    def _discover_all(self) -> list[dict[str, Any]]:
        local_prefix = hik.detect_local_subnet()
        if self.subnets_override:
            prefixes = self.subnets_override
        else:
            prefixes = [local_prefix] if local_prefix else []
            prefixes.extend(hik.probe_routed_gateways(local_prefix))
        prefixes = list(dict.fromkeys(p for p in prefixes if p))

        networks: list[dict[str, Any]] = []
        for prefix in prefixes:
            hosts = hik.scan_subnet_cameras(prefix)
            if not hosts:
                continue
            net_entry = self._build_network_entry(prefix, hosts)
            if net_entry["cameras"]:
                networks.append(net_entry)
        return networks

    def _build_network_entry(self, prefix: str, hosts: list[dict[str, Any]]) -> dict[str, Any]:
        subnet = f"{prefix}.0/24"
        nvr_ip = ""
        cameras: list[dict[str, Any]] = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            infos = list(pool.map(lambda h: hik.get_device_info(h["ip"], self.user, self.password), hosts))

        nvrs = [info for info in infos if info["http"] == "200" and "NVR" in info["type"].upper()]
        if nvrs:
            nvr_ip = nvrs[0]["ip"]
            try:
                for ch in hik.list_nvr_channels(nvr_ip, self.user, self.password):
                    cameras.append(
                        {
                            "channel": ch["channel"],
                            "stream_id": ch["stream_id"],
                            "ip": ch["ip"],
                            "name": ch["name"] or f"Camera {ch['channel']}",
                            "nvr": nvr_ip,
                        }
                    )
            except RuntimeError:
                pass

        if not cameras:
            for idx, info in enumerate(infos, 1):
                if info["http"] == "200":
                    cameras.append(
                        {
                            "channel": str(idx),
                            "stream_id": "101",
                            "ip": info["ip"],
                            "name": info["name"] if info["name"] != "-" else f"Camera {idx}",
                            "nvr": "",
                        }
                    )

        return {
            "subnet": subnet,
            "label": f"Network {subnet}",
            "nvr": nvr_ip,
            "cameras": cameras,
        }


def fetch_isapi_jpeg(ip: str, stream_id: str, nvr_ip: str, user: str, password: str) -> bytes | None:
    """Fetch a single live JPEG frame via direct ISAPI or NVR StreamingProxy."""
    targets: list[tuple[str, str]] = [
        (ip, "/ISAPI/Streaming/channels/101/picture"),
    ]
    if nvr_ip:
        targets.extend(
            [
                (nvr_ip, f"/ISAPI/Streaming/channels/{stream_id}/picture"),
                (nvr_ip, f"/ISAPI/ContentMgmt/StreamingProxy/channels/{stream_id}/picture"),
            ]
        )
    for host, path in targets:
        cmd = [
            "curl", "-sS", "--digest", "-u", f"{user}:{password}",
            "--max-time", "4", f"http://{host}{path}",
        ]
        res = subprocess.run(cmd, capture_output=True, check=False)
        if len(res.stdout) > 1000 and res.stdout[:2] == b"\xff\xd8":
            return res.stdout
    return None


def make_handler(inventory: CameraInventory) -> type[BaseHTTPRequestHandler]:
    """Build an HTTP request handler bound to the shared CameraInventory."""

    class FrameViewerHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}\n")

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            if path == "/api/login":
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(min(length, 4096))
                try:
                    data = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    self.send_error(HTTPStatus.BAD_REQUEST)
                    return
                user = str(data.get("user", "")).strip()
                pw = str(data.get("pass", ""))
                subnets_raw = str(data.get("subnets", "")).strip()
                if not user or not pw:
                    self.send_error(HTTPStatus.BAD_REQUEST, "username and password required")
                    return
                inventory.user = user
                inventory.password = pw
                inventory.subnets_override = hik.resolve_subnets(subnets_raw) or None
                with inventory._lock:
                    inventory._networks = []
                self._send_json({"ok": True})
                return
            if path == "/api/refresh":
                self._send_json({"networks": inventory.get_networks(force_refresh=True)})
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                html = WEB_INDEX.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return

            if parsed.path == "/api/status":
                self._send_json({
                    "authenticated": bool(inventory.user and inventory.password),
                    "subnets": ",".join(inventory.subnets_override or []),
                })
                return

            if parsed.path == "/api/networks":
                if not (inventory.user and inventory.password):
                    self._send_json({"networks": [], "auth_required": True})
                    return
                self._send_json({"networks": inventory.get_networks(force_refresh=False)})
                return

            if parsed.path == "/api/snapshot":
                self._handle_snapshot(parsed.query)
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def _handle_snapshot(self, query: str) -> None:
            params = urllib.parse.parse_qs(query)
            ip = params.get("ip", [""])[0].strip()
            ch = params.get("ch", ["101"])[0].strip()
            nvr = params.get("nvr", [""])[0].strip()
            if not IP_RE.match(ip) or not CH_RE.match(ch) or (nvr and not IP_RE.match(nvr)):
                self.send_error(HTTPStatus.BAD_REQUEST, "Invalid camera parameters")
                return
            jpeg = fetch_isapi_jpeg(ip, ch, nvr, inventory.user, inventory.password)
            if not jpeg:
                self.send_error(HTTPStatus.BAD_GATEWAY, "Unable to fetch snapshot")
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg)))
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            self.end_headers()
            self.wfile.write(jpeg)

    return FrameViewerHandler


def main() -> int:
    parser = argparse.ArgumentParser(description="Lightweight Local Hikvision Frame Viewer Server (5s / 10s / 30s)")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument("--user", default="", help="Hikvision username (or HIK_USER / .env)")
    parser.add_argument("--pass", dest="password", default="", help="Hikvision password (or HIK_PASS / .env)")
    parser.add_argument("--subnets", default="", help="Optional comma-separated /24 prefixes (e.g. 192.168.50,192.168.60,172.16.0)")
    args = parser.parse_args()

    user, password = hik.resolve_credentials(args)
    subnets = hik.resolve_subnets(args.subnets) or None
    inventory = CameraInventory(user=user, password=password, subnets_override=subnets)

    class ReusableThreadingHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = True

    server = None
    bound_port = args.port
    for candidate_port in range(args.port, args.port + 20):
        try:
            server = ReusableThreadingHTTPServer((args.host, candidate_port), make_handler(inventory))
            bound_port = candidate_port
            break
        except OSError as exc:
            if exc.errno == 48 or exc.errno == 98:  # EADDRINUSE (macOS=48, Linux=98)
                continue
            raise
    if server is None:
        raise RuntimeError(f"No available port found in range {args.port}-{args.port + 19}")

    if bound_port != args.port:
        print(f"Port {args.port} was in use; bound to next available port {bound_port}.")
    print(f"Hikvision Frame Viewer running at http://{args.host}:{bound_port} (ISAPI low-frame JPEG: 5s / 10s / 30s)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
