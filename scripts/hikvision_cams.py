#!/usr/bin/env python3
"""Hikvision IP Camera & NVR Discovery, Channel Listing, and Live Snapshot CLI.

Zero third-party Python dependencies (uses Python 3 stdlib + system curl).
Supports SADP multicast discovery, local/MikroTik routed subnet scanning,
ISAPI Digest authentication, automatic NVR StreamingProxy fallback, and VLC RTSP.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

CAM_PORTS = (554, 8000, 80, 443)
SADP_MULTICAST = ("239.255.255.250", 37020)
DEFAULT_OUT_DIR = Path.cwd() / "snapshots"


def load_env_file(env_path: Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE .env file without mutating os.environ."""
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def resolve_credentials(args: argparse.Namespace) -> tuple[str, str]:
    """Resolve Hikvision username and password from CLI flags, env vars, or .env."""
    skill_root = Path(__file__).resolve().parent.parent
    dotenv = load_env_file(skill_root / ".env")
    user = args.user or os.environ.get("HIK_USER") or dotenv.get("HIK_USER", "")
    password = args.password or os.environ.get("HIK_PASS") or dotenv.get("HIK_PASS", "")
    return user, password


def resolve_subnets(raw_flag: str = "") -> list[str]:
    """Resolve optional /24 subnet prefixes from --subnets flag, HIK_SUBNETS env, or .env."""
    skill_root = Path(__file__).resolve().parent.parent
    dotenv = load_env_file(skill_root / ".env")
    raw = raw_flag or os.environ.get("HIK_SUBNETS") or dotenv.get("HIK_SUBNETS", "")
    return [re.sub(r"(?:\.0)?/\d+$", "", s.strip()) for s in raw.split(",") if s.strip()]


def detect_local_subnet() -> str | None:
    """Detect the active IPv4 /24 subnet prefix (e.g. '192.168.50')."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        local_ip = sock.getsockname()[0]
        sock.close()
        parts = local_ip.split(".")
        if len(parts) == 4:
            return ".".join(parts[:3])
    except OSError:
        pass
    return None


def sadp_discover(timeout: float = 1.8) -> list[dict[str, str]]:
    """Broadcast a Hikvision SADP UDP multicast probe on L2 LAN."""
    payload = (
        f'<?xml version="1.0" encoding="utf-8"?>'
        f"<Probe><Uuid>{str(uuid.uuid4()).upper()}</Uuid><Types>inquiry</Types></Probe>"
    ).encode("utf-8")
    devices: list[dict[str, str]] = []
    seen: set[str] = set()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.settimeout(timeout)
        sock.sendto(payload, SADP_MULTICAST)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, src = sock.recvfrom(65535)
            except socket.timeout:
                break
            text = data.decode("utf-8", errors="ignore")
            ip_m = re.search(r"<IPv4Address>(.*?)</IPv4Address>", text)
            mac_m = re.search(r"<MAC>(.*?)</MAC>", text)
            mod_m = re.search(r"<DeviceDescription>(.*?)</DeviceDescription>", text)
            ip = ip_m.group(1) if ip_m else src[0]
            if ip not in seen:
                seen.add(ip)
                devices.append(
                    {
                        "ip": ip,
                        "mac": mac_m.group(1) if mac_m else "-",
                        "model": mod_m.group(1) if mod_m else "Unknown",
                        "source": "SADP",
                    }
                )
        sock.close()
    except OSError:
        pass
    return devices


def probe_routed_gateways(local_prefix: str | None) -> list[str]:
    """Ping common MikroTik/VLAN gateway .1 addresses to discover routed subnets."""
    candidates = [f"192.168.{x}" for x in list(range(0, 101)) + [110, 120, 150, 168, 200, 254]]
    candidates += [f"172.16.{x}" for x in (0, 1, 10, 20, 50, 100)]
    candidates += [f"10.{x}.{y}" for x in (0, 1, 10, 20, 50) for y in (0, 1, 10)]
    candidates = [p for p in candidates if p != local_prefix]

    def ping_prefix(prefix: str) -> str | None:
        res = subprocess.run(
            ["ping", "-c", "1", "-W", "350", f"{prefix}.1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return prefix if res.returncode == 0 else None

    with concurrent.futures.ThreadPoolExecutor(max_workers=128) as pool:
        return [p for p in pool.map(ping_prefix, candidates) if p]


def scan_subnet_cameras(prefix: str, timeout: float = 0.25) -> list[dict[str, Any]]:
    """Scan all 254 hosts in a /24 subnet for Hikvision/RTSP camera ports."""

    def check_host(octet: int) -> dict[str, Any] | None:
        ip = f"{prefix}.{octet}"
        opened: list[int] = []
        for port in CAM_PORTS:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            if sock.connect_ex((ip, port)) == 0:
                opened.append(port)
            sock.close()
        if 554 in opened or 8000 in opened:
            return {"ip": ip, "ports": opened, "subnet": f"{prefix}.0/24"}
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=128) as pool:
        return [item for item in pool.map(check_host, range(1, 255)) if item]


def curl_isapi(ip: str, path: str, user: str, password: str, out_file: Path | None = None) -> tuple[str, str]:
    """Execute a Hikvision ISAPI Digest-authenticated HTTP GET request via curl."""
    url = f"http://{ip}{path}"
    base = ["curl", "-sS", "--digest", "-u", f"{user}:{password}", "--max-time", "5"]
    if out_file is not None:
        cmd = [*base, "-o", str(out_file), "-w", "%{http_code}", url]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return res.stdout.strip(), ""
    cmd = [*base, "-w", "\n%{http_code}", url]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    parts = res.stdout.rsplit("\n", 1)
    if len(parts) == 2:
        return parts[1].strip(), parts[0]
    return "", res.stdout


def get_device_info(ip: str, user: str, password: str) -> dict[str, str]:
    """Query /ISAPI/System/deviceInfo for model, type, and device name."""
    code, body = curl_isapi(ip, "/ISAPI/System/deviceInfo", user, password)
    dtype = re.search(r"<deviceType>(.*?)</deviceType>", body)
    model = re.search(r"<model>(.*?)</model>", body)
    name = re.search(r"<deviceName>(.*?)</deviceName>", body)
    return {
        "ip": ip,
        "http": code,
        "type": dtype.group(1) if dtype else "-",
        "model": model.group(1) if model else "-",
        "name": name.group(1) if name else "-",
    }


def list_nvr_channels(nvr_ip: str, user: str, password: str) -> list[dict[str, str]]:
    """Retrieve all configured InputProxy channels from a Hikvision NVR."""
    code, body = curl_isapi(nvr_ip, "/ISAPI/ContentMgmt/InputProxy/channels", user, password)
    if code != "200":
        raise RuntimeError(f"NVR {nvr_ip} returned HTTP {code} (check credentials)")
    channels: list[dict[str, str]] = []
    for block in re.findall(r"<InputProxyChannel[^>]*>(.*?)</InputProxyChannel>", body, re.S):
        cid = re.search(r"<id>(\d+)</id>", block)
        name = re.search(r"<name>(.*?)</name>", block)
        ip = re.search(r"<ipAddress>(.*?)</ipAddress>", block)
        proto = re.search(r"<proxyProtocol>(.*?)</proxyProtocol>", block)
        channels.append(
            {
                "channel": cid.group(1) if cid else "?",
                "stream_id": f"{cid.group(1)}01" if cid else "101",
                "ip": ip.group(1) if ip else "-",
                "name": name.group(1) if name else "-",
                "protocol": proto.group(1) if proto else "-",
            }
        )
    return channels


def is_valid_jpeg(path: Path) -> bool:
    """Verify file exists, is >1KB, and begins with JPEG SOI bytes (FF D8)."""
    if not path.is_file() or path.stat().st_size < 1000:
        return False
    with path.open("rb") as handle:
        return handle.read(2) == b"\xff\xd8"


def capture_snapshot(ip: str, stream_id: str, user: str, password: str, out_dir: Path) -> dict[str, Any]:
    """Capture a verified JPEG snapshot via direct ISAPI with NVR proxy fallback."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = int(time.time())
    safe_ip = ip.replace(".", "_")
    out_path = out_dir / f"cam_{safe_ip}_ch{stream_id}_{ts}.jpg"
    endpoints = (
        f"/ISAPI/Streaming/channels/{stream_id}/picture",
        f"/ISAPI/ContentMgmt/StreamingProxy/channels/{stream_id}/picture",
    )
    last_code = "000"
    for endpoint in endpoints:
        code, _ = curl_isapi(ip, endpoint, user, password, out_file=out_path)
        last_code = code
        if code == "200" and is_valid_jpeg(out_path):
            return {
                "ok": True,
                "ip": ip,
                "stream_id": stream_id,
                "http": code,
                "endpoint": endpoint,
                "bytes": out_path.stat().st_size,
                "path": str(out_path),
            }
        if out_path.exists():
            out_path.unlink()
    return {"ok": False, "ip": ip, "stream_id": stream_id, "http": last_code, "path": ""}


def cmd_discover(args: argparse.Namespace) -> int:
    """Run SADP + local/MikroTik routed subnet camera discovery."""
    user, password = resolve_credentials(args)
    local_prefix = detect_local_subnet()
    sadp_hits = sadp_discover()

    configured_subnets = resolve_subnets(args.subnets)
    if configured_subnets:
        subnets = configured_subnets
    else:
        subnets = [local_prefix] if local_prefix else []
        if not args.local_only:
            subnets.extend(probe_routed_gateways(local_prefix))

    all_hosts: list[dict[str, Any]] = []
    for prefix in dict.fromkeys(subnets):
        all_hosts.extend(scan_subnet_cameras(prefix))

    if user and password and args.identify:
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
            infos = list(pool.map(lambda h: get_device_info(h["ip"], user, password), all_hosts))
        info_map = {item["ip"]: item for item in infos}
        for host in all_hosts:
            host.update(info_map.get(host["ip"], {}))

    result = {"local_subnet": f"{local_prefix}.0/24" if local_prefix else None, "subnets_scanned": subnets, "sadp": sadp_hits, "devices": all_hosts}
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    print(f"Subnets scanned: {', '.join(f'{s}.0/24' for s in subnets)}")
    print(f"SADP devices ({len(sadp_hits)}):")
    for dev in sadp_hits:
        print(f"  {dev['ip']:15s}  {dev['mac']:18s}  {dev['model']}")
    print(f"\nCamera / NVR hosts ({len(all_hosts)}):")
    for dev in all_hosts:
        extra = f" | {dev.get('type', '')} {dev.get('model', '')} (HTTP {dev.get('http', '')})" if "http" in dev else ""
        print(f"  {dev['ip']:15s}  ports={dev['ports']}{extra}")
    return 0


def cmd_channels(args: argparse.Namespace) -> int:
    """List channels configured on a Hikvision NVR."""
    user, password = resolve_credentials(args)
    if not user or not password:
        print("Error: Provide credentials via --user/--pass, HIK_USER/HIK_PASS, or .env", file=sys.stderr)
        return 2
    channels = list_nvr_channels(args.nvr, user, password)
    if args.json:
        print(json.dumps({"nvr": args.nvr, "channels": channels}, indent=2, ensure_ascii=False))
        return 0
    print(f"NVR {args.nvr} — {len(channels)} channels:")
    for ch in channels:
        print(f"  ch {ch['channel']:>2s} (stream {ch['stream_id']:>4s}) | {ch['ip']:15s} | {ch['name']}")
    return 0


def cmd_snap(args: argparse.Namespace) -> int:
    """Capture a single camera or NVR channel snapshot."""
    user, password = resolve_credentials(args)
    if not user or not password:
        print("Error: Provide credentials via --user/--pass, HIK_USER/HIK_PASS, or .env", file=sys.stderr)
        return 2
    res = capture_snapshot(args.ip, args.ch, user, password, Path(args.out))
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    elif res["ok"]:
        print(f"SAVED {res['path']} ({res['bytes']} bytes via {res['endpoint']})")
    else:
        print(f"FAILED {args.ip} ch{args.ch} (HTTP {res['http']})", file=sys.stderr)
    return 0 if res["ok"] else 1


def cmd_snap_nvr(args: argparse.Namespace) -> int:
    """Capture live snapshots from multiple or all channels on an NVR."""
    user, password = resolve_credentials(args)
    if not user or not password:
        print("Error: Provide credentials via --user/--pass, HIK_USER/HIK_PASS, or .env", file=sys.stderr)
        return 2
    channels = list_nvr_channels(args.nvr, user, password)
    if args.channels:
        wanted = {c.strip() for c in args.channels.split(",") if c.strip()}
        channels = [c for c in channels if c["channel"] in wanted]
    out_dir = Path(args.out)

    def grab(ch: dict[str, str]) -> dict[str, Any]:
        # Try NVR proxy first, fallback to direct camera IP if NVR rejects
        res = capture_snapshot(args.nvr, ch["stream_id"], user, password, out_dir)
        if not res["ok"] and ch["ip"] != "-":
            res = capture_snapshot(ch["ip"], "101", user, password, out_dir)
        return {**res, "channel": ch["channel"], "name": ch["name"], "camera_ip": ch["ip"]}

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(grab, channels))

    if args.json:
        print(json.dumps({"nvr": args.nvr, "results": results}, indent=2, ensure_ascii=False))
        return 0
    for item in results:
        status = f"OK ({item['bytes']} B) -> {item['path']}" if item["ok"] else f"FAIL (HTTP {item['http']})"
        print(f"  ch {item['channel']:>2s} | {item['camera_ip']:15s} | {item['name']:18s} | {status}")
    return 0


def cmd_vlc(args: argparse.Namespace) -> int:
    """Launch live RTSP stream in VLC (macOS)."""
    user, password = resolve_credentials(args)
    if not user or not password:
        print("Error: Provide credentials via --user/--pass, HIK_USER/HIK_PASS, or .env", file=sys.stderr)
        return 2
    rtsp_url = f"rtsp://{user}:{password}@{args.ip}:554/Streaming/Channels/{args.ch}"
    subprocess.Popen(["open", "-a", "VLC", rtsp_url])
    print(f"Opened VLC for rtsp://{user}:***@{args.ip}:554/Streaming/Channels/{args.ch}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(description="Hikvision IP Camera & NVR Discovery and Snapshot CLI")
    parser.add_argument("--user", default="", help="Hikvision username (or HIK_USER env / .env)")
    parser.add_argument("--pass", dest="password", default="", help="Hikvision password (or HIK_PASS env / .env)")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    sub = parser.add_subparsers(dest="command", required=True)

    p_disc = sub.add_parser("discover", help="Discover cameras/NVRs via SADP and subnet scanning")
    p_disc.add_argument("--subnets", default="", help="Comma-separated /24 prefixes (e.g. 192.168.50,192.168.60,172.16.0)")
    p_disc.add_argument("--local-only", action="store_true", help="Skip MikroTik routed gateway probing")
    p_disc.add_argument("--identify", action="store_true", help="Query ISAPI deviceInfo using credentials")
    p_disc.set_defaults(func=cmd_discover)

    p_ch = sub.add_parser("channels", help="List channels on a Hikvision NVR")
    p_ch.add_argument("--nvr", required=True, help="NVR IP address")
    p_ch.set_defaults(func=cmd_channels)

    p_snap = sub.add_parser("snap", help="Capture a live snapshot from one camera or NVR channel")
    p_snap.add_argument("--ip", required=True, help="Camera or NVR IP address")
    p_snap.add_argument("--ch", default="101", help="Stream channel ID (default: 101; ch2=201, ch3=301)")
    p_snap.add_argument("--out", default=str(DEFAULT_OUT_DIR), help="Output directory for JPEG snapshots")
    p_snap.set_defaults(func=cmd_snap)

    p_snvr = sub.add_parser("snap-nvr", help="Capture snapshots from multiple/all channels of an NVR")
    p_snvr.add_argument("--nvr", required=True, help="NVR IP address")
    p_snvr.add_argument("--channels", default="", help="Comma-separated channel numbers (e.g. 1,2,8); omit with --all")
    p_snvr.add_argument("--all", action="store_true", help="Capture all channels on the NVR")
    p_snvr.add_argument("--out", default=str(DEFAULT_OUT_DIR), help="Output directory for JPEG snapshots")
    p_snvr.set_defaults(func=cmd_snap_nvr)

    p_vlc = sub.add_parser("vlc", help="Open live RTSP stream in VLC")
    p_vlc.add_argument("--ip", required=True, help="Camera or NVR IP address")
    p_vlc.add_argument("--ch", default="101", help="Stream channel ID (default: 101)")
    p_vlc.set_defaults(func=cmd_vlc)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
