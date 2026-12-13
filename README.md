# Hikvision Cameras Skill / مهارة كاميرات Hikvision

**[English](#english) | [العربية](#العربية)**

---

<a id="english"></a>
## English

Standalone, **zero-dependency** Hikvision IP camera & NVR viewer and discovery skill. Auto-detects cameras across the local LAN and MikroTik-routed subnets, with a lightweight **low-frame JPEG web viewer (`5s / 10s / 30s`)** featuring two side-by-side lists (**Networks List** + **Cameras List**) and zero `ffmpeg` required.

### Main Launch Option (Recommended — No Python, No Go, No Setup)

Download the single executable for your OS from [**GitHub Releases**](https://github.com/blackmoon87/hikvision-cams-skill/releases):

| OS | File |
|---|---|
| **Windows (64-bit)** | `hikvision-cams-windows-amd64.exe` |
| **macOS (Apple Silicon)** | `hikvision-cams-macos-arm64` |
| **macOS (Intel)** | `hikvision-cams-macos-amd64` |
| **Linux (64-bit)** | `hikvision-cams-linux-amd64` |

1. **Double-click** the downloaded file (or run `./hikvision-cams-macos-arm64` in Terminal).
2. Your browser opens automatically at `http://127.0.0.1:8765`.
3. Enter your Hikvision **Username** and **Password** in the in-browser login popup (optional: specify subnets, or leave blank for full auto-detect).
4. Choose a network from **Networks List**, click any camera in **Cameras List**, and pick **`5s` / `10s` / `30s`** refresh (`1x` or `2x2` grid).

*(Optional CLI flags for the binary: `--port 8765`, `--subnets 192.168.50,192.168.60,172.16.0`, `--no-open`, or place a `.env` file next to the binary).*

> **First-Run OS Security Notice (Unsigned Open-Source Binary):**
> - **macOS ("Apple could not verify...")**: Click **Done** → open **System Settings → Privacy & Security** → scroll down and click **Open Anyway** (one time only). Or in Terminal:
>   ```bash
>   xattr -d com.apple.quarantine ./hikvision-cams-macos-arm64 && chmod +x ./hikvision-cams-macos-arm64 && ./hikvision-cams-macos-arm64
>   ```
> - **Windows ("Windows protected your PC")**: Click **More info → Run anyway** (one time only).

---

### Alternative: Python CLI & AI Agent Skill

| File | Description |
|---|---|
| `SKILL.md` | Agent skill definition, decision table, and first-run credential onboarding rules |
| `cmd/hikvision-cams/main.go` | Single-binary Go server (embeds `web/index.html`, built-in HTTP Digest Auth, auto-opens browser) |
| `web/index.html` | Self-contained web UI (**Networks List** + **Cameras List**, in-browser Login modal, `5s / 10s / 30s`, `1x` / `2x2`) |
| `scripts/hikvision_cams.py` | Zero-dependency Python 3 CLI (`stdlib` + `curl`) for SADP/subnet discovery, NVR channels, snapshots, and VLC |
| `scripts/live_server.py` | Python fallback for the local low-frame web viewer (`127.0.0.1:8765`) |
| `.env.example` | Credentials & optional subnets template (copy to `.env` — never commit `.env`) |
| `install.sh` | Installs the skill into `~/.gemini/config/skills/hikvision-cams` + CLI symlinks |

#### Quick Setup (Python / Agent)
```bash
cd hikvision-cams-skill
chmod +x install.sh scripts/hikvision_cams.py scripts/live_server.py
cp .env.example .env && chmod 600 .env
# Edit .env with HIK_USER and HIK_PASS (optional: HIK_SUBNETS)
```

#### CLI Commands
```bash
# Auto-discover all cameras & NVRs (Local LAN + MikroTik subnets)
python3 scripts/hikvision_cams.py discover
python3 scripts/hikvision_cams.py discover --subnets 192.168.50,192.168.60,172.16.0 --identify

# List NVR channels
python3 scripts/hikvision_cams.py channels --nvr 192.168.50.2

# Capture live snapshots (direct camera or automatic NVR proxy)
python3 scripts/hikvision_cams.py snap --ip 192.168.50.10 --ch 101
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.60.249 --channels 1,2,3

# Open RTSP stream in VLC (macOS)
python3 scripts/hikvision_cams.py vlc --ip 192.168.50.10 --ch 101

# Launch Python fallback web viewer
python3 scripts/live_server.py --port 8765
```

### Security Notes
- Never hardcode passwords in code or `SKILL.md`. Credentials entered in the web modal live in memory only.
- `.env` and `snapshots/` are excluded via `.gitignore`.
- On `HTTP 401`, stop immediately and verify credentials to avoid Hikvision account lockout.

---

<a id="العربية"></a>
## العربية

أداة ومهارة مستقلة بالكامل (**بدون Python وبدون Go وبدون `ffmpeg`**) لاكتشاف كاميرات وأجهزة NVR من Hikvision تلقائياً عبر الشبكة المحلية وشبكات راوتر MikroTik الفرعية، مع واجهة ويب محلية خفيفة تعرض صور الكاميرات بتحديث تلقائي (**`5s` / `10s` / `30s`**) وقائمتين جنباً إلى جنب (**Networks List** + **Cameras List**).

### طريقة التشغيل الرئيسية (الموصى بها — ملف واحد بدون أي تثبيت)

حمّل الملف الجاهز لنظامك مباشرةً من صفحة [**GitHub Releases**](https://github.com/blackmoon87/hikvision-cams-skill/releases):

| النظام | اسم الملف |
|---|---|
| **Windows (64-bit)** | `hikvision-cams-windows-amd64.exe` |
| **macOS (Apple Silicon)** | `hikvision-cams-macos-arm64` |
| **macOS (Intel)** | `hikvision-cams-macos-amd64` |
| **Linux (64-bit)** | `hikvision-cams-linux-amd64` |

1. اضغط **دبل كليك** على الملف المحمّل (أو شغّله من الطرفية `./hikvision-cams-macos-arm64`).
2. سيفتح متصفحك تلقائياً على `http://127.0.0.1:8765`.
3. أدخل **اسم المستخدم وكلمة المرور** في نافذة الدخول داخل الصفحة (ويمكنك ترك حقل الشبكات فارغاً للاكتشاف التلقائي الكامل).
4. اختر الشبكة من **Networks List** ثم اضغط أي كاميرا من **Cameras List** واختر سرعة التحديث **`5s` / `10s` / `30s`** وعرض `1x` أو `2x2`.

*(خيارات اختيارية عند التشغيل: `--port 8765`، `--subnets 192.168.50,192.168.60,172.16.0`، `--no-open`، أو وضع ملف `.env` بجانب الملف التنفيذي).*

> **ملاحظة أمنية لأول تشغيل فقط (ملف مفتوح المصدر غير موقّع بشهادة مدفوعة):**
> - **على macOS (رسالة "Apple could not verify..."):** اضغط **Done** ← افتح **System Settings ← Privacy & Security** ← انزل للأسفل واضغط **Open Anyway** (مرة واحدة فقط). أو عبر أمر واحد في Terminal:
>   ```bash
>   xattr -d com.apple.quarantine ./hikvision-cams-macos-arm64 && chmod +x ./hikvision-cams-macos-arm64 && ./hikvision-cams-macos-arm64
>   ```
> - **على Windows (رسالة SmartScreen):** اضغط **More info ← Run anyway** (مرة واحدة فقط).

---

### البديل: أوامر Python ومهارة الوكيل الذكي

| الملف | الوظيفة |
|---|---|
| `SKILL.md` | ملف تعريف المهارة وجدول القرار وقواعد طلب بيانات الدخول لأي وكيل ذكي |
| `cmd/hikvision-cams/main.go` | تطبيق Go المستقل (يدمج `web/index.html` ويدعم HTTP Digest ويفتح المتصفح تلقائياً) |
| `web/index.html` | واجهة العرض (**Networks List** + **Cameras List** + نافذة الدخول + `5s / 10s / 30s` + `1x` / `2x2`) |
| `scripts/hikvision_cams.py` | أداة Python 3 مستقلة (`stdlib` + `curl`) للاكتشاف وعرض القنوات وسحب اللقطات وفتح VLC |
| `scripts/live_server.py` | البديل بلغة Python للسيرفر المحلي (`127.0.0.1:8765`) |
| `.env.example` | قالب بيانات الدخول والشبكات الاختيارية (يُنسخ إلى `.env` ولا يُرفع إلى Git أبداً) |
| `install.sh` | تثبيت المهارة في `~/.gemini/config/skills/hikvision-cams` وربط أوامر الـ CLI |

#### الإعداد السريع (Python / للوكيل الذكي)
```bash
cd hikvision-cams-skill
chmod +x install.sh scripts/hikvision_cams.py scripts/live_server.py
cp .env.example .env && chmod 600 .env
# ضع HIK_USER و HIK_PASS داخل .env (واختيارياً HIK_SUBNETS)
```

#### أوامر الـ CLI
```bash
# اكتشاف تلقائي لكل الكاميرات وأجهزة NVR (المحلية + MikroTik)
python3 scripts/hikvision_cams.py discover
python3 scripts/hikvision_cams.py discover --subnets 192.168.50,192.168.60,172.16.0 --identify

# عرض قنوات NVR
python3 scripts/hikvision_cams.py channels --nvr 192.168.50.2

# التقاط صورة حية (مباشر أو عبر NVR Proxy تلقائياً)
python3 scripts/hikvision_cams.py snap --ip 192.168.50.10 --ch 101
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.60.249 --channels 1,2,3

# فتح البث المباشر في VLC
python3 scripts/hikvision_cams.py vlc --ip 192.168.50.10 --ch 101

# تشغيل بديل Python للواجهة المحلية
python3 scripts/live_server.py --port 8765
```

### ملاحظات أمنية
- لا تُحفظ أي كلمة مرور داخل الكود أو `SKILL.md`؛ بيانات الدخول المُدخلة عبر المتصفح تبقى في الذاكرة فقط.
- ملفات `.env` و`snapshots/` مستثناة تلقائياً عبر `.gitignore`.
- عند ظهور `HTTP 401` توقف فوراً وتأكد من كلمة المرور لتفادي القفل المؤقت في أجهزة Hikvision.
