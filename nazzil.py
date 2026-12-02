#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
نزّل (Nazzil) — أداة تنزيل المقاطع على الآيفون
================================================
يشتغل داخل تطبيق a-Shell (مجاني) ويستخدم yt-dlp للتنزيل من يوتيوب
وتيك توك وإنستغرام وفيسبوك وX وسناب شات وأكثر من ألف موقع.

الأوامر (تنكتب داخل a-Shell):
  python3 nazzil.py --setup      تجهيز أول مرة: يثبّت أدوات التنزيل وينشئ المجلدات
  python3 nazzil.py "الرابط"      ينزّل المقطع (اختصار «نزّل» يشغّل هذا الأمر)
  python3 nazzil.py --check      يفحص هل كلشي جاهز
  python3 nazzil.py --update     يحدّث السكربت من GitHub وأدوات التنزيل
  python3 nazzil.py --save       يحفظ آخر مقطع نزل بالصور مرة ثانية
  python3 nazzil.py --save --view   يفتح آخر مقطع بمعاينة a-Shell وتحفظه من زر المشاركة

التثبيت من GitHub (أمر واحد داخل a-Shell):
  curl -L https://raw.githubusercontent.com/ahmedhasson12/nazil/main/nazzil.py -o ~/Documents/nazzil.py

المشروع: https://github.com/ahmedhasson12/nazil

المقاطع الجاهزة تنحط بمجلد a-Shell/nazzil، والسكربت يفتحها بمعاينة a-Shell
(أمر view) وتحفظها من زر المشاركة ← «حفظ الفيديو». وضع "shortcut" البديل يفتح
اختصار «حفظ المقطع» ويعطيه اسم الملف. الاختصار: «إحضار ملف من مجلد» (nazzil، المسار = مدخل الاختصار)
← «تعيين الاسم» ← «حفظ في ألبوم الصور».
ملاحظة iOS 27.2: «إحضار محتويات المجلد» على مجلد a-Shell يوگف الاختصار بخطأ عام
(«حدثت مشكلة في تشغيل الاختصار»)، أما جلب الملف باسمه من المجلد يشتغل.
"""

import os
import re
import sys
import json
import time
import shutil
import subprocess
import urllib.parse
import site
import importlib
import importlib.util

VERSION = "1.7"

# ───────────── إعدادات تكدر تغيّرها ─────────────
# كيف ينحفظ المقطع بالصور:
#   "shortcut": يفتح اختصار «حفظ المقطع» ويحفظ تلقائياً (الافتراضي).
#   "view": يفتح المقطع بمعاينة a-Shell، وتضغط زر المشاركة ← «حفظ الفيديو».
#           لمرة وحدة: python3 nazzil.py --save --view
# ملاحظة 1.7: فشل الحفظ بمقاطع فيسبوك كان من الترميز (AV1/VP9 ما تقبله الصور)،
# مو من الاختصار. هسة السكربت يختار H.264 أولاً.
SAVE_MODE = "shortcut"
SAVE_SHORTCUT_NAME = "حفظ المقطع"  # لازم يطابق اسم الاختصار الثاني حرفياً
MAX_HEIGHT = 1080                  # أعلى دقة. خلّيها 720 إذا تريد ملفات أصغر
MAX_ITEMS = 10                     # أقصى عدد مقاطع من منشور أو قائمة وحدة
PACKAGES = ["yt-dlp", "yt-dlp-ejs", "yt-dlp-apple-webkit-jsi"]
# من وين ياخذ --update النسخة الجديدة من السكربت (أول رابط يشتغل)
SCRIPT_URLS = [
    "https://raw.githubusercontent.com/ahmedhasson12/nazil/main/nazzil.py",
    "https://ahmedhasson12.github.io/nazil/nazzil.py",
]

# ───────────── المسارات ─────────────
DOCS = os.path.expanduser("~/Documents")
OUT_DIR = os.path.join(DOCS, "nazzil")            # الجاهز للصور (لا تحذف المجلد نفسه)
OTHER_DIR = os.path.join(DOCS, "nazzil_other")    # ملفات ما تقبلها الصور (صوت، webm...)
WORK_DIR = os.path.join(DOCS, ".nazzil_work")     # مؤقت أثناء التنزيل
STATE_FILE = os.path.join(DOCS, ".nazzil_state.json")
SAFARI_COOKIES = os.path.expanduser("~/Library/Cookies/Cookies.binarycookies")

DAY = 24 * 60 * 60
PHOTOS_EXT = {"mp4", "mov", "m4v", "jpg", "jpeg", "png", "heic", "gif"}
URL_RE = re.compile(r"https?://[^\s\"'<>«»“”‘’]+", re.IGNORECASE)
BARE_URL_RE = re.compile(r"\b((?:www\.|m\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+/[^\s\"'<>«»“”‘’]+)", re.IGNORECASE)
URL_TRAIL = ".,،؛;:!?)]}>»\"'“”‘’"
# ملفات نص منزّلة أو وسطية (قبل الدمج) — ما ننقلها للصور
PARTIAL_RE = re.compile(r"(\.part(-Frag\d+)?|\.ytdl|\.tmp)$|\.temp\.\w+$|\.f[^.]+\.\w+$", re.IGNORECASE)
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


# ───────────── أدوات صغيرة ─────────────
def say(msg=""):
    print(msg, flush=True)


def line():
    say("─" * 28)


def human_size(path):
    try:
        size = float(os.path.getsize(path))
    except OSError:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_state(**values):
    state = load_state()
    state.update(values)
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def empty_dir(path):
    """يفرّغ المجلد بدون ما يحذفه (اختصار «حفظ المقطع» مربوط بالمجلد نفسه)."""
    os.makedirs(path, exist_ok=True)
    for name in os.listdir(path):
        target = os.path.join(path, name)
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                shutil.rmtree(target)
            else:
                os.remove(target)
        except OSError:
            pass


def unique_path(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{base}_{n}{ext}"):
        n += 1
    return f"{base}_{n}{ext}"


def decode_from_shortcut(text):
    """اختصار «نزّل» يرمّز الرابط (ترميز الرابط) حتى ما تخربه & و? بأمر a-Shell.
    ترميز الاختصارات يخلّي : و/ مثل ما هي ويرمّز ? و= و&، فنفك الترميز مرة وحدة
    إذا علامة ? نفسها مرمّزة (%3F) وماكو ? عادية."""
    low = text.lower()
    fully_encoded = "://" not in text and "%3a%2f%2f" in low
    query_encoded = "?" not in text and "%3f" in low
    return urllib.parse.unquote(text) if (fully_encoded or query_encoded) else text


def extract_url(text):
    """يطلّع أول رابط من أي نص (تيك توك مثلاً يرسل جملة ووياها الرابط)."""
    text = decode_from_shortcut((text or "").strip())
    m = URL_RE.search(text)
    if m:
        return m.group(0).rstrip(URL_TRAIL)
    m = BARE_URL_RE.search(text)
    if m:
        return "https://" + m.group(1).rstrip(URL_TRAIL)
    return None


def installed_version(pkg):
    """نسخة الحزمة من مجلد dist-info بدون ما نستوردها.
    (pip الجديد يمنع أي استيراد بعد ما يثبّت بنفس التشغيل، فنقرا الملفات بس)"""
    want = re.sub(r"[-_.]+", "_", pkg).lower()
    for base in list(sys.path):
        try:
            names = os.listdir(base or ".")
        except OSError:
            continue
        for n in names:
            if not n.endswith(".dist-info"):
                continue
            name, _, ver = n[:-len(".dist-info")].rpartition("-")
            if re.sub(r"[-_.]+", "_", name).lower() == want:
                return ver
    return None


def ffmpeg_works():
    try:
        r = subprocess.run(["ffmpeg", "-version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.returncode == 0
    except Exception:
        return False


# ───────────── تثبيت وتحديث الأدوات ─────────────
def refresh_paths():
    """بعد ما pip يثبّت بمجلد المستخدم، نضيف المجلد لمسارات Python (بدون أي استيراد)."""
    try:
        user_site = site.getusersitepackages()
        if user_site and os.path.isdir(user_site) and user_site not in sys.path:
            sys.path.append(user_site)
    except Exception:
        pass
    try:
        importlib.invalidate_caches()
    except Exception:
        pass


def pip_install(packages, quiet=True):
    args = ["install", "--upgrade", "--disable-pip-version-check", "--no-input"]
    if quiet:
        args.append("-q")
    args += list(packages)
    rc = None
    try:
        from pip._internal.cli.main import main as pip_main
    except Exception:
        pip_main = None
    if pip_main is not None:
        try:
            rc = pip_main(args)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        except Exception as e:
            say(f"⚠️ pip: {e}")
            rc = None
    if rc is None:  # احتياط: أمر pip تبع a-Shell
        try:
            rc = os.system("pip " + " ".join(args))
        except Exception:
            rc = 1
    refresh_paths()
    return rc == 0


def update_tools(reason=""):
    say("⏳ تحديث أدوات التنزيل" + (f" ({reason})" if reason else "") + "...")
    save_state(last_update_try=time.time())
    ok = pip_install(PACKAGES, quiet=True)
    if ok:
        save_state(last_update=time.time())
        say("✅ تم التحديث.")
    else:
        say("⚠️ ما گدرت أحدّث هسه (يمكن الإنترنت). أكمّل بالنسخة الموجودة.")
    return ok


def fetch(url, timeout=30):
    """ينزّل رابط بـ Python. إذا شهادات SSL ناقصة يجرّب certifi."""
    import ssl
    import urllib.request
    contexts = [None]
    for mod in ("certifi", "pip._vendor.certifi"):
        try:
            where = __import__(mod, fromlist=["where"]).where
            contexts.append(ssl.create_default_context(cafile=where()))
        except Exception:
            pass
    last = None
    for ctx in contexts:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "nazzil/" + VERSION, "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read()
        except Exception as e:
            last = e
    raise last


def self_update():
    """يجيب آخر نسخة من السكربت من GitHub ويبدّلها إذا تغيّرت."""
    say("⏳ أشيك على نسخة جديدة من السكربت...")
    path = os.path.abspath(__file__)
    last = None
    for url in SCRIPT_URLS:
        try:
            # رقم بآخر الرابط حتى GitHub ما يرجّع نسخة قديمة محفوظة عنده
            data = fetch(url + ("&" if "?" in url else "?") + "t=" + str(int(time.time())))
            text = data.decode("utf-8")
            compile(text, "nazzil.py", "exec")  # نتأكد إن الملف سليم قبل ما نبدّل
            m = re.search(r'^VERSION = "([^"]+)"', text, re.M)
            if not m:
                raise ValueError("الملف مو سكربت نزّل")
        except Exception as e:
            last = e
            continue
        try:
            with open(path, "rb") as f:
                same = f.read() == data
        except OSError:
            same = False
        if same:
            say(f"✅ السكربت أحدث نسخة ({VERSION}).")
            return True
        tmp = path + ".new"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        say(f"✅ تحدّث السكربت من {VERSION} إلى {m.group(1)}.")
        return True
    say(f"⚠️ ما گدرت أجيب السكربت من GitHub: {last}")
    return False


def ytdlp_installed():
    try:
        return importlib.util.find_spec("yt_dlp") is not None
    except Exception:
        return False


def prepare_tools():
    """يرجّع yt_dlp إذا مثبّت، أو None.
    ما نشغّل pip قبل التنزيل: pip الجديد يمنع الاستيراد بعده بنفس التشغيل.
    التحديث يصير بعد الأخطاء، أو بأمر --update."""
    if not ytdlp_installed():
        say("⚙️ أدوات التنزيل مو مثبّتة. أثبّتها هسه (دقيقة تقريباً)...")
        if update_tools("تثبيت"):
            say("✅ تثبتت. شارك المقطع مرة ثانية.")
        else:
            say("❌ ما گدرت أثبّتها. اكتب: python3 ~/Documents/nazzil.py --setup")
        return None
    try:
        import yt_dlp
        return yt_dlp
    except Exception as e:
        say("❌ أدوات التنزيل ما تشتغل. اكتب: python3 ~/Documents/nazzil.py --setup")
        say(str(e)[:200])
        return None


def detect_merge(yt_dlp):
    """هل ffmpeg يشتغل؟ (يوتيوب يحتاجه للدمج فوق 360p)."""
    try:
        from yt_dlp.postprocessor.ffmpeg import FFmpegMergerPP
        with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
            pp = FFmpegMergerPP(ydl)
            if not pp.available:
                return False
            return bool(pp.can_merge()) if hasattr(pp, "can_merge") else True
    except Exception:
        return False


# ───────────── التنزيل ─────────────
# صيغ يشغّلها الآيفون وتقبلها الصور: H.264 أولاً، بعدها HEVC، بعدها mp4 ترميزه مو معروف
# (روابط فيسبوك sd/hd عادةً H.264 بس yt-dlp ما يعرف ترميزها)، وAV1/VP9 آخر شي.
H264 = "'^(avc|h264)'"
HEVC = "'^(hvc|hev|h265|bytevc1)'"
NOT_APPLE = "'^(av01|av1|vp0?9|vp8|bytevc2)'"
APPLE_MERGE = "/".join([
    f"bv*[vcodec~={H264}]+ba[acodec^=mp4a]",
    f"bv*[vcodec~={H264}]+ba",
    f"b[vcodec~={H264}]",
    f"bv*[vcodec~={HEVC}]+ba[acodec^=mp4a]",
    f"bv*[vcodec~={HEVC}]+ba",
    f"b[vcodec~={HEVC}]",
    f"b[vcodec!~=?{NOT_APPLE}]",
    "bv*+ba",
    "b",
])
APPLE_SINGLE = "/".join([
    f"b[vcodec~={H264}]",
    f"b[vcodec~={HEVC}]",
    f"b[vcodec!~=?{NOT_APPLE}]",
    "b",
])


def build_opts(merge, relaxed=False, cookies=False):
    if merge:
        fmt = "bv*+ba/b/bv*" if relaxed else APPLE_MERGE
    else:
        fmt = "b/bv*" if relaxed else APPLE_SINGLE
    # H.264 + AAC داخل MP4 أولاً (هذا اللي تقبله الصور)، لحد MAX_HEIGHT
    sort = [f"res:{MAX_HEIGHT}"] if relaxed else ["+codec:avc:m4a", f"res:{MAX_HEIGHT}", "ext:mp4:m4a"]
    opts = {
        "format": fmt,
        "format_sort": sort,
        "outtmpl": os.path.join(WORK_DIR, "%(id).60B.%(ext)s"),
        "restrictfilenames": True,
        "noplaylist": True,
        "playlistend": MAX_ITEMS,
        "overwrites": True,
        "continuedl": False,
        "retries": 5,
        "fragment_retries": 5,
        "extractor_retries": 3,
        "socket_timeout": 30,
        "concurrent_fragment_downloads": 4,
        "merge_output_format": "mp4",
    }
    if merge:
        opts["postprocessors"] = [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]
    if cookies:
        # كوكيز a-Shell نفسه (بعد تسجيل الدخول بأمر internalbrowser)
        opts["cookiesfrombrowser"] = ("safari",)
    return opts


def attempt(yt_dlp, url, merge, relaxed=False, cookies=False):
    """محاولة تنزيل وحدة. ترجّع نص الخطأ أو None."""
    empty_dir(WORK_DIR)
    try:
        with yt_dlp.YoutubeDL(build_opts(merge, relaxed, cookies)) as ydl:
            ydl.download([url])
        return None
    except KeyboardInterrupt:
        raise
    except Exception as e:  # DownloadError وغيرها
        return str(e) or type(e).__name__


_RUN = {"cleared": False}  # هل فرّغنا nazzil بهاي التشغيلة


def collect_outputs():
    """ينقل الملفات الكاملة من المؤقت: اللي تقبلها الصور لـ nazzil والباقي لـ nazzil_other.
    المقطع القديم بـ nazzil ينمسح بس لمن يوصل مقطع جديد (التنزيل الفاشل ما يمسح شي)."""
    ready, other = [], []
    if not os.path.isdir(WORK_DIR):
        return ready, other
    for name in sorted(os.listdir(WORK_DIR)):
        src = os.path.join(WORK_DIR, name)
        if name.startswith(".") or not os.path.isfile(src):
            continue
        if PARTIAL_RE.search(name) or os.path.getsize(src) == 0:
            continue
        ext = os.path.splitext(name)[1].lower().lstrip(".")
        to_photos = ext in PHOTOS_EXT
        if to_photos and not _RUN["cleared"]:
            empty_dir(OUT_DIR)
            _RUN["cleared"] = True
        dest_dir = OUT_DIR if to_photos else OTHER_DIR
        os.makedirs(dest_dir, exist_ok=True)
        dest = unique_path(os.path.join(dest_dir, name))
        shutil.move(src, dest)
        (ready if to_photos else other).append(dest)
    return ready, other


# (النوع، كلمات تدل عليه، الرسالة)
ERROR_RULES = [
    ("unsupported", ("unsupported url",),
     "❌ هذا الرابط مو مدعوم، أو مو رابط مقطع."),
    ("drm", ("drm",),
     "🔐 المقطع محمي (DRM) مثل نتفلكس وشاهد، وهذا ما ينزل."),
    ("bot", ("not a bot", "confirm you're not", "confirm you’re not"),
     "🤖 يوتيوب طلب تحقق إنك مو روبوت."),
    ("format", ("requested format", "no video formats", "format is not available"),
     "⚠️ ما لكيت صيغة فيديو مناسبة."),
    ("ffmpeg", ("ffmpeg", "postprocessing", "conversion failed"),
     "⚙️ صار خلل بدمج الصوت والصورة."),
    ("toomany", ("http error 429", "too many requests"),
     "⏱️ طلبات كثيرة على الموقع."),
    ("login", ("login", "log in", "logged", "sign in", "private", "cookies", "authentication",
               "rate-limit", "empty media response", "confirm your age", "age-restricted"),
     "🔒 المقطع خاص، أو المنصة طالبة تسجيل دخول."),
    ("gone", ("unavailable", "not available", "removed", "deleted", "http error 404",
              "does not exist", "no longer"),
     "🚫 المقطع محذوف أو مو متاح."),
    ("blocked", ("http error 403", "forbidden", "ip address is blocked"),
     "🚫 الموقع رفض الطلب."),
    ("network", ("timed out", "timeout", "connection", "network", "nodename", "name or service",
                 "temporary failure", "ssl", "unable to download webpage", "getaddrinfo",
                 "unreachable"),
     "📶 مشكلة بالإنترنت."),
]

HINTS = {
    "unsupported": ["تأكد إنه رابط المقطع نفسه، مو رابط الحساب أو الصفحة."],
    "bot": ["جرّب بعد شوية، أو بدّل بين الواي فاي وبيانات الموبايل."],
    "ffmpeg": ["افحص الأدوات: python3 nazzil.py --check"],
    "toomany": ["استنى كم دقيقة وجرّب مرة ثانية."],
    "blocked": ["جرّب بعد شوية، أو حدّث الأدوات: python3 nazzil.py --update"],
    "network": ["تأكد من الإنترنت وشارك المقطع مرة ثانية."],
    "other": ["جرّب مرة ثانية. إذا تكرر: python3 nazzil.py --update"],
}


# وين يسجّل دخول المستخدم حسب موقع الرابط (أمر internalbrowser بـ a-Shell)
LOGIN_SITES = [
    (("facebook.com", "fb.watch", "fb.com"), "https://m.facebook.com"),
    (("instagram.com", "instagr.am"), "https://www.instagram.com"),
    (("tiktok.com",), "https://www.tiktok.com"),
    (("x.com", "twitter.com"), "https://x.com"),
    (("youtube.com", "youtu.be"), "https://m.youtube.com"),
    (("snapchat.com",), "https://www.snapchat.com"),
    (("threads.net", "threads.com"), "https://www.threads.com"),
]


def login_site(url):
    host = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    for domains, site in LOGIN_SITES:
        if any(host == d or host.endswith("." + d) for d in domains):
            return site
    return "https://" + host if host else "https://www.instagram.com"


def login_hints(url, tried_cookies):
    cmd = "internalbrowser " + login_site(url)
    if tried_cookies:
        return [
            "🔑 جرّبت بتسجيل الدخول المحفوظ وهم ما نزل. يمكن المنشور خاص، أو بيه صور بس،",
            "أو تسجيل الدخول انتهى. سجّل مرة ثانية بهذا الأمر:",
            cmd,
        ]
    return [
        "🔑 الحل (مرة وحدة): اكتب بـ a-Shell هذا الأمر وسجّل دخول بحسابك:",
        cmd,
        "بعد ما تسجّل، سكّر a-Shell من مبدّل التطبيقات، وشارك المقطع مرة ثانية.",
    ]


def classify(err):
    low = ANSI_RE.sub("", err or "").lower()
    for kind, words, msg in ERROR_RULES:
        if any(w in low for w in words):
            return kind, msg
    return "other", "❌ صار خطأ بالتنزيل."


def short_error(err):
    if not err:
        return "(ماكو تفاصيل)"
    text = ANSI_RE.sub("", str(err)).strip()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return text[:300]
    pick = next((l for l in reversed(lines) if "ERROR" in l), lines[-1])
    return pick.replace("ERROR: ", "")[:300]


def save_url(name=None):
    """رابط تشغيل «حفظ المقطع»، ومعاه اسم الملف كمدخل للاختصار."""
    url = "shortcuts://run-shortcut?name=" + urllib.parse.quote(SAVE_SHORTCUT_NAME, safe="")
    if name:
        url += "&input=text&text=" + urllib.parse.quote(name, safe="")
    return url


def run_open(url):
    """يفتح رابط من داخل a-Shell. بنص واحد مثل SW-DLT (يشتغل ويا & بـ a-Shell)،
    والطرق الثانية بس إذا الأولى فشلت بخطأ، حتى ما ينفتح الاختصار مرتين."""
    for cmd in ("open " + url, ["open", url]):
        try:
            subprocess.run(cmd)
            return True
        except Exception:
            continue
    try:
        import webbrowser
        return bool(webbrowser.open(url))
    except Exception:
        return False


def open_save_shortcut(paths):
    """يفتح «حفظ المقطع» ويعطيه اسم أول ملف، والاختصار يجيبه بـ«إحضار ملف من مجلد»."""
    name = os.path.basename(paths[0]) if paths else None
    time.sleep(1.0)  # نطي الملفات ثانية تستقر قبل ما الاختصار يقراها
    opened = run_open(save_url(name))
    if not opened:
        say(f"⚠️ ما گدرت أفتح «{SAVE_SHORTCUT_NAME}». اكتب: python3 ~/Documents/nazzil.py --save")
    return opened


def show_for_saving(paths):
    """يفتح أول ملف بمعاينة a-Shell (أمر view). منها زر المشاركة ← «حفظ الفيديو».
    ما يمر على تطبيق الاختصارات، فخلل iOS 27.2 ما يأثر عليه."""
    path = paths[0]
    time.sleep(0.5)
    shown = False
    for cmd in ('view "' + path + '"', ["view", path]):
        try:
            subprocess.run(cmd)
            shown = True
            break
        except Exception:
            continue
    if shown:
        say("👆 بالمعاينة اضغط زر المشاركة، واختار «حفظ الفيديو» (أو «حفظ الصورة»).")
    else:
        say("⚠️ ما گدرت أفتح المقطع. تلكاه بتطبيق الملفات ← على الـ iPhone ← a-Shell ← nazzil")
    return shown


def deliver(paths):
    """يوصّل المقطع للمستخدم حتى يحفظه، حسب SAVE_MODE."""
    if SAVE_MODE == "shortcut":
        say(f"📲 أفتح «{SAVE_SHORTCUT_NAME}» حتى ينحفظ بالصور...")
        say("ℹ️ إذا طلع خطأ بالاختصارات، اكتب: python3 ~/Documents/nazzil.py --save --view")
        return open_save_shortcut(paths)
    say("📲 أفتح المقطع...")
    return show_for_saving(paths)


def photo_files():
    """ملفات مجلد nazzil اللي تنحفظ بالصور، بالترتيب."""
    if not os.path.isdir(OUT_DIR):
        return []
    names = [n for n in os.listdir(OUT_DIR)
             if not n.startswith(".") and os.path.isfile(os.path.join(OUT_DIR, n))
             and os.path.splitext(n)[1].lower().lstrip(".") in PHOTOS_EXT]
    return [os.path.join(OUT_DIR, n) for n in sorted(names)]


def save_again():
    files = photo_files()
    if not files:
        say("ℹ️ ماكو مقطع بمجلد nazzil. نزّل مقطع أول.")
        return 1
    say("📄 " + os.path.basename(files[0]))
    return 0 if deliver(files) else 1


def download(url):
    yt_dlp = prepare_tools()
    if yt_dlp is None:
        return 1
    for d in (OUT_DIR, OTHER_DIR, WORK_DIR):
        os.makedirs(d, exist_ok=True)
    _RUN["cleared"] = False
    merge = detect_merge(yt_dlp)

    say("🔗 " + url)
    if not merge:
        say("ℹ️ ffmpeg مو متاح، أنزّل أفضل صيغة جاهزة بدون دمج.")
    say("⏳ جاري التنزيل... خلّي a-Shell مفتوح لحد ما يخلص.")
    line()

    err = first_err = attempt(yt_dlp, url, merge)
    ready, other = collect_outputs()
    tried_cookies = False

    if err and not (ready or other):  # محاولة ثانية حسب نوع الخطأ
        kind = classify(err)[0]
        retry = None
        if kind == "format":
            say("🔁 أجرّب صيغة ثانية...")
            retry = dict(merge=merge, relaxed=True)
        elif kind == "ffmpeg" and merge:
            say("🔁 أجرّب بدون دمج...")
            retry = dict(merge=False, relaxed=True)
        elif kind == "login" and os.path.isfile(SAFARI_COOKIES):
            say("🔁 أجرّب بتسجيل الدخول المحفوظ...")
            retry = dict(merge=merge, cookies=True)
            tried_cookies = True
        if retry:
            err = attempt(yt_dlp, url, **retry)
            ready, other = collect_outputs()

    line()
    if ready:
        say(f"✅ تم التنزيل: {len(ready)} ملف")
        for p in ready:
            say(f"   • {os.path.basename(p)} ({human_size(p)})")
        if other:
            say(f"📁 و{len(other)} ملف صيغته ما تنحفظ بالصور، تلكاه بمجلد a-Shell/nazzil_other")
        if err:
            say("⚠️ بعض العناصر ما نزلت (يمكن خاصة أو محذوفة).")
        save_state(last_ok=time.time(), last_url=url)
        if len(ready) > 1:
            say("ℹ️ أفتحلك أول ملف. الباقي تلكاه بتطبيق الملفات ← a-Shell ← nazzil")
        deliver(ready)
        return 0

    if other:
        say("📁 نزل الملف، بس صيغته ما تنحفظ بالصور:")
        for p in other:
            say(f"   • {os.path.basename(p)} ({human_size(p)})")
        say("تلكاه بتطبيق الملفات ← على الآيفون ← a-Shell ← nazzil_other")
        return 0

    kind, msg = classify(first_err)  # السبب الأصلي، مو خطأ المحاولة الثانية
    say(msg)
    hints = login_hints(url, tried_cookies) if kind == "login" else HINTS.get(kind, [])
    for hint in hints:
        say(hint)
    state = load_state()
    now = time.time()
    if (kind in ("other", "unsupported", "format", "blocked")
            and now - state.get("last_update", 0) > DAY / 2
            and now - state.get("last_update_try", 0) > DAY / 24):
        if update_tools("يمكن الموقع تغيّر"):
            say("🔁 حدّثت الأدوات. شارك المقطع مرة ثانية.")
    say("")
    say("التفاصيل:")
    say(short_error(err))
    return 1


# ───────────── تجهيز وفحص ─────────────
def report_tools():
    """يطبع حالة الأدوات بدون ما يستورد شي (آمن حتى بعد pip)."""
    for d in (OUT_DIR, OTHER_DIR, WORK_DIR):
        os.makedirs(d, exist_ok=True)
    say("✅ مجلد المقاطع: a-Shell/nazzil")
    v = installed_version("yt-dlp")
    if not v:
        say("❌ yt-dlp مو مثبّت")
        return False
    say(f"✅ yt-dlp {v}")
    for pkg in PACKAGES[1:]:
        v = installed_version(pkg)
        say(f"✅ {pkg} {v}" if v else f"⚠️ {pkg} مو مثبّت (يوتيوب ممكن ما يشتغل زين)")
    if ffmpeg_works():
        say("✅ ffmpeg شغّال (دمج الصوت والصورة بجودة عالية)")
    else:
        say("⚠️ ffmpeg مو متاح: ينزل بأفضل صيغة جاهزة بدون دمج")
    last = load_state().get("last_update")
    if last:
        say("🕒 آخر تحديث للأدوات: " + time.strftime("%Y-%m-%d", time.localtime(last)))
    return True


def check():
    ok = report_tools()
    try:
        import yt_dlp
        say("✅ yt-dlp يشتغل" + (" ويدمج بـ ffmpeg" if detect_merge(yt_dlp) else ""))
    except Exception as e:
        say(f"❌ yt-dlp ما يشتغل: {str(e)[:200]}")
        ok = False
    return ok


def setup():
    say("⚙️ تجهيز «نزّل» لأول مرة...")
    line()
    for d in (OUT_DIR, OTHER_DIR, WORK_DIR):
        os.makedirs(d, exist_ok=True)
    say("⏳ تثبيت أدوات التنزيل (دقيقة أو دقيقتين)...")
    save_state(last_update_try=time.time())
    if pip_install(PACKAGES, quiet=False):
        save_state(last_update=time.time())
    line()
    if not report_tools():  # بدون استيراد yt_dlp بعد pip
        say("❌ التثبيت ما كمل. اكتب هذا الأمر، وبعدين أعد --setup:")
        say("pip install -U " + " ".join(PACKAGES))
        return 1
    line()
    say("🎉 كلشي جاهز!")
    say("الخطوة الجاية: سوّي اختصار «نزّل» من الدليل.")
    return 0


def print_usage():
    say("الاستخدام:")
    say('  python3 nazzil.py "الرابط"   تنزيل مقطع')
    say("  python3 nazzil.py --setup    تجهيز أول مرة")
    say("  python3 nazzil.py --check    فحص الأدوات")
    say("  python3 nazzil.py --update   تحديث السكربت والأدوات")
    say("  python3 nazzil.py --save     حفظ آخر مقطع بالصور مرة ثانية")
    say("  python3 nazzil.py --save --view   يفتح آخر مقطع وتحفظه من زر المشاركة")


def main(argv):
    global SAVE_MODE
    flags = {a.strip().lower() for a in argv if a.strip().startswith("--")}
    text = " ".join(a for a in argv if not a.strip().startswith("--")).strip()
    say(f"📥 نزّل {VERSION}")
    try:
        if "--setup" in flags:
            return setup()
        if "--check" in flags:
            return 0 if check() else 1
        if "--view" in flags:
            SAVE_MODE = "view"
        if "--save" in flags:
            return save_again()
        if "--update" in flags:
            script_ok = self_update()
            tools_ok = update_tools("يدوي")
            return 0 if (script_ok and tools_ok) else 1
        if not text:
            if argv:
                say("❌ ما وصلني رابط من الاختصار. انسخ رابط المقطع وجرّب مرة ثانية.")
                return 1
            say("ℹ️ ما وصلني رابط. انسخ رابط المقطع (نسخ الرابط) وشغّل «نزّل» مرة ثانية.")
            print_usage()
            return 0
        url = extract_url(text)
        if not url:
            say("❌ ما لكيت رابط بالنص اللي وصلني.")
            say("انسخ رابط المقطع (Copy Link) وجرّب مرة ثانية.")
            return 1
        return download(url)
    except KeyboardInterrupt:
        say("")
        say("⏹️ انلغى التنزيل.")
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
