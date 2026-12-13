# مهارة كاميرات Hikvision (اكتشاف + لقطات حية + بث مباشر)

مجلد مهارة متكامل ومستقل (**بدون أي مكتبات Python خارجية**) لاكتشاف كاميرات وأجهزة NVR من Hikvision عبر الشبكة المحلية وشبكات راوتر MikroTik الفرعية، وسحب لقطات حية (Snapshots) أو فتح البث المباشر في VLC.

---

## محتويات المجلد

| الملف | الوظيفة |
|---|---|
| `SKILL.md` | ملف تعريف المهارة والتعليمات الكاملة للوكيل الذكي (Antigravity / DoThat) |
| `scripts/hikvision_cams.py` | الأداة التنفيذية (Python 3 stdlib + `curl`) للاكتشاف وسحب اللقطات والبث |
| `scripts/live_server.py` | سيرفر محلي خفيف (`127.0.0.1:8765`) بدون `ffmpeg` لعرض صور الكاميرات الحية بتحديث تلقائي (`5s / 10s / 30s`) |
| `web/index.html` | واجهة العرض بقائمتين: **قائمة الشبكات (`Networks List`)** + **قائمة الكاميرات (`Cameras List`)** مع تحديث تلقائي `5s / 10s / 30s` وعرض فردي أو شبكي 2×2 |
| `.env.example` | قالب بيانات الدخول (يُنسخ إلى `.env` لعدم حفظ كلمات المرور داخل الكود) |
| `install.sh` | سكربت تثبيت تلقائي للمهارة في `~/.gemini/config/skills/hikvision-cams` وربط أمر `hikvision-cams` |
| `README.md` | دليل الإعداد والاستخدام |

---

## 1. الإعداد السريع (مرة واحدة)

```bash
cd ~/Desktop/hikvision-cams-skill
chmod +x install.sh scripts/hikvision_cams.py
cp .env.example .env
chmod 600 .env
```

ثم افتح ملف `.env` وضع بيانات الدخول الخاصة بك:
```env
HIK_USER=admin
HIK_PASS=كلمة_المرور_هنا
```

*(اختياري)* لتثبيت المهارة بشكل دائم في Antigravity / DoThat:
```bash
./install.sh
```

---

## 2. أوامر الاستخدام

### أ) اكتشاف كل الكاميرات وأجهزة NVR (المحلية + شبكات MikroTik الفرعية)
```bash
python3 scripts/hikvision_cams.py discover
```
أو تحديد شبكات معينة مع عرض نوع وموديل كل جهاز:
```bash
python3 scripts/hikvision_cams.py discover --subnets 192.168.50,192.168.60,172.16.0 --identify
```

### ب) عرض جميع الكاميرات والقنوات المربوطة على NVR
```bash
python3 scripts/hikvision_cams.py channels --nvr 192.168.50.2
python3 scripts/hikvision_cams.py channels --nvr 192.168.60.249
python3 scripts/hikvision_cams.py channels --nvr 172.16.0.50
```

### ج) التقاط صورة حية (Snapshot) من كاميرا واحدة أو قناة NVR
```bash
# من كاميرا مباشرة
python3 scripts/hikvision_cams.py snap --ip 192.168.50.10 --ch 101

# من قناة NVR عبر البروكسي (تلقائياً)
python3 scripts/hikvision_cams.py snap --ip 192.168.60.249 --ch 101
```

### د) التقاط صور حية من عدة قنوات أو جميع قنوات NVR دفعة واحدة
```bash
# قنوات محددة
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.60.249 --channels 1,2,3

# كل القنوات
python3 scripts/hikvision_cams.py snap-nvr --nvr 192.168.50.2 --all
```

### هـ) فتح البث المباشر في VLC
```bash
python3 scripts/hikvision_cams.py vlc --ip 192.168.50.10 --ch 101
```

### و) تشغيل السيرفر المحلي للعرض الخفيف (قائمة الشبكات + قائمة الكاميرات)
```bash
# اكتشاف تلقائي كامل للشبكة المحلية وشبكات MikroTik
python3 scripts/live_server.py --port 8765

# أو تحديد شبكات معينة لتسريع التحميل عبر --subnets (أو HIK_SUBNETS في .env)
python3 scripts/live_server.py --port 8765 --subnets 192.168.50,192.168.60,172.16.0
```
ثم افتح المتصفح على: `http://127.0.0.1:8765`
- تحتوي الصفحة على قائمتين جنباً إلى جنب: **Networks List** (قائمة الشبكات) و**Cameras List** (قائمة الكاميرات).
- يعمل بصور JPEG مباشرة (بدون `ffmpeg` وباستهلاك شبه معدوم للمعالج) مع اختيار سرعة التحديث: **5 ثوانٍ / 10 ثوانٍ / 30 ثانية**، بالإضافة إلى العرض الفردي (`1x`) والشبكي (`2x2`).

---

## ملاحظات أمنية
- لا تحفظ كلمة المرور داخل `SKILL.md` أو `hikvision_cams.py` أبداً — استخدم `.env` (بصلاحية `600`) أو متغيرات البيئة `HIK_USER` و`HIK_PASS` أو الخيارين `--user` و`--pass`.
- عند ظهور خطأ `HTTP 401` توقف فوراً وتأكد من كلمة المرور لتفادي قفل الحساب المؤقت في أجهزة Hikvision.
