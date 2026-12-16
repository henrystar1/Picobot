# Uhr: Digital (grosse Ziffern) oder Analog. Die Uhrzeit holt der Pico per NTP aus dem Internet
# (WLAN aus "Pico-Name"), danach laeuft sie von selbst weiter, bis der Pico vom Strom getrennt wird.
# Zeitzone: Deutschland (MEZ/MESZ mit automatischer Sommerzeit).
import math
import time
import ui
import netz
from app_basis import App, funk_aus
from app_pico import PicoName

TAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
SEG = {0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "acdefg", 7: "abc",
       8: "abcdefg", 9: "abcdfg"}
_synced = False


def unix_zu_rtc(u):
    """UTC-Sekunden seit 1970 -> RTC-Tupel (Jahr, Monat, Tag, Wochentag, Std, Min, Sek, 0)."""
    tage, rest = divmod(int(u), 86400)
    z = tage + 719468                                # Datum nach Howard Hinnant
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    tag = doy - (153 * mp + 2) // 5 + 1
    monat = mp + 3 if mp < 10 else mp - 9
    jahr = yoe + era * 400 + (1 if monat <= 2 else 0)
    return (jahr, monat, tag, (tage + 3) % 7, rest // 3600, rest % 3600 // 60, rest % 60, 0)


def ortszeit(u):
    """Lokale Zeit (Deutschland) als gmtime-Tupel zu UTC-Sekunden u."""
    t = time.gmtime(u)
    mo, d, h, wd = t[1], t[2], t[3], t[6]
    ls = 31 - ((wd + 31 - d) % 7 + 1) % 7        # letzter Sonntag im Monat (Maerz/Oktober haben 31 Tage)
    sommer = 3 < mo < 10 or (mo == 3 and (d > ls or (d == ls and h >= 1))) or \
        (mo == 10 and (d < ls or (d == ls and h < 1)))
    return time.gmtime(u + 3600 + (3600 if sommer else 0))


def ziffer(o, x, y, z, w=20, h=34, t=4):
    mh = (h - 3 * t) // 2
    r = {"a": (x + t, y, w - 2 * t, t), "d": (x + t, y + h - t, w - 2 * t, t),
         "g": (x + t, y + t + mh, w - 2 * t, t),
         "f": (x, y + t, t, mh), "b": (x + w - t, y + t, t, mh),
         "e": (x, y + 2 * t + mh, t, mh), "c": (x + w - t, y + 2 * t + mh, t, mh)}
    for s in SEG[z]:
        o.fill_rect(*r[s], 1)


class Uhr(App):
    name = "Uhr"
    icon = ui.IC_UHR
    takt = 500
    im_web = True

    def __init__(self):
        self.zustand = "uhr"
        self.cfg = None
        self.w = None
        self.meldung = ""
        self.meld_bis = 0

    def start(self):
        self.__init__()
        self.cfg = self.laden({"v": 0})
        if not _synced:
            self._holen()

    def _holen(self):
        self.w = PicoName()
        self.w.start()
        if self.w.zustand != "status" and self.w.cfg["wlan"]:
            self.w._suchen("auto")
        self.zustand = "wlan"

    def _ntp(self):
        global _synced
        try:
            import ntptime
            ntptime.timeout = 3
            for _ in range(3):
                try:
                    ntptime.settime()
                    _synced = True
                    break
                except OSError:
                    time.sleep_ms(300)
        except ImportError:
            pass
        if not netz.N.auto:               # mit Auto-WLAN bleibt die Verbindung fuer alle Apps
            funk_aus()
        self.zustand = "uhr"
        if not _synced:
            self.meldung, self.meld_bis = "NTP-Fehler", time.ticks_add(time.ticks_ms(), 2500)

    def dreh(self, r):
        if self.zustand == "wlan":
            self.w.dreh(r)
        else:
            self.cfg["v"] = 0 if self.cfg["v"] else 1
            self.speichern(self.cfg)

    def klick(self):
        if self.zustand == "wlan":
            self.w.klick()
        else:
            self._holen()

    def lang(self):
        if self.zustand == "wlan":
            if not self.w.lang():
                self.zustand = "uhr"
            return True
        return False

    def tick(self, jetzt):
        if self.zustand == "wlan":
            self.w.tick(jetzt)
            if self.w.zustand == "status":
                self._ntp()

    def bild(self, o, jetzt, frame):
        if self.zustand == "wlan":
            self.w.bild(o, jetzt, frame)
            return
        if not _synced:
            ui.titel(o, "Uhr")
            ui.mitte(o, "Zeit unbekannt", 22)
            ui.mitte(o, self.meldung or "Klick: holen", 34)
            o.text("oder per Website", 8, 44)
            ui.zurueck(o, "Holen")
            return
        t = ortszeit(time.time())
        datum = "%s %02d.%02d.%d" % (TAGE[t[6]], t[2], t[1], t[0])
        if self.cfg["v"]:
            self._analog(o, t, datum)
        else:
            x = 4
            for z in (t[3] // 10, t[3] % 10, None, t[4] // 10, t[4] % 10):
                if z is None:
                    if t[5] % 2 == 0:                    # Doppelpunkt blinkt
                        o.fill_rect(54, 20, 4, 4, 1)
                        o.fill_rect(54, 34, 4, 4, 1)
                    x = 64
                else:
                    ziffer(o, x, 8, z)
                    x += 24
            o.text("%02d" % t[5], 110, 30)
            o.text(datum, 12, 52)

    # Website: das Handy schickt beim Oeffnen der Seite die Uhrzeit (kein WLAN-Passwort noetig)
    def web_status(self):
        if not _synced:
            return {"info": "Zeit noch unbekannt"}
        t = ortszeit(time.time())
        return {"info": "%02d:%02d:%02d" % (t[3], t[4], t[5])}

    def web_befehl(self, c, a):
        global _synced
        if c == "zeit":
            try:
                import machine
                machine.RTC().datetime(unix_zu_rtc(int(a)))
                _synced = True
            except (ValueError, ImportError, OSError):
                pass

    def _analog(self, o, t, datum):
        cx, cy, r = 64, 31, 30
        o.ellipse(cx, cy, r, r, 1)
        for k in range(12):
            a = math.radians(k * 30)
            c, s = math.sin(a), -math.cos(a)
            o.line(cx + int(c * (r - 4)), cy + int(s * (r - 4)), cx + int(c * r), cy + int(s * r), 1)

        def zeiger(winkel, laenge):
            a = math.radians(winkel)
            o.line(cx, cy, cx + int(math.sin(a) * laenge), cy - int(math.cos(a) * laenge), 1)
        zeiger((t[3] % 12 + t[4] / 60) * 30, 15)
        zeiger((t[4] + t[5] / 60) * 6, 23)
        zeiger(t[5] * 6, 26)
        o.fill_rect(cx - 1, cy - 1, 3, 3, 1)
        o.text(TAGE[t[6]], 0, 0)
        o.text("%02d.%02d" % (t[2], t[1]), 0, 10)


APP = Uhr