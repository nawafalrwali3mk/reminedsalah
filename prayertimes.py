"""حساب أوقات الصلاة محليًا بدون إنترنت (خوارزمية فلكية مبنية على PrayTimes)."""
import math
from datetime import date

# طرق الحساب: زاوية الفجر، والعشاء (زاوية أو دقائق بعد المغرب)
METHODS = {
    "UmmAlQura": {"name": "أم القرى (السعودية)", "name_en": "Umm al-Qura (Saudi)", "fajr": 18.5, "isha_min": 90},
    "MWL": {"name": "رابطة العالم الإسلامي", "name_en": "Muslim World League", "fajr": 18.0, "isha": 17.0},
    "Egypt": {"name": "الهيئة المصرية العامة للمساحة", "name_en": "Egyptian General Authority", "fajr": 19.5, "isha": 17.5},
    "Karachi": {"name": "جامعة العلوم الإسلامية - كراتشي", "name_en": "Univ. of Islamic Sciences, Karachi", "fajr": 18.0, "isha": 18.0},
    "ISNA": {"name": "أمريكا الشمالية (ISNA)", "name_en": "North America (ISNA)", "fajr": 15.0, "isha": 15.0},
    "Kuwait": {"name": "الكويت", "name_en": "Kuwait", "fajr": 18.0, "isha": 17.5},
    "Qatar": {"name": "قطر", "name_en": "Qatar", "fajr": 18.0, "isha_min": 90},
    "Dubai": {"name": "الإمارات", "name_en": "UAE", "fajr": 18.2, "isha": 18.2},
}

PRAYER_KEYS = ["fajr", "sunrise", "dhuhr", "asr", "maghrib", "isha"]


def _dsin(d): return math.sin(math.radians(d))
def _dcos(d): return math.cos(math.radians(d))
def _dtan(d): return math.tan(math.radians(d))
def _darcsin(x): return math.degrees(math.asin(x))
def _darccos(x): return math.degrees(math.acos(max(-1.0, min(1.0, x))))
def _darctan2(y, x): return math.degrees(math.atan2(y, x))
def _darccot(x): return math.degrees(math.atan(1.0 / x))
def _fix(a, b): return a - b * math.floor(a / b)


def _julian(y, m, d):
    if m <= 2:
        y -= 1
        m += 12
    a = math.floor(y / 100)
    b = 2 - a + math.floor(a / 4)
    return math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1)) + d + b - 1524.5


def _sun_position(jd):
    d = jd - 2451545.0
    g = _fix(357.529 + 0.98560028 * d, 360)
    q = _fix(280.459 + 0.98564736 * d, 360)
    l = _fix(q + 1.915 * _dsin(g) + 0.020 * _dsin(2 * g), 360)
    e = 23.439 - 0.00000036 * d
    ra = _darctan2(_dcos(e) * _dsin(l), _dcos(l)) / 15.0
    eqt = q / 15.0 - _fix(ra, 24)
    decl = _darcsin(_dsin(e) * _dsin(l))
    return decl, eqt


class _Calc:
    def __init__(self, day: date, lat, lng, tz, method, asr_factor):
        self.lat, self.lng, self.tz = lat, lng, tz
        self.m = METHODS[method]
        self.asr_factor = asr_factor
        self.jd = _julian(day.year, day.month, day.day) - lng / (15.0 * 24.0)

    def _midday(self, t):
        _, eqt = _sun_position(self.jd + t)
        return _fix(12 - eqt, 24)

    def _sun_angle_time(self, angle, t, ccw=False):
        decl, _ = _sun_position(self.jd + t)
        noon = self._midday(t)
        x = (-_dsin(angle) - _dsin(decl) * _dsin(self.lat)) / (_dcos(decl) * _dcos(self.lat))
        tt = _darccos(x) / 15.0
        return noon - tt if ccw else noon + tt

    def _asr(self, t):
        decl, _ = _sun_position(self.jd + t)
        angle = -_darccot(self.asr_factor + _dtan(abs(self.lat - decl)))
        return self._sun_angle_time(angle, t)

    def compute(self):
        raw = {"fajr": 5, "sunrise": 6, "dhuhr": 12, "asr": 13, "maghrib": 18, "isha": 18}
        for _ in range(2):  # تكرارين لزيادة الدقة
            p = {k: v / 24.0 for k, v in raw.items()}
            raw = {
                "fajr": self._sun_angle_time(self.m["fajr"], p["fajr"], ccw=True),
                "sunrise": self._sun_angle_time(0.833, p["sunrise"], ccw=True),
                "dhuhr": self._midday(p["dhuhr"]),
                "asr": self._asr(p["asr"]),
                "maghrib": self._sun_angle_time(0.833, p["maghrib"]),
                "isha": self._sun_angle_time(self.m.get("isha", 18), p["isha"]),
            }
        out = {k: v + self.tz - self.lng / 15.0 for k, v in raw.items()}
        if "isha_min" in self.m:
            out["isha"] = out["maghrib"] + self.m["isha_min"] / 60.0
        return out  # ساعات عشرية بالتوقيت المحلي


def get_times(day: date, lat, lng, tz, method="UmmAlQura", asr_factor=1, offsets=None):
    """يرجع dict فيه وقت كل صلاة بالدقائق من بداية اليوم."""
    hours = _Calc(day, lat, lng, tz, method, asr_factor).compute()
    offsets = offsets or {}
    result = {}
    for k in PRAYER_KEYS:
        minutes = int(round(hours[k] * 60)) + int(offsets.get(k, 0))
        result[k] = minutes
    return result


def fmt(minutes, h12=True, am="ص", pm="م"):
    minutes %= 1440
    h, m = divmod(minutes, 60)
    if not h12:
        return f"{h:02d}:{m:02d}"
    suffix = am if h < 12 else pm
    h = h % 12 or 12
    return f"{h}:{m:02d} {suffix}"
