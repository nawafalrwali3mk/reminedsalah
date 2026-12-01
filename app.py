"""تذكير الصلاة - reminedsalah
تطبيق كمبيوتر يعرض أوقات الصلاة، وينبّه قبل الأذان، ويقفل الشاشة وقت الصلاة،
ويسألك "صليت؟"، ويذكّرك بالأذكار كل فترة.
فيه: 5 ألوان، عربي / English، منع زر الويندوز و Alt+Tab أثناء القفل، واختصار سطح المكتب.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import messagebox, ttk

import prayertimes as pt
from data import ADHKAR, CITIES, CITY_EN, PRAYER_NAMES, PRAYER_NAMES_EN, PRAYERS

APP_NAME = "reminedsalah"
SETTINGS_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
SETTINGS_FILE = os.path.join(SETTINGS_DIR, "settings.json")
FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "Segoe UI"
S = 1.0  # تكبير الشاشة في ويندوز، يتحدد بعد تشغيل Tk

DEFAULTS = {
    "city": "الرياض",
    "custom_location": False,
    "lat": 24.7136,
    "lng": 46.6753,
    "method": "UmmAlQura",
    "asr_hanafi": False,
    "h12": True,
    "offsets": {k: 0 for k in pt.PRAYER_KEYS},
    "pre_alert_enabled": True,
    "pre_alert_minutes": 10,
    "lock_enabled": True,
    "lock_minutes": 10,
    "lock_delay_minutes": 0,
    "lock_prayers": {k: True for k in PRAYERS},
    "block_keys": True,
    "sound": True,
    "ask_prayed": True,
    "snooze_minutes": 5,
    "adhkar_enabled": True,
    "adhkar_interval_minutes": 90,
    "adhkar_seconds": 20,
    "start_with_windows": False,
    "theme": "green",
    "lang": "ar",
}

# ---------------------------------------------------------------- الألوان
# accent: لون الأزرار والتمييز، on_accent: لون النص فوقه، head: الهيدر وشاشة القفل
THEMES = {
    "green":  dict(ar="أخضر", en="Green", bg="#F6F3EA", card="#FFFFFF", fg="#1E2A24", muted="#6B7A72",
                   accent="#1B5E3B", on_accent="#FFFFFF", head="#1B5E3B", gold="#E8C15A", line="#E9E4D6"),
    "blue":   dict(ar="أزرق", en="Blue", bg="#F1F4F8", card="#FFFFFF", fg="#1B2533", muted="#6A7686",
                   accent="#1E3A5F", on_accent="#FFFFFF", head="#1E3A5F", gold="#E8C15A", line="#E1E7EF"),
    "purple": dict(ar="بنفسجي", en="Purple", bg="#F5F2F8", card="#FFFFFF", fg="#241B2E", muted="#7A6E86",
                   accent="#4A2C6B", on_accent="#FFFFFF", head="#4A2C6B", gold="#E8C15A", line="#E8E1EF"),
    "brown":  dict(ar="بني", en="Brown", bg="#F8F3EC", card="#FFFFFF", fg="#2B2017", muted="#7D6F62",
                   accent="#5C3A1E", on_accent="#FFFFFF", head="#5C3A1E", gold="#F0C36D", line="#EDE3D5"),
    "dark":   dict(ar="داكن", en="Dark", bg="#0f2a24", card="#173d35", fg="#f4f1e8", muted="#a9c2b8",
                   accent="#d4af37", on_accent="#0f2a24", head="#0b211c", gold="#d4af37", line="#21493f"),
}
C = dict(THEMES["green"])

# ---------------------------------------------------------------- النصوص
STR = {
    "ar": dict(
        app_title="تذكير الصلاة", custom_loc="موقع مخصص", next="الصلاة القادمة", prayed_mark="✓ صليت",
        settings="⚙ الإعدادات", exit="خروج", exit_q="متأكد تبي تقفل البرنامج؟ ما راح يذكّرك بالصلاة.",
        ok="تمام", pre_title="تنبيه قبل الأذان", pre_text="باقي {n} دقيقة على أذان {p}", pre_sub="الأذان الساعة {t}",
        adhan_title="أذان {p}", lock_soon="الجهاز بيتوقف بعد {n} دقيقة للصلاة", adhan_now="حان الآن وقت صلاة {p}",
        lock_title="حان وقت صلاة {p}", lock_sub="قم إلى صلاتك، الجهاز موقوف حتى ينتهي الوقت",
        prayed_title="صليت؟", prayed_q="صليت {p}؟", yes="إيه صليت ✓", remind="ذكّرني مرة ثانية",
        after="بعد", minute="دقيقة", dhikr="ذكر",
        settings_title="الإعدادات", tab_city="المدينة والحساب", city="المدينة",
        custom="استخدم إحداثيات مخصصة (لو مدينتك مو في القائمة)", lat="خط العرض", lng="خط الطول",
        method="طريقة الحساب", hanafi="العصر على المذهب الحنفي", h12="نظام 12 ساعة (ص / م)",
        offsets="تعديل يدوي بالدقائق (+ أو -):",
        tab_lock="الأذان والقفل", pre_en="نبّهني قبل الأذان", pre_min="كم دقيقة قبل الأذان؟", sound="صوت تنبيه",
        lock_en="أوقف الجهاز وقت الصلاة", lock_min="مدة الإيقاف (دقائق)", lock_delay="يبدأ الإيقاف بعد الأذان بـ (دقائق)",
        lock_which="الصلوات اللي يتوقف فيها الجهاز:", block_keys="امنع زر الويندوز و Alt+Tab أثناء الإيقاف",
        ask="اسألني \"صليت؟\" بعد الإيقاف", snooze="أعيد السؤال بعد (دقائق) افتراضيًا", test="جرّب الإيقاف (10 ثواني)",
        tab_adhkar="الأذكار", adhkar_en="ذكّرني بالأذكار", adhkar_int="كل كم دقيقة؟ (90 = ساعة ونص)",
        adhkar_sec="مدة ظهور الذكر (ثواني)", adhkar_now="اعرض ذكر الحين",
        tab_general="عام", theme="اللون", language="اللغة", startup="شغّل البرنامج تلقائيًا مع ويندوز",
        shortcut="🖥  إنشاء اختصار على سطح المكتب", shortcut_ok="تم إنشاء الاختصار ✓", shortcut_fail="تعذّر إنشاء الاختصار",
        save="حفظ", cancel="إلغاء", error="خطأ", bad_value="فيه قيمة غير صحيحة، تأكد من الأرقام.", am="ص", pm="م",
    ),
    "en": dict(
        app_title="Prayer Reminder", custom_loc="Custom location", next="Next prayer", prayed_mark="✓ Prayed",
        settings="⚙ Settings", exit="Exit", exit_q="Are you sure you want to close the app? It won't remind you to pray.",
        ok="OK", pre_title="Before the adhan", pre_text="{n} minutes until {p} adhan", pre_sub="Adhan at {t}",
        adhan_title="{p} adhan", lock_soon="The computer will pause in {n} minutes for prayer", adhan_now="It's time for {p} prayer",
        lock_title="It's time for {p} prayer", lock_sub="Go pray — the computer is paused until the time is up",
        prayed_title="Did you pray?", prayed_q="Did you pray {p}?", yes="Yes, I prayed ✓", remind="Remind me again",
        after="in", minute="min", dhikr="Dhikr",
        settings_title="Settings", tab_city="City & method", city="City",
        custom="Use custom coordinates (if your city isn't listed)", lat="Latitude", lng="Longitude",
        method="Calculation method", hanafi="Hanafi Asr", h12="12-hour clock (AM / PM)",
        offsets="Manual adjustment in minutes (+ or -):",
        tab_lock="Adhan & lock", pre_en="Alert me before the adhan", pre_min="Minutes before the adhan", sound="Alert sound",
        lock_en="Pause the computer at prayer time", lock_min="Pause length (minutes)", lock_delay="Start pause after adhan by (minutes)",
        lock_which="Prayers that pause the computer:", block_keys="Block the Windows key and Alt+Tab while paused",
        ask="Ask me \"Did you pray?\" after the pause", snooze="Default re-ask delay (minutes)", test="Test the pause (10 seconds)",
        tab_adhkar="Adhkar", adhkar_en="Remind me with adhkar", adhkar_int="Every how many minutes? (90 = 1.5 hours)",
        adhkar_sec="How long each dhikr shows (seconds)", adhkar_now="Show a dhikr now",
        tab_general="General", theme="Color", language="Language", startup="Start automatically with Windows",
        shortcut="🖥  Create desktop shortcut", shortcut_ok="Shortcut created ✓", shortcut_fail="Couldn't create the shortcut",
        save="Save", cancel="Cancel", error="Error", bad_value="One of the values is invalid, check the numbers.", am="AM", pm="PM",
    ),
}
LANG = "ar"
RTL = True
AYAH = "﴿ إِنَّ الصَّلَاةَ كَانَتْ عَلَى الْمُؤْمِنِينَ كِتَابًا مَّوْقُوتًا ﴾"


def apply_look(s):
    global C, LANG, RTL
    C = dict(THEMES.get(s.get("theme"), THEMES["green"]))
    LANG = s.get("lang") if s.get("lang") in STR else "ar"
    RTL = LANG == "ar"


def T(key, **kw):
    text = STR[LANG][key]
    return text.format(**kw) if kw else text


def PN(k):
    return (PRAYER_NAMES if RTL else PRAYER_NAMES_EN)[k]


def city_name(c):
    return c if RTL else CITY_EN.get(c, c)


def method_name(m):
    return pt.METHODS[m]["name" if RTL else "name_en"]


def SS():   # جهة بداية السطر
    return "right" if RTL else "left"


def SE():   # جهة نهاية السطر
    return "left" if RTL else "right"


def AN():
    return "e" if RTL else "w"


def fmt(minutes, h12):
    return pt.fmt(minutes, h12, T("am"), T("pm"))


# ---------------------------------------------------------------- الإعدادات
def load_settings():
    s = json.loads(json.dumps(DEFAULTS))
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        for k, v in saved.items():
            if isinstance(v, dict) and isinstance(s.get(k), dict):
                s[k].update(v)
            else:
                s[k] = v
    except (OSError, ValueError):
        pass
    return s


def save_settings(s):
    os.makedirs(SETTINGS_DIR, exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)


def launch_command():
    """(البرنامج، المعاملات) لتشغيل التطبيق بدون نافذة سوداء."""
    if FROZEN:
        return sys.executable, ""
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw
    return exe, f'"{os.path.abspath(__file__)}"'


def set_startup(enabled):
    """تشغيل البرنامج مع ويندوز (مفتاح Run للمستخدم الحالي فقط)."""
    try:
        import winreg
    except ImportError:
        return
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            exe, args = launch_command()
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{exe}" {args} --minimized'.replace("  ", " "))
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


def create_desktop_shortcut():
    exe, args = launch_command()
    icon = sys.executable if FROZEN else os.path.join(HERE, "icon.ico")
    q = lambda v: v.replace("'", "''")
    ps = ("$d=[Environment]::GetFolderPath('Desktop');"
          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'reminedsalah.lnk'));"
          f"$s.TargetPath='{q(exe)}';$s.Arguments='{q(args)}';$s.IconLocation='{q(icon)},0';"
          f"$s.WorkingDirectory='{q(HERE)}';$s.Save()")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, creationflags=0x08000000)  # بدون نافذة
        return r.returncode == 0
    except OSError:
        return False


def local_tz_hours():
    offset = time.localtime().tm_gmtoff
    return offset / 3600.0


def beep(kind="alert"):
    try:
        import winsound
        if kind == "adhan":
            for f in (660, 880, 990, 880, 660):
                winsound.Beep(f, 250)
        else:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
    except Exception:
        pass


def virtual_screen():
    """أبعاد كل الشاشات مع بعض (لو عندك أكثر من شاشة)."""
    try:
        u = ctypes.windll.user32
        return u.GetSystemMetrics(76), u.GetSystemMetrics(77), u.GetSystemMetrics(78), u.GetSystemMetrics(79)
    except Exception:
        return None


# ---------------------------------------------------------------- منع اختصارات الهروب
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KeyBlocker:
    """يمنع زر الويندوز و Alt+Tab و Alt+Esc و Alt+F4 و Ctrl+Esc أثناء القفل.
    Ctrl+Alt+Del ما ينمنع (حماية من ويندوز)، ومفتاح الطوارئ Ctrl+Shift+Alt+Q يشتغل."""
    VK_TAB, VK_ESC, VK_F4, VK_LWIN, VK_RWIN, VK_CTRL = 0x09, 0x1B, 0x73, 0x5B, 0x5C, 0x11

    def __init__(self):
        self.tid = None
        self.u = ctypes.WinDLL("user32", use_last_error=True)
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.u.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
        self.u.SetWindowsHookExW.restype = wt.HHOOK
        self.u.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
        self.u.CallNextHookEx.restype = LRESULT
        self.u.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
        self.u.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
        self.u.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
        self.u.GetAsyncKeyState.restype = ctypes.c_short
        self.k.GetModuleHandleW.restype = wt.HMODULE
        self._proc = HOOKPROC(self._cb)

    def _cb(self, n, wp, lp):
        if n == 0:
            kb = ctypes.cast(lp, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            vk, alt = kb.vkCode, kb.flags & 0x20
            ctrl = self.u.GetAsyncKeyState(self.VK_CTRL) & 0x8000
            if (vk in (self.VK_LWIN, self.VK_RWIN)
                    or (alt and vk in (self.VK_TAB, self.VK_ESC, self.VK_F4))
                    or (ctrl and vk == self.VK_ESC)):
                return 1
        return self.u.CallNextHookEx(None, n, wp, lp)

    def _run(self):
        self.tid = self.k.GetCurrentThreadId()
        hook = self.u.SetWindowsHookExW(13, self._proc, self.k.GetModuleHandleW(None), 0)
        msg = wt.MSG()
        while self.u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        if hook:
            self.u.UnhookWindowsHookEx(hook)

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        if self.tid:
            self.u.PostThreadMessageW(self.tid, 0x0012, 0, 0)  # WM_QUIT


# ---------------------------------------------------------------- رسمة المسجد
def draw_mosque(c, cx, cy, s, bg, fg="#FFFFFF", gold=None):
    """يرسم أيقونة المسجد (نفس شكل icon.svg) على Canvas."""
    gold = gold or C["gold"]
    P = lambda x, y: ((x - 256) * s + cx, (y - 256) * s + cy)

    def rect(x1, y1, x2, y2, col):
        c.create_rectangle(*P(x1, y1), *P(x2, y2), fill=col, outline=col)
    c.create_oval(*P(224, 100), *P(288, 164), fill=gold, outline=gold)
    c.create_oval(*P(242, 94), *P(298, 150), fill=bg, outline=bg)
    rect(110, 232, 142, 400, fg); c.create_polygon(*P(104, 236), *P(126, 182), *P(148, 236), fill=fg)
    rect(370, 232, 402, 400, fg); c.create_polygon(*P(364, 236), *P(386, 182), *P(408, 236), fill=fg)
    rect(253, 184, 259, 210, fg)
    c.create_polygon(*P(170, 304), *P(170, 262), *P(196, 224), *P(256, 204), *P(316, 224),
                     *P(342, 262), *P(342, 304), fill=fg, smooth=True)
    rect(158, 296, 354, 400, fg)
    rect(236, 368, 276, 400, bg)
    c.create_oval(*P(236, 344), *P(276, 384), fill=bg, outline=bg)


# ---------------------------------------------------------------- نوافذ مساعدة
def popup(root, title, text, seconds=None, sub=None):
    """نافذة صغيرة فوق كل البرامج في زاوية الشاشة."""
    w = tk.Toplevel(root)
    w.title(title)
    w.configure(bg=C["card"], padx=24, pady=18)
    w.attributes("-topmost", True)
    w.resizable(False, False)
    j = "right" if RTL else "left"
    tk.Label(w, text=title, font=(FONT, 15, "bold"), fg=C["accent"], bg=C["card"]).pack(anchor=AN())
    tk.Label(w, text=text, font=(FONT, 14), fg=C["fg"], bg=C["card"], wraplength=int(380 * S),
             justify=j).pack(anchor=AN(), pady=(8, 4))
    if sub:
        tk.Label(w, text=sub, font=(FONT, 10), fg=C["muted"], bg=C["card"]).pack(anchor=AN())
    tk.Button(w, text=T("ok"), font=(FONT, 11), command=w.destroy, bg=C["accent"], fg=C["on_accent"],
              relief="flat", padx=18).pack(anchor="w" if RTL else "e", pady=(10, 0))
    w.update_idletasks()
    sh = w.winfo_screenheight()
    w.geometry(f"+{40}+{sh - w.winfo_height() - 80}")
    if seconds:
        w.after(int(seconds * 1000), lambda: w.winfo_exists() and w.destroy())
    return w


class LockScreen:
    """شاشة تغطي الكمبيوتر وقت الصلاة. ما تنقفل إلا لما يخلص الوقت.
    للطوارئ فقط: Ctrl+Shift+Alt+Q يفتحها."""

    def __init__(self, app, prayer, minutes, on_done):
        self.app, self.on_done = app, on_done
        self.end = time.time() + minutes * 60
        bg = C["head"]
        self.w = w = tk.Toplevel(app.root)
        w.overrideredirect(True)
        w.configure(bg=bg, cursor="none")
        vs = virtual_screen()
        if vs:
            x, y, cw, ch = vs
        else:
            x, y, cw, ch = 0, 0, w.winfo_screenwidth(), w.winfo_screenheight()
        w.geometry(f"{cw}x{ch}+{x}+{y}")
        w.attributes("-topmost", True)
        w.protocol("WM_DELETE_WINDOW", lambda: None)
        for seq in ("<Alt-F4>", "<Escape>", "<Alt-Tab>", "<Control-w>"):
            w.bind(seq, lambda e: "break")
        w.bind("<Control-Shift-Alt-Q>", lambda e: self.finish())
        w.bind("<Control-Alt-Shift-KeyPress-Q>", lambda e: self.finish())

        self.blocker = None
        if app.s.get("block_keys", True):
            self.blocker = KeyBlocker()
            self.blocker.start()

        # المحتوى في وسط الشاشة الأساسية
        sw, sh = app.root.winfo_screenwidth(), app.root.winfo_screenheight()
        frame = tk.Frame(w, bg=bg)
        frame.place(x=-x + sw // 2, y=-y + sh // 2, anchor="center")
        cv = tk.Canvas(frame, width=int(180 * S), height=int(180 * S), bg=bg, highlightthickness=0)
        draw_mosque(cv, 90 * S, 90 * S, 0.38 * S, bg)
        cv.pack()
        tk.Label(frame, text=T("lock_title", p=PN(prayer)), font=(FONT, 40, "bold"), fg="#FFFFFF", bg=bg).pack(pady=10)
        tk.Label(frame, text=T("lock_sub"), font=(FONT, 18), fg="#D9E4DF", bg=bg).pack()
        self.count = tk.Label(frame, text="", font=(FONT, 56, "bold"), fg=C["gold"], bg=bg)
        self.count.pack(pady=30)
        tk.Label(frame, text=AYAH, font=(FONT, 18), fg="#FFFFFF", bg=bg).pack()
        self.tick()

    def tick(self):
        if not self.w.winfo_exists():
            return
        left = int(self.end - time.time())
        if left <= 0:
            self.finish()
            return
        m, s = divmod(left, 60)
        self.count.config(text=f"{m:02d}:{s:02d}")
        # نخليها دايم فوق ونرجع التركيز لها
        self.w.lift()
        self.w.attributes("-topmost", True)
        try:
            self.w.focus_force()
            self.w.grab_set_global()
        except tk.TclError:
            pass
        self.w.after(500, self.tick)

    def finish(self):
        if self.blocker:
            self.blocker.stop()
            self.blocker = None
        if self.w.winfo_exists():
            try:
                self.w.grab_release()
            except tk.TclError:
                pass
            self.w.destroy()
            self.on_done()


class PrayedDialog:
    """يسأل: صليت؟ وفيه زر "إيه صليت" وزر يعيد التذكير بعد مدة تحددها."""

    def __init__(self, app, prayer):
        self.app, self.prayer = app, prayer
        w = self.w = tk.Toplevel(app.root)
        w.title(T("prayed_title"))
        w.configure(bg=C["card"], padx=36, pady=28)
        w.attributes("-topmost", True)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.snooze)
        tk.Label(w, text=T("prayed_q", p=PN(prayer)), font=(FONT, 24, "bold"), fg=C["accent"], bg=C["card"]).pack(pady=(0, 18))
        tk.Button(w, text=T("yes"), font=(FONT, 16, "bold"), bg=C["accent"], fg=C["on_accent"], relief="flat",
                  padx=30, pady=8, command=self.yes).pack(fill="x")
        row = tk.Frame(w, bg=C["card"])
        row.pack(fill="x", pady=(16, 0))
        self.minutes = tk.IntVar(value=app.s["snooze_minutes"])
        tk.Button(row, text=T("remind"), font=(FONT, 12), bg=C["bg"], fg=C["fg"], relief="flat",
                  padx=12, command=self.snooze).pack(side=SE())
        tk.Label(row, text=T("after"), font=(FONT, 12), fg=C["muted"], bg=C["card"]).pack(side=SS())
        tk.Spinbox(row, from_=1, to=120, width=4, textvariable=self.minutes, font=(FONT, 12),
                   justify="center").pack(side=SS(), padx=6)
        tk.Label(row, text=T("minute"), font=(FONT, 12), fg=C["muted"], bg=C["card"]).pack(side=SS())
        w.update_idletasks()
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        w.geometry(f"+{(sw - w.winfo_width()) // 2}+{(sh - w.winfo_height()) // 2}")
        w.focus_force()

    def yes(self):
        self.app.mark_prayed(self.prayer)
        self.w.destroy()

    def snooze(self):
        try:
            m = max(1, int(self.minutes.get()))
        except (tk.TclError, ValueError):
            m = self.app.s["snooze_minutes"]
        self.w.destroy()
        self.app.root.after(m * 60 * 1000, lambda: self.app.ask_prayed(self.prayer))


# ---------------------------------------------------------------- نافذة الإعدادات
class SettingsWindow:
    def __init__(self, app):
        self.app = app
        s = app.s
        w = self.w = tk.Toplevel(app.root)
        w.title(T("settings_title"))
        w.configure(bg=C["bg"], padx=16, pady=12)
        w.resizable(False, False)
        w.transient(app.root)

        nb = ttk.Notebook(w)
        nb.pack(fill="both", expand=True)
        self.v = {}
        card, fg, muted = C["card"], C["fg"], C["muted"]

        def tab(name):
            f = tk.Frame(nb, bg=card, padx=18, pady=14)
            nb.add(f, text=name)
            return f

        def row(parent, label, widget_factory):
            r = tk.Frame(parent, bg=card)
            r.pack(fill="x", pady=5)
            tk.Label(r, text=label, font=(FONT, 11), fg=fg, bg=card).pack(side=SS())
            wid = widget_factory(r)
            wid.pack(side=SE())
            return wid

        def check(parent, key, label):
            var = tk.BooleanVar(value=s[key])
            self.v[key] = var
            tk.Checkbutton(parent, text=label, variable=var, font=(FONT, 11), fg=fg, bg=card,
                           selectcolor=C["bg"], activebackground=card, activeforeground=fg,
                           anchor=AN()).pack(fill="x", pady=3)
            return var

        def spin(parent, key, label, lo, hi):
            var = tk.IntVar(value=s[key])
            self.v[key] = var
            row(parent, label, lambda r: tk.Spinbox(r, from_=lo, to=hi, width=6, textvariable=var,
                                                     font=(FONT, 11), justify="center"))
            return var

        def keys_in_order(keys):
            return list(reversed(keys)) if RTL else list(keys)

        # --- المدينة والحساب
        t1 = tab(T("tab_city"))
        self.city_names = {city_name(c): c for c in CITIES}
        self.v["city"] = tk.StringVar(value=city_name(s["city"]))
        city_box = row(t1, T("city"), lambda r: ttk.Combobox(r, values=list(self.city_names), textvariable=self.v["city"],
                                                             state="readonly", width=22, font=(FONT, 11),
                                                             justify="right" if RTL else "left"))
        city_box.bind("<<ComboboxSelected>>", self.on_city)
        check(t1, "custom_location", T("custom"))
        self.v["lat"] = tk.StringVar(value=str(s["lat"]))
        self.v["lng"] = tk.StringVar(value=str(s["lng"]))
        row(t1, T("lat"), lambda r: tk.Entry(r, textvariable=self.v["lat"], width=12, font=(FONT, 11)))
        row(t1, T("lng"), lambda r: tk.Entry(r, textvariable=self.v["lng"], width=12, font=(FONT, 11)))
        self.method_names = {method_name(k): k for k in pt.METHODS}
        self.v["method"] = tk.StringVar(value=method_name(s["method"]))
        row(t1, T("method"), lambda r: ttk.Combobox(r, values=list(self.method_names), textvariable=self.v["method"],
                                                    state="readonly", width=28, font=(FONT, 10)))
        check(t1, "asr_hanafi", T("hanafi"))
        check(t1, "h12", T("h12"))
        tk.Label(t1, text=T("offsets"), font=(FONT, 10), fg=muted, bg=card).pack(anchor=AN(), pady=(10, 2))
        offs = tk.Frame(t1, bg=card)
        offs.pack(fill="x")
        self.off_vars = {}
        for k in keys_in_order(pt.PRAYER_KEYS):
            col = tk.Frame(offs, bg=card)
            col.pack(side="left", padx=4)
            tk.Label(col, text=PN(k), font=(FONT, 9), fg=fg, bg=card).pack()
            var = tk.IntVar(value=s["offsets"].get(k, 0))
            self.off_vars[k] = var
            tk.Spinbox(col, from_=-30, to=30, width=4, textvariable=var, justify="center").pack()

        # --- التنبيه والقفل
        t2 = tab(T("tab_lock"))
        check(t2, "pre_alert_enabled", T("pre_en"))
        spin(t2, "pre_alert_minutes", T("pre_min"), 1, 60)
        check(t2, "sound", T("sound"))
        ttk.Separator(t2).pack(fill="x", pady=8)
        check(t2, "lock_enabled", T("lock_en"))
        spin(t2, "lock_minutes", T("lock_min"), 1, 60)
        spin(t2, "lock_delay_minutes", T("lock_delay"), 0, 30)
        check(t2, "block_keys", T("block_keys"))
        tk.Label(t2, text=T("lock_which"), font=(FONT, 10), fg=muted, bg=card).pack(anchor=AN(), pady=(6, 0))
        self.lock_vars = {}
        lp = tk.Frame(t2, bg=card)
        lp.pack(fill="x")
        for k in keys_in_order(PRAYERS):
            var = tk.BooleanVar(value=s["lock_prayers"].get(k, True))
            self.lock_vars[k] = var
            tk.Checkbutton(lp, text=PN(k), variable=var, font=(FONT, 10), fg=fg, bg=card,
                           selectcolor=C["bg"], activebackground=card).pack(side="left", padx=2)
        ttk.Separator(t2).pack(fill="x", pady=8)
        check(t2, "ask_prayed", T("ask"))
        spin(t2, "snooze_minutes", T("snooze"), 1, 120)
        tk.Button(t2, text=T("test"), font=(FONT, 10), bg=C["bg"], fg=fg, relief="flat",
                  command=lambda: app.test_lock()).pack(anchor="w" if RTL else "e", pady=(8, 0))

        # --- الأذكار
        t3 = tab(T("tab_adhkar"))
        check(t3, "adhkar_enabled", T("adhkar_en"))
        spin(t3, "adhkar_interval_minutes", T("adhkar_int"), 5, 600)
        spin(t3, "adhkar_seconds", T("adhkar_sec"), 5, 300)
        tk.Button(t3, text=T("adhkar_now"), font=(FONT, 10), bg=C["bg"], fg=fg, relief="flat",
                  command=app.show_dhikr).pack(anchor="w" if RTL else "e", pady=(8, 0))

        # --- عام
        t4 = tab(T("tab_general"))
        self.theme_names = {th["ar" if RTL else "en"]: k for k, th in THEMES.items()}
        self.v["theme"] = tk.StringVar(value=THEMES.get(s["theme"], THEMES["green"])["ar" if RTL else "en"])
        row(t4, T("theme"), lambda r: ttk.Combobox(r, values=list(self.theme_names), textvariable=self.v["theme"],
                                                   state="readonly", width=14, font=(FONT, 11)))
        self.lang_names = {"العربية": "ar", "English": "en"}
        self.v["lang"] = tk.StringVar(value="العربية" if s["lang"] == "ar" else "English")
        row(t4, T("language"), lambda r: ttk.Combobox(r, values=list(self.lang_names), textvariable=self.v["lang"],
                                                      state="readonly", width=14, font=(FONT, 11)))
        ttk.Separator(t4).pack(fill="x", pady=8)
        check(t4, "start_with_windows", T("startup"))
        tk.Button(t4, text=T("shortcut"), font=(FONT, 10), bg=C["accent"], fg=C["on_accent"], relief="flat",
                  padx=12, pady=4, command=self.shortcut).pack(anchor=AN(), pady=(10, 0))
        self.shortcut_msg = tk.Label(t4, text="", font=(FONT, 9), fg=muted, bg=card)
        self.shortcut_msg.pack(anchor=AN())

        b = tk.Frame(w, bg=C["bg"])
        b.pack(fill="x", pady=(10, 0))
        tk.Button(b, text=T("save"), font=(FONT, 12, "bold"), bg=C["accent"], fg=C["on_accent"], relief="flat", padx=24,
                  command=self.save).pack(side=SS())
        tk.Button(b, text=T("cancel"), font=(FONT, 12), bg=card, fg=fg, relief="flat", padx=16,
                  command=w.destroy).pack(side=SS(), padx=8)

    def on_city(self, _=None):
        lat, lng, method = CITIES[self.city_names[self.v["city"].get()]]
        self.v["lat"].set(str(lat))
        self.v["lng"].set(str(lng))
        self.v["method"].set(method_name(method))
        self.v["custom_location"].set(False)

    def shortcut(self):
        self.shortcut_msg.config(text=T("shortcut_ok") if create_desktop_shortcut() else T("shortcut_fail"))

    def save(self):
        s = self.app.s
        try:
            lat, lng = float(self.v["lat"].get()), float(self.v["lng"].get())
            ints = {k: int(self.v[k].get()) for k in ("pre_alert_minutes", "lock_minutes", "lock_delay_minutes",
                                                     "snooze_minutes", "adhkar_interval_minutes", "adhkar_seconds")}
            offsets = {k: int(v.get()) for k, v in self.off_vars.items()}
        except (ValueError, tk.TclError):
            messagebox.showerror(T("error"), T("bad_value"), parent=self.w)
            return
        s.update(ints)
        s["city"] = self.city_names[self.v["city"].get()]
        s["lat"], s["lng"] = lat, lng
        s["method"] = self.method_names[self.v["method"].get()]
        s["offsets"] = offsets
        s["lock_prayers"] = {k: v.get() for k, v in self.lock_vars.items()}
        s["theme"] = self.theme_names[self.v["theme"].get()]
        s["lang"] = self.lang_names[self.v["lang"].get()]
        for k in ("custom_location", "asr_hanafi", "h12", "pre_alert_enabled", "sound", "lock_enabled",
                  "block_keys", "ask_prayed", "adhkar_enabled", "start_with_windows"):
            s[k] = bool(self.v[k].get())
        if not s["custom_location"] and s["city"] in CITIES:
            s["lat"], s["lng"] = CITIES[s["city"]][:2]
        save_settings(s)
        try:
            set_startup(s["start_with_windows"])
        except OSError:
            pass
        self.app.reschedule_adhkar()
        self.w.destroy()
        apply_look(s)
        self.app.build_ui()


# ---------------------------------------------------------------- التطبيق
class App:
    def __init__(self, minimized=False):
        global S
        self.s = load_settings()
        apply_look(self.s)
        self.root = root = tk.Tk()
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", root.iconify)  # الإغلاق يصغّر فقط عشان يبقى شغال
        try:  # أيقونة المسجد لكل النوافذ
            root.iconbitmap(default=sys.executable if FROZEN else os.path.join(HERE, "icon.ico"))
        except tk.TclError:
            pass
        S = root.winfo_fpixels("1i") / 96
        self.style = ttk.Style(root)
        self.style.theme_use("clam")

        self.fired = set()   # تنبيهات انعرضت اليوم
        self.prayed = set()  # صلوات اليوم اللي ضغطت عليها "إيه صليت"
        self.today = None
        self.lock = None
        self.adhkar_job = None

        self.build_ui()
        self.reschedule_adhkar()
        self.loop()
        if minimized:
            root.iconify()

    # ---- الواجهة (تنعاد لما يتغير اللون أو اللغة)
    def build_ui(self):
        root = self.root
        for ch in root.winfo_children():
            if not isinstance(ch, tk.Toplevel):
                ch.destroy()
        root.title(T("app_title"))
        root.configure(bg=C["bg"])
        st = self.style
        st.configure("TNotebook", background=C["bg"], borderwidth=0)
        st.configure("TNotebook.Tab", background=C["bg"], foreground=C["fg"], padding=(12, 5), font=(FONT, 10))
        st.map("TNotebook.Tab", background=[("selected", C["accent"])], foreground=[("selected", C["on_accent"])])
        st.map("TCombobox", fieldbackground=[("readonly", C["card"])], foreground=[("readonly", C["fg"])])

        W = int(400 * S)
        head = tk.Canvas(root, width=W, height=int(176 * S), bg=C["head"], highlightthickness=0)
        head.pack(fill="x")
        draw_mosque(head, W / 2, 56 * S, 0.16 * S, C["head"])
        head.create_text(W / 2, 116 * S, text=T("app_title"), font=(FONT, 19, "bold"), fill="#FFFFFF")
        self.sub_id = head.create_text(W / 2, 148 * S, text="", font=(FONT, 10), fill="#D9E4DF")
        gear = head.create_text(22 * S if RTL else W - 22 * S, 22 * S, text="⚙", font=(FONT, 17), fill="#FFFFFF")
        head.tag_bind(gear, "<Button-1>", lambda e: SettingsWindow(self))
        head.tag_bind(gear, "<Enter>", lambda e: head.config(cursor="hand2"))
        head.tag_bind(gear, "<Leave>", lambda e: head.config(cursor=""))
        self.head = head

        body = tk.Frame(root, bg=C["bg"], padx=16, pady=12)
        body.pack(fill="both")
        card = tk.Frame(body, bg=C["card"])
        card.pack(fill="x")
        tk.Frame(card, bg=C["gold"], height=4).pack(fill="x")
        tk.Label(card, text=T("next"), font=(FONT, 11), fg=C["muted"], bg=C["card"]).pack(pady=(10, 0))
        self.next_lbl = tk.Label(card, text="—", font=(FONT, 20, "bold"), fg=C["accent"], bg=C["card"])
        self.next_lbl.pack()
        self.count_lbl = tk.Label(card, text="--:--:--", font=(FONT, 28, "bold"), fg=C["fg"], bg=C["card"])
        self.count_lbl.pack(pady=(0, 12))

        self.rows = {}
        table = tk.Frame(body, bg=C["card"])
        table.pack(fill="x", pady=12)
        for i, k in enumerate(pt.PRAYER_KEYS):
            if i:
                tk.Frame(table, bg=C["line"], height=1).pack(fill="x")
            r = tk.Frame(table, bg=C["card"], padx=16, pady=8)
            r.pack(fill="x")
            name = tk.Label(r, text=PN(k), font=(FONT, 13), fg=C["fg"], bg=C["card"])
            name.pack(side=SS())
            tm = tk.Label(r, font=(FONT, 13, "bold"), fg=C["fg"], bg=C["card"])
            tm.pack(side=SE())
            mark = tk.Label(r, font=(FONT, 11), fg=C["accent"], bg=C["card"])
            mark.pack(side=SE(), padx=10)
            self.rows[k] = (r, name, tm, mark)

        btns = tk.Frame(body, bg=C["bg"])
        btns.pack(fill="x")
        tk.Button(btns, text=T("settings"), font=(FONT, 11), bg=C["accent"], fg=C["on_accent"], relief="flat", padx=14,
                  activebackground=C["accent"], activeforeground=C["on_accent"],
                  command=lambda: SettingsWindow(self)).pack(side=SS())
        tk.Button(btns, text=T("exit"), font=(FONT, 11), bg=C["bg"], fg=C["muted"], relief="flat",
                  command=self.quit).pack(side=SE())
        self.refresh()

    # ---- الحساب
    def compute_times(self, day):
        s = self.s
        lat, lng = (s["lat"], s["lng"])
        if not s["custom_location"] and s["city"] in CITIES:
            lat, lng = CITIES[s["city"]][:2]
        return pt.get_times(day, lat, lng, local_tz_hours(), s["method"], 2 if s["asr_hanafi"] else 1, s["offsets"])

    def refresh(self):
        today = date.today()
        if today != self.today:
            self.today = today
            self.fired.clear()
            self.prayed.clear()
        self.times = self.compute_times(today)
        self.tomorrow_fajr = self.compute_times(today + timedelta(days=1))["fajr"] + 1440
        # لو تغيّرت الأوقات (تعديل الدقائق، المدينة، ساعة الجهاز) وصارت صلاة في المستقبل،
        # نشيل علامة "صليت" والتنبيهات اللي انعرضت لها، عشان تنبّه وتقفل في وقتها الصحيح.
        now = datetime.now()
        now_min = now.hour * 60 + now.minute
        for k in PRAYERS:
            t = self.times[k]
            if t > now_min:
                self.prayed.discard(k)
                self.fired.discard((k, "adhan"))
            if now_min < t - self.s["pre_alert_minutes"]:
                self.fired.discard((k, "pre"))
        place = city_name(self.s["city"]) if not self.s["custom_location"] else T("custom_loc")
        self.head.itemconfig(self.sub_id, text=f"{place}  •  {today.strftime('%Y/%m/%d')}")
        for k, (r, name, tm, mark) in self.rows.items():
            tm.config(text=fmt(self.times[k], self.s["h12"]))
            mark.config(text=T("prayed_mark") if k in self.prayed else "")

    def next_prayer(self, now_min):
        for k in PRAYERS:
            if self.times[k] > now_min:
                return k, self.times[k]
        return "fajr", self.tomorrow_fajr

    # ---- الحلقة الرئيسية (كل ثانية)
    def loop(self):
        now = datetime.now()
        now_min = now.hour * 60 + now.minute
        if now.date() != self.today or now_min != getattr(self, "_last_min", None):
            self._last_min = now_min   # نعيد الحساب كل دقيقة (لو تغيّرت ساعة الجهاز)
            self.refresh()
        now_sec = now_min * 60 + now.second
        nk, nt = self.next_prayer(now_min + now.second / 60)
        left = max(0, nt * 60 - now_sec)
        h, rem = divmod(int(left), 3600)
        m, sec = divmod(rem, 60)
        self.next_lbl.config(text=PN(nk))
        self.count_lbl.config(text=f"{h:02d}:{m:02d}:{sec:02d}")
        for k, (r, name, tm, mark) in self.rows.items():
            active = k == nk and nt < 1440
            bg, fg = (C["accent"], C["on_accent"]) if active else (C["card"], C["fg"])
            for wdg in (r, name, tm, mark):
                wdg.config(bg=bg)
            name.config(fg=fg)
            tm.config(fg=C["gold"] if active and C["accent"] != C["gold"] else fg)
            mark.config(fg=fg if active else C["accent"])

        s = self.s
        for k in PRAYERS:
            t = self.times[k]
            # تنبيه قبل الأذان
            pre = t - s["pre_alert_minutes"]
            if s["pre_alert_enabled"] and pre <= now_min < t and (k, "pre") not in self.fired:
                self.fired.add((k, "pre"))
                if s["sound"]:
                    beep()
                popup(self.root, T("pre_title"), T("pre_text", n=t - now_min, p=PN(k)), seconds=60,
                      sub=T("pre_sub", t=fmt(t, s["h12"])))
            # الأذان (نسمح بدقيقتين تأخير لو الجهاز كان مشغول)
            if t <= now_min < t + 2 and (k, "adhan") not in self.fired:
                self.fired.add((k, "adhan"))
                self.on_adhan(k)
        self.root.after(1000, self.loop)

    def on_adhan(self, k):
        s = self.s
        if s["sound"]:
            beep("adhan")
        if s["lock_enabled"] and s["lock_prayers"].get(k, True):
            delay = s["lock_delay_minutes"]
            if delay:
                popup(self.root, T("adhan_title", p=PN(k)), T("lock_soon", n=delay), seconds=60)
            self.root.after(delay * 60 * 1000, lambda: self.start_lock(k, s["lock_minutes"]))
        else:
            popup(self.root, T("adhan_title", p=PN(k)), T("adhan_now", p=PN(k)), seconds=120)
            if s["ask_prayed"]:
                self.root.after(s["lock_minutes"] * 60 * 1000, lambda: self.ask_prayed(k))

    def start_lock(self, k, minutes):
        if self.lock and self.lock.w.winfo_exists():
            return
        self.lock = LockScreen(self, k, minutes, lambda: self.after_lock(k))

    def after_lock(self, k):
        self.lock = None
        if self.s["ask_prayed"]:
            self.ask_prayed(k)

    def test_lock(self):
        self.lock = LockScreen(self, "dhuhr", 10 / 60, lambda: setattr(self, "lock", None))

    def ask_prayed(self, k):
        if k in self.prayed:
            return
        PrayedDialog(self, k)

    def mark_prayed(self, k):
        self.prayed.add(k)
        self.refresh()

    # ---- الأذكار
    def reschedule_adhkar(self):
        if self.adhkar_job:
            self.root.after_cancel(self.adhkar_job)
            self.adhkar_job = None
        if self.s["adhkar_enabled"]:
            ms = max(1, int(self.s["adhkar_interval_minutes"])) * 60 * 1000
            self.adhkar_job = self.root.after(ms, self._adhkar_tick)

    def _adhkar_tick(self):
        if not (self.lock and self.lock.w.winfo_exists()):
            self.show_dhikr()
        self.reschedule_adhkar()

    def show_dhikr(self):
        popup(self.root, T("dhikr"), random.choice(ADHKAR), seconds=self.s["adhkar_seconds"])

    def quit(self):
        if messagebox.askyesno(T("exit"), T("exit_q"), parent=self.root):
            self.root.destroy()

    def run(self):
        self.root.mainloop()


def single_instance():
    """يمنع تشغيل نسختين من البرنامج."""
    try:
        ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\reminedsalah_mutex")
        return ctypes.windll.kernel32.GetLastError() != 183
    except Exception:
        return True


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    if not single_instance():
        sys.exit(0)
    App(minimized="--minimized" in sys.argv).run()
