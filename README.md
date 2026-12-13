# Hikvision Cameras Skill / مهارة كاميرات Hikvision

**[English](#english) | [العربية](#العربية)**

---

<a id="english"></a>
## English

Standalone, **zero-dependency** Hikvision IP camera & NVR discovery CLI and lightweight local web viewer (`5s / 10s / 30s` low-frame JPEG refresh — no `ffmpeg` required). Auto-detects cameras across the local LAN (via Hikvision SADP multicast & port scanning) as well as MikroTik-routed subnets.

### Contents

| File | Description |
|---|---|
| `SKILL.md` | Agent skill definition, decision table, and first-run credential onboarding rules |
| `scripts/hikvision_cams.py` | Zero-dependency Python 3 CLI (`stdlib` + `curl`) for discovery, NVR channel listing, live snapshots, and VLC RTSP launch |
| `scripts/live_server.py` | Lightweight local web server (`127.0.0.1:8765`, zero `ffmpeg`) serving auto-refreshing ISAPI JPEG frames (`5s / 10s / 30s`) |
| `web/index.html` | Self-contained web UI with two side-by-side lists (**Networks List** + **Cameras List**), `1x` / `2x2` view, search, and `5s / 10s / 30s` refresh |
| `.env.example` | Credentials & optional subnets template (copy to `.env` — never commit `.env`) |
| `install.sh` | One-command macOS/Linux installer into `~/.gemini/config/skills/hikvision-cams` + CLI symlinks |
| `README.md` | Bilingual English & Arabic setup and usage guide |

### 1. Quick Setup (One Time)

```bash
cd hikvision-cams-skill
chmod +x install.sh scripts/hikvision_cams.py scripts/live_server.py
cp .env.example .env
chmod 600 .env
```

Edit `.env` and set your Hikvision credentials:
```env
HIK_USER=admin
HIK_PASS=your_password_here

# Optional: speed up discovery by listing /24 prefixes (leave commented for full auto-detect)
# HIK_SUBNETS=192.168.50,192.168.60,172.16.0
```

*(Optional)* Install permanently as a global Antigravity / DoThat skill:
```bash
./install.sh
```

### 2. Usage Commands

#### A) Auto-Discover Cameras & NVRs (Local LAN + MikroTik Subnets)
```bash
python3 scripts/hikvision_cams.py discover

# Or specify subnets and identify models/device types
python3 scripts/hikvision_cams.py discover --subnets 192.168.50,192.168.60,172.16.0 --identify
```

#### B) List All Channels on an NVR
```bash
python3 scripts/hikvision_cams.py channels --nvr 192.168.50.2
```

#### C) Capture a Live Snapshot (Direct Camera or NVR Proxy)
```bash
# Direct IP camera
python3 scripts/hikvision_cams.py snap --ip 192.168.50.10 --ch 101

# Via NVR proxy (automatic fallback)
python3 scripts/hikvision_cams.py snap --ip 192.168.60.249 --ch 101
```

#### D) Capture Multiple or All Channels from an NVR
```bash
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.60.249 --channels 1,2,3
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.50.2 --all
```

#### E) Open Live RTSP Stream in VLC (macOS)
```bash
python3 scripts/hikvision_cams.py vlc --ip 192.168.50.10 --ch 101
```

#### F) Launch Local Low-Frame Web Viewer (`5s / 10s / 30s`)
```bash
# Full auto-detect across local LAN and MikroTik-routed subnets
python3 scripts/live_server.py --port 8765

# Or restrict to specific subnets via --subnets (or HIK_SUBNETS in .env)
python3 scripts/live_server.py --port 8765 --subnets 192.168.50,192.168.60,172.16.0
```
Open `http://127.0.0.1:8765` in your browser. The page provides **Networks List** + **Cameras List**, `5s / 10s / 30s` auto-refresh, `1x` / `2x2` grid view, instant snapshot download, and fullscreen mode.

### Security Notes
- Never hardcode passwords in `SKILL.md` or Python files — always use `.env` (`chmod 600`), environment variables (`HIK_USER` / `HIK_PASS`), or `--user` / `--pass`.
- `.env` and `snapshots/` are excluded via `.gitignore`.
- On `HTTP 401`, stop and verify credentials to avoid Hikvision account lockout.

---

<a id="العربية"></a>
## العربية

مجلد مهارة متكامل ومستقل (**بدون أي مكتبات Python خارجية وبدون `ffmpeg`**) لاكتشاف كاميرات وأجهزة NVR من Hikvision تلقائياً عبر الشبكة المحلية وشبكات راوتر MikroTik الفرعية، وسحب لقطات حية (Snapshots) أو عرضها عبر سيرفر محلي خفيف بتحديث تلقائي (`5s / 10s / 30s`).

### محتويات المجلد

| الملف | الوظيفة |
|---|---|
| `SKILL.md` | ملف تعريف المهارة وجدول القرار وقواعد طلب بيانات الدخول لأي وكيل ذكي |
| `scripts/hikvision_cams.py` | الأداة التنفيذية (`Python 3 stdlib` + `curl`) للاكتشاف وعرض القنوات وسحب اللقطات وفتح VLC |
| `scripts/live_server.py` | سيرفر محلي خفيف (`127.0.0.1:8765`) بدون `ffmpeg` لعرض صور الكاميرات الحية بتحديث `5s / 10s / 30s` |
| `web/index.html` | واجهة العرض بقائمتين: **Networks List (قائمة الشبكات)** + **Cameras List (قائمة الكاميرات)** مع عرض فردي `1x` أو شبكي `2x2` |
| `.env.example` | قالب بيانات الدخول والشبكات الاختيارية (يُنسخ إلى `.env` ولا يُرفع أبداً إلى Git) |
| `install.sh` | سكربت تثبيت تلقائي للمهارة في `~/.gemini/config/skills/hikvision-cams` وربط أوامر الـ CLI |
| `README.md` | دليل الإعداد والاستخدام باللغتين الإنجليزية والعربية |

### 1. الإعداد السريع (مرة واحدة)

```bash
cd hikvision-cams-skill
chmod +x install.sh scripts/hikvision_cams.py scripts/live_server.py
cp .env.example .env
chmod 600 .env
```

افتح ملف `.env` وضع بيانات الدخول الخاصة بك:
```env
HIK_USER=admin
HIK_PASS=كلمة_المرور_هنا

# اختياري: لتسريع الاكتشاف حدّد الشبكات (اتركه معلقاً للاكتشاف التلقائي الكامل)
# HIK_SUBNETS=192.168.50,192.168.60,172.16.0
```

*(اختياري)* لتثبيت المهارة بشكل دائم في Antigravity / DoThat:
```bash
./install.sh
```

### 2. أوامر الاستخدام

#### أ) الاكتشاف التلقائي لكل الكاميرات وأجهزة NVR (المحلية + شبكات MikroTik)
```bash
python3 scripts/hikvision_cams.py discover

# أو تحديد شبكات معينة مع عرض نوع وموديل كل جهاز
python3 scripts/hikvision_cams.py discover --subnets 192.168.50,192.168.60,172.16.0 --identify
```

#### ب) عرض جميع القنوات المربوطة على NVR
```bash
python3 scripts/hikvision_cams.py channels --nvr 192.168.50.2
```

#### ج) التقاط صورة حية (Snapshot) من كاميرا واحدة أو قناة NVR
```bash
# من كاميرا مباشرة
python3 scripts/hikvision_cams.py snap --ip 192.168.50.10 --ch 101

# من قناة NVR عبر البروكسي (تلقائياً)
python3 scripts/hikvision_cams.py snap --ip 192.168.60.249 --ch 101
```

#### د) التقاط صور حية من عدة قنوات أو جميع قنوات NVR دفعة واحدة
```bash
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.60.249 --channels 1,2,3
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.50.2 --all
```

#### هـ) فتح البث المباشر في VLC
```bash
python3 scripts/hikvision_cams.py vlc --ip 192.168.50.10 --ch 101
```

#### و) تشغيل السيرفر المحلي للعرض الخفيف (قائمة الشبكات + قائمة الكاميرات)
```bash
# اكتشاف تلقائي كامل للشبكة المحلية وشبكات MikroTik
python3 scripts/live_server.py --port 8765

# أو تحديد شبكات معينة لتسريع التحميل عبر --subnets (أو HIK_SUBNETS في .env)
python3 scripts/live_server.py --port 8765 --subnets 192.168.50,192.168.60,172.16.0
```
ثم افتح المتصفح على: `http://127.0.0.1:8765`
- تحتوي الصفحة على قائمتين جنباً إلى جنب: **Networks List** و**Cameras List**، مع تحديث تلقائي **`5s / 10s / 30s`** وعرض فردي (`1x`) أو شبكي (`2x2`).

### ملاحظات أمنية
- لا تحفظ كلمة المرور داخل `SKILL.md` أو الكود أبداً — استخدم `.env` (بصلاحية `600`) أو متغيرات البيئة `HIK_USER` / `HIK_PASS` أو الخيارين `--user` / `--pass`.
- ملفات `.env` و`snapshots/` مستثناة تلقائياً في `.gitignore`.
- عند ظهور خطأ `HTTP 401` توقف فوراً وتأكد من كلمة المرور لتفادي القفل المؤقت في أجهزة Hikvision.
