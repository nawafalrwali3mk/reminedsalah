"""تذكير الصلاة - reminedsalah
تطبيق كمبيوتر يعرض أوقات الصلاة، وينبّه قبل الأذان، ويقفل الشاشة وقت الصلاة،
ويسألك "صليت؟"، ويذكّرك بالأذكار كل فترة.
"""
import ctypes
import json
import os
import random
import sys
import time
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import messagebox, ttk

import prayertimes as pt
from data import ADHKAR, CITIES, PRAYER_NAMES, PRAYERS

APP_NAME = "reminedsalah"
SETTINGS_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
SETTINGS_FILE = os.path.join(SETTINGS_DIR, "settings.json")

FONT = "Segoe UI"
BG = "#0f2a24"
CARD = "#173d35"
ACCENT = "#d4af37"
FG = "#f4f1e8"
MUTED = "#a9c2b8"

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
    "sound": True,
    "ask_prayed": True,
    "snooze_minutes": 5,
    "adhkar_enabled": True,
    "adhkar_interval_minutes": 90,
    "adhkar_seconds": 20,
    "start_with_windows": False,
}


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


def set_startup(enabled):
    """تشغيل البرنامج مع ويندوز (مفتاح Run للمستخدم الحالي فقط)."""
    try:
        import winreg
    except ImportError:
        return
    key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
        if enabled and getattr(sys, "frozen", False):
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, f'"{sys.executable}" --minimized')
        elif enabled:
            exe = sys.executable
            pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
            if os.path.exists(pyw):
                exe = pyw
            cmd = f'"{exe}" "{os.path.abspath(__file__)}" --minimized'
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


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


# ---------------------------------------------------------------- نوافذ مساعدة
def popup(root, title, text, seconds=None, sub=None):
    """نافذة صغيرة فوق كل البرامج في زاوية الشاشة."""
    w = tk.Toplevel(root)
    w.title(title)
    w.configure(bg=CARD, padx=24, pady=18)
    w.attributes("-topmost", True)
    w.resizable(False, False)
    tk.Label(w, text=title, font=(FONT, 15, "bold"), fg=ACCENT, bg=CARD).pack(anchor="e")
    tk.Label(w, text=text, font=(FONT, 14), fg=FG, bg=CARD, wraplength=380, justify="right").pack(anchor="e", pady=(8, 4))
    if sub:
        tk.Label(w, text=sub, font=(FONT, 10), fg=MUTED, bg=CARD).pack(anchor="e")
    tk.Button(w, text="تمام", font=(FONT, 11), command=w.destroy, bg=ACCENT, fg=BG, relief="flat", padx=18).pack(anchor="w", pady=(10, 0))
    w.update_idletasks()
    sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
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
        self.w = w = tk.Toplevel(app.root)
        w.overrideredirect(True)
        w.configure(bg=BG, cursor="none")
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

        # المحتوى في وسط الشاشة الأساسية
        sw, sh = app.root.winfo_screenwidth(), app.root.winfo_screenheight()
        frame = tk.Frame(w, bg=BG)
        frame.place(x=-x + sw // 2, y=-y + sh // 2, anchor="center")
        tk.Label(frame, text="ﷲ", font=(FONT, 60), fg=ACCENT, bg=BG).pack()
        tk.Label(frame, text=f"حان وقت صلاة {PRAYER_NAMES[prayer]}", font=(FONT, 40, "bold"), fg=FG, bg=BG).pack(pady=10)
        tk.Label(frame, text="قم إلى صلاتك، الجهاز موقوف حتى ينتهي الوقت", font=(FONT, 18), fg=MUTED, bg=BG).pack()
        self.count = tk.Label(frame, text="", font=(FONT, 56, "bold"), fg=ACCENT, bg=BG)
        self.count.pack(pady=30)
        tk.Label(frame, text="﴿ إِنَّ الصَّلَاةَ كَانَتْ عَلَى الْمُؤْمِنِينَ كِتَابًا مَّوْقُوتًا ﴾", font=(FONT, 18), fg=FG, bg=BG).pack()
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
        w.title("صليت؟")
        w.configure(bg=CARD, padx=36, pady=28)
        w.attributes("-topmost", True)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.snooze)
        tk.Label(w, text=f"صليت {PRAYER_NAMES[prayer]}؟", font=(FONT, 24, "bold"), fg=ACCENT, bg=CARD).pack(pady=(0, 18))
        tk.Button(w, text="إيه صليت ✓", font=(FONT, 16, "bold"), bg=ACCENT, fg=BG, relief="flat",
                  padx=30, pady=8, command=self.yes).pack(fill="x")
        row = tk.Frame(w, bg=CARD)
        row.pack(fill="x", pady=(16, 0))
        self.minutes = tk.IntVar(value=app.s["snooze_minutes"])
        tk.Button(row, text="ذكّرني مرة ثانية", font=(FONT, 12), bg=BG, fg=FG, relief="flat",
                  padx=12, command=self.snooze).pack(side="left")
        tk.Label(row, text="دقيقة", font=(FONT, 12), fg=MUTED, bg=CARD).pack(side="right")
        tk.Spinbox(row, from_=1, to=120, width=4, textvariable=self.minutes, font=(FONT, 12),
                   justify="center").pack(side="right", padx=6)
        tk.Label(row, text="بعد", font=(FONT, 12), fg=MUTED, bg=CARD).pack(side="right")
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
        w.title("الإعدادات")
        w.configure(bg=BG, padx=16, pady=12)
        w.resizable(False, False)
        w.transient(app.root)

        nb = ttk.Notebook(w)
        nb.pack(fill="both", expand=True)
        self.v = {}

        def tab(name):
            f = tk.Frame(nb, bg=CARD, padx=18, pady=14)
            nb.add(f, text=name)
            return f

        def row(parent, label, widget_factory):
            r = tk.Frame(parent, bg=CARD)
            r.pack(fill="x", pady=5)
            tk.Label(r, text=label, font=(FONT, 11), fg=FG, bg=CARD).pack(side="right")
            wid = widget_factory(r)
            wid.pack(side="left")
            return wid

        def check(parent, key, label, src=None, k2=None):
            var = tk.BooleanVar(value=(src or s)[k2 or key])
            self.v[key] = var
            tk.Checkbutton(parent, text=label, variable=var, font=(FONT, 11), fg=FG, bg=CARD,
                           selectcolor=BG, activebackground=CARD, activeforeground=FG,
                           anchor="e").pack(fill="x", pady=3)
            return var

        def spin(parent, key, label, lo, hi):
            var = tk.IntVar(value=s[key])
            self.v[key] = var
            row(parent, label, lambda r: tk.Spinbox(r, from_=lo, to=hi, width=6, textvariable=var,
                                                     font=(FONT, 11), justify="center"))
            return var

        # --- المدينة والحساب
        t1 = tab("المدينة والحساب")
        self.v["city"] = tk.StringVar(value=s["city"])
        city_box = row(t1, "المدينة", lambda r: ttk.Combobox(r, values=list(CITIES), textvariable=self.v["city"],
                                                             state="readonly", width=22, font=(FONT, 11), justify="right"))
        city_box.bind("<<ComboboxSelected>>", self.on_city)
        check(t1, "custom_location", "استخدم إحداثيات مخصصة (لو مدينتك مو في القائمة)")
        self.v["lat"] = tk.StringVar(value=str(s["lat"]))
        self.v["lng"] = tk.StringVar(value=str(s["lng"]))
        row(t1, "خط العرض", lambda r: tk.Entry(r, textvariable=self.v["lat"], width=12, font=(FONT, 11)))
        row(t1, "خط الطول", lambda r: tk.Entry(r, textvariable=self.v["lng"], width=12, font=(FONT, 11)))
        method_names = {v["name"]: k for k, v in pt.METHODS.items()}
        self.method_names = method_names
        self.v["method"] = tk.StringVar(value=pt.METHODS[s["method"]]["name"])
        row(t1, "طريقة الحساب", lambda r: ttk.Combobox(r, values=list(method_names), textvariable=self.v["method"],
                                                       state="readonly", width=28, font=(FONT, 10)))
        check(t1, "asr_hanafi", "العصر على المذهب الحنفي")
        check(t1, "h12", "نظام 12 ساعة (ص / م)")
        tk.Label(t1, text="تعديل يدوي بالدقائق (+ أو -):", font=(FONT, 10), fg=MUTED, bg=CARD).pack(anchor="e", pady=(10, 2))
        offs = tk.Frame(t1, bg=CARD)
        offs.pack(fill="x")
        self.off_vars = {}
        for k in reversed(pt.PRAYER_KEYS):
            col = tk.Frame(offs, bg=CARD)
            col.pack(side="left", padx=4)
            tk.Label(col, text=PRAYER_NAMES[k], font=(FONT, 9), fg=FG, bg=CARD).pack()
            var = tk.IntVar(value=s["offsets"].get(k, 0))
            self.off_vars[k] = var
            tk.Spinbox(col, from_=-30, to=30, width=4, textvariable=var, justify="center").pack()

        # --- التنبيه والقفل
        t2 = tab("الأذان والقفل")
        check(t2, "pre_alert_enabled", "نبّهني قبل الأذان")
        spin(t2, "pre_alert_minutes", "كم دقيقة قبل الأذان؟", 1, 60)
        check(t2, "sound", "صوت تنبيه")
        ttk.Separator(t2).pack(fill="x", pady=8)
        check(t2, "lock_enabled", "أوقف الجهاز وقت الصلاة")
        spin(t2, "lock_minutes", "مدة الإيقاف (دقائق)", 1, 60)
        spin(t2, "lock_delay_minutes", "يبدأ الإيقاف بعد الأذان بـ (دقائق)", 0, 30)
        tk.Label(t2, text="الصلوات اللي يتوقف فيها الجهاز:", font=(FONT, 10), fg=MUTED, bg=CARD).pack(anchor="e", pady=(6, 0))
        self.lock_vars = {}
        lp = tk.Frame(t2, bg=CARD)
        lp.pack(fill="x")
        for k in reversed(PRAYERS):
            var = tk.BooleanVar(value=s["lock_prayers"].get(k, True))
            self.lock_vars[k] = var
            tk.Checkbutton(lp, text=PRAYER_NAMES[k], variable=var, font=(FONT, 10), fg=FG, bg=CARD,
                           selectcolor=BG, activebackground=CARD).pack(side="left", padx=2)
        ttk.Separator(t2).pack(fill="x", pady=8)
        check(t2, "ask_prayed", "اسألني \"صليت؟\" بعد الإيقاف")
        spin(t2, "snooze_minutes", "أعيد السؤال بعد (دقائق) افتراضيًا", 1, 120)
        tk.Button(t2, text="جرّب الإيقاف (10 ثواني)", font=(FONT, 10), bg=BG, fg=FG, relief="flat",
                  command=lambda: app.test_lock()).pack(anchor="w", pady=(8, 0))

        # --- الأذكار
        t3 = tab("الأذكار")
        check(t3, "adhkar_enabled", "ذكّرني بالأذكار")
        spin(t3, "adhkar_interval_minutes", "كل كم دقيقة؟ (90 = ساعة ونص)", 5, 600)
        spin(t3, "adhkar_seconds", "مدة ظهور الذكر (ثواني)", 5, 300)
        tk.Button(t3, text="اعرض ذكر الحين", font=(FONT, 10), bg=BG, fg=FG, relief="flat",
                  command=app.show_dhikr).pack(anchor="w", pady=(8, 0))

        # --- عام
        t4 = tab("عام")
        check(t4, "start_with_windows", "شغّل البرنامج تلقائيًا مع ويندوز")

        b = tk.Frame(w, bg=BG)
        b.pack(fill="x", pady=(10, 0))
        tk.Button(b, text="حفظ", font=(FONT, 12, "bold"), bg=ACCENT, fg=BG, relief="flat", padx=24,
                  command=self.save).pack(side="right")
        tk.Button(b, text="إلغاء", font=(FONT, 12), bg=CARD, fg=FG, relief="flat", padx=16,
                  command=w.destroy).pack(side="right", padx=8)

    def on_city(self, _=None):
        lat, lng, method = CITIES[self.v["city"].get()]
        self.v["lat"].set(str(lat))
        self.v["lng"].set(str(lng))
        self.v["method"].set(pt.METHODS[method]["name"])
        self.v["custom_location"].set(False)

    def save(self):
        s = self.app.s
        try:
            lat, lng = float(self.v["lat"].get()), float(self.v["lng"].get())
            ints = {k: int(self.v[k].get()) for k in ("pre_alert_minutes", "lock_minutes", "lock_delay_minutes",
                                                     "snooze_minutes", "adhkar_interval_minutes", "adhkar_seconds")}
            offsets = {k: int(v.get()) for k, v in self.off_vars.items()}
        except (ValueError, tk.TclError):
            messagebox.showerror("خطأ", "فيه قيمة غير صحيحة، تأكد من الأرقام.", parent=self.w)
            return
        s.update(ints)
        s["city"] = self.v["city"].get()
        s["lat"], s["lng"] = lat, lng
        s["method"] = self.method_names[self.v["method"].get()]
        s["offsets"] = offsets
        s["lock_prayers"] = {k: v.get() for k, v in self.lock_vars.items()}
        for k in ("custom_location", "asr_hanafi", "h12", "pre_alert_enabled", "sound", "lock_enabled",
                  "ask_prayed", "adhkar_enabled", "start_with_windows"):
            s[k] = bool(self.v[k].get())
        if not s["custom_location"] and s["city"] in CITIES:
            s["lat"], s["lng"] = CITIES[s["city"]][:2]
        save_settings(s)
        try:
            set_startup(s["start_with_windows"])
        except OSError:
            pass
        self.app.reschedule_adhkar()
        self.app.refresh()
        self.w.destroy()


# ---------------------------------------------------------------- التطبيق
class App:
    def __init__(self, minimized=False):
        self.s = load_settings()
        self.root = root = tk.Tk()
        root.title("تذكير الصلاة")
        root.configure(bg=BG, padx=22, pady=18)
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", root.iconify)  # الإغلاق يصغّر فقط عشان يبقى شغال
        style = ttk.Style(root)
        style.theme_use("clam")

        self.fired = set()   # تنبيهات انعرضت اليوم
        self.prayed = set()  # صلوات اليوم اللي ضغطت عليها "إيه صليت"
        self.today = None
        self.lock = None
        self.adhkar_job = None

        top = tk.Frame(root, bg=BG)
        top.pack(fill="x")
        self.city_lbl = tk.Label(top, font=(FONT, 16, "bold"), fg=ACCENT, bg=BG)
        self.city_lbl.pack(side="right")
        self.date_lbl = tk.Label(top, font=(FONT, 10), fg=MUTED, bg=BG)
        self.date_lbl.pack(side="left")

        self.next_lbl = tk.Label(root, font=(FONT, 13), fg=FG, bg=BG)
        self.next_lbl.pack(anchor="e", pady=(10, 2))
        self.count_lbl = tk.Label(root, font=(FONT, 30, "bold"), fg=FG, bg=BG)
        self.count_lbl.pack(anchor="e")

        self.rows = {}
        table = tk.Frame(root, bg=BG)
        table.pack(fill="x", pady=12)
        for k in pt.PRAYER_KEYS:
            r = tk.Frame(table, bg=CARD, padx=14, pady=8)
            r.pack(fill="x", pady=3)
            name = tk.Label(r, text=PRAYER_NAMES[k], font=(FONT, 13), fg=FG, bg=CARD)
            name.pack(side="right")
            tm = tk.Label(r, font=(FONT, 13, "bold"), fg=FG, bg=CARD)
            tm.pack(side="left")
            mark = tk.Label(r, font=(FONT, 12), fg=ACCENT, bg=CARD)
            mark.pack(side="left", padx=10)
            self.rows[k] = (r, name, tm, mark)

        btns = tk.Frame(root, bg=BG)
        btns.pack(fill="x")
        tk.Button(btns, text="⚙ الإعدادات", font=(FONT, 11), bg=CARD, fg=FG, relief="flat", padx=14,
                  command=lambda: SettingsWindow(self)).pack(side="right")
        tk.Button(btns, text="خروج", font=(FONT, 11), bg=BG, fg=MUTED, relief="flat",
                  command=self.quit).pack(side="left")

        self.refresh()
        self.reschedule_adhkar()
        self.loop()
        if minimized:
            root.iconify()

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
        self.city_lbl.config(text=self.s["city"] if not self.s["custom_location"] else "موقع مخصص")
        self.date_lbl.config(text=today.strftime("%Y/%m/%d"))
        for k, (r, name, tm, mark) in self.rows.items():
            tm.config(text=pt.fmt(self.times[k], self.s["h12"]))
            mark.config(text="✓ صليت" if k in self.prayed else "")

    def next_prayer(self, now_min):
        for k in PRAYERS:
            if self.times[k] > now_min:
                return k, self.times[k]
        return "fajr", self.tomorrow_fajr

    # ---- الحلقة الرئيسية (كل ثانية)
    def loop(self):
        now = datetime.now()
        if now.date() != self.today:
            self.refresh()
        now_min = now.hour * 60 + now.minute
        now_sec = now_min * 60 + now.second
        nk, nt = self.next_prayer(now_min + now.second / 60)
        left = max(0, nt * 60 - now_sec)
        h, rem = divmod(int(left), 3600)
        m, sec = divmod(rem, 60)
        self.next_lbl.config(text=f"الصلاة القادمة: {PRAYER_NAMES[nk]}")
        self.count_lbl.config(text=f"{h:02d}:{m:02d}:{sec:02d}")
        for k, (r, name, tm, mark) in self.rows.items():
            color = ACCENT if k == nk else FG
            name.config(fg=color)
            tm.config(fg=color)

        s = self.s
        for k in PRAYERS:
            t = self.times[k]
            # تنبيه قبل الأذان
            pre = t - s["pre_alert_minutes"]
            if s["pre_alert_enabled"] and pre <= now_min < t and (k, "pre") not in self.fired:
                self.fired.add((k, "pre"))
                if s["sound"]:
                    beep()
                popup(self.root, "تنبيه قبل الأذان",
                      f"باقي {t - now_min} دقيقة على أذان {PRAYER_NAMES[k]}", seconds=60,
                      sub=f"الأذان الساعة {pt.fmt(t, s['h12'])}")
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
                popup(self.root, f"أذان {PRAYER_NAMES[k]}", f"الجهاز بيتوقف بعد {delay} دقيقة للصلاة", seconds=60)
            self.root.after(delay * 60 * 1000, lambda: self.start_lock(k, s["lock_minutes"]))
        else:
            popup(self.root, f"أذان {PRAYER_NAMES[k]}", f"حان الآن وقت صلاة {PRAYER_NAMES[k]}", seconds=120)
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
        popup(self.root, "ذكر", random.choice(ADHKAR), seconds=self.s["adhkar_seconds"])

    def quit(self):
        if messagebox.askyesno("خروج", "متأكد تبي تقفل البرنامج؟ ما راح يذكّرك بالصلاة.", parent=self.root):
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
