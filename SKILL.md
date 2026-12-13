---
name: hikvision-cams
description: Discover, inspect, and capture live snapshots or RTSP streams from Hikvision IP cameras and NVRs across local LAN and MikroTik-routed subnets (SADP, ISAPI Digest Auth, NVR Proxy fallback, and VLC streaming).
triggers:
  - "view cams"
  - "view now"
  - "check office cameras"
  - "detect cameras on mikrotik"
  - "list nvr channels"
  - "take camera snapshot"
  - "open camera in vlc"
prerequisites:
  - tool: python3
    check: "command -v python3"
  - tool: curl
    check: "command -v curl"
priority: 9
conflicts_with: []
pairs_well_with:
  - lan-pc-scanner
---

# Hikvision Cameras & NVR Skill (`hikvision-cams`)

Zero-dependency macOS/Linux toolkit for discovering Hikvision IP cameras & NVRs across local and MikroTik-routed subnets, listing NVR channels, capturing verified live JPEG snapshots, and launching live RTSP feeds in VLC.

## Decision Guide — When to Use This Skill

| Situation | Command |
|---|---|
| **Main Launch Option (Zero Python / Zero Go)**: Run prebuilt single binary from GitHub Releases (auto-opens browser + in-browser Login) | `./hikvision-cams-macos-arm64` (or `hikvision-cams-windows-amd64.exe`) → `http://127.0.0.1:8765` |
| Start local Low-Frame Image Viewer via Python fallback (`5s / 10s / 30s`, Networks List + Cameras List) | `python3 scripts/live_server.py` (or add `--subnets 192.168.50,192.168.60,172.16.0`) → `http://127.0.0.1:8765` |
| Discover all cameras/NVRs on local LAN + MikroTik routed subnets | `python3 scripts/hikvision_cams.py discover` |
| Discover cameras on specific subnets only | `python3 scripts/hikvision_cams.py discover --subnets 192.168.50,192.168.60,172.16.0` |
| List all cameras/channels attached to an NVR | `python3 scripts/hikvision_cams.py channels --nvr <NVR_IP>` |
| Capture a live snapshot from one camera or NVR channel | `python3 scripts/hikvision_cams.py snap --ip <IP> --ch 101` |
| Capture live snapshots from all channels of an NVR | `python3 scripts/hikvision_cams.py snap-nvr --nvr <NVR_IP> --all` |
| Open live RTSP stream in VLC | `python3 scripts/hikvision_cams.py vlc --ip <IP> --ch 101` |
| Start local Low-Frame Image Viewer web dashboard (`5s / 10s / 30s`, Networks List + Cameras List, zero ffmpeg) | `python3 scripts/live_server.py` (or add `--subnets 192.168.50,192.168.60,172.16.0`) → `http://127.0.0.1:8765` |
| Machine-readable JSON output for agent pipelines | Append `--json` to any command |

---

## Credential Handling & First-Run Agent Onboarding (Security Rule)

- **Never hardcode credentials** inside `SKILL.md`, Python scripts, or HTML/JS.
- **First-Run Check on Any New PC**: Before running any authenticated command (`channels`, `snap`, `snap-nvr`, `vlc`, `live_server.py`), check whether `.env` (in the skill root) or `HIK_USER` + `HIK_PASS` environment variables already exist.
  - If **missing**: **STOP and ask the user** for their Hikvision `username` and `password`.
  - Once provided, write them to `<skill_root>/.env` with `chmod 600` (`HIK_USER=...` and `HIK_PASS=...`) so future runs work automatically without passing secrets on the command line.
  - Never commit or push `.env` (it is excluded by `.gitignore`).
- **Lockout Protection**: Hikvision devices temporarily lock accounts after ~5–7 failed login attempts. On `HTTP 401`, stop immediately and verify the password with the user — never brute-force.
- **macOS Gatekeeper / Windows SmartScreen (Prebuilt Binary)**: When launching a downloaded release binary on macOS, clear the browser quarantine attribute first (`xattr -d com.apple.quarantine <binary> && chmod +x <binary>`) or instruct the user to click **System Settings → Privacy & Security → Open Anyway** (and **More info → Run anyway** on Windows).

---

## Agent Operating Protocol

1. **Discovery**: Run `discover` first to find active NVRs and IP cameras across the local `/24` subnet (SADP multicast `239.255.255.250:37020` + camera port scan `554/8000`) and MikroTik-routed subnets.
2. **Channel Mapping**: Run `channels --nvr <NVR_IP>` to retrieve channel IDs, camera IPs, and human-readable camera names.
3. **Live Verification**:
   - Capture snapshots via `snap` or `snap-nvr` (automatically tries `/ISAPI/Streaming/channels/<ch>/picture` and falls back to NVR proxy `/ISAPI/ContentMgmt/StreamingProxy/channels/<ch>/picture`).
   - Verify JPEG header (`FF D8`) and file size > 1 KB.
   - Visually inspect captured images with `read_file` before reporting occupancy or status.
4. **Refresh Caching**: Always use timestamped filenames (handled automatically by the script) when the user asks to refresh (`view now`) so UI viewers never display cached frames.
