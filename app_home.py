# Home: Uhrzeit, WLAN, Wetter und Druckerfortschritt auf einen Blick.
# Klick = die gewaehlte App oeffnen (Drehen wechselt: Drucker / Wetter / Uhr / WLAN).
import asyncio
import time
import netz
import ui
import ziffern
import app_drucker
import app_uhr
from app_basis import App

ZIELE = ("Drucker", "Wetter", "Uhr", "Mein WLAN")
_ntp_versucht = False


class Home(App):
    name = "Home"
    icon = ui.IC_HOME
    takt = 500
    gross = True                      # Farb-Display: volle 128x128-Leinwand

    def __init__(self):
        self.dr = None
        self.task = None
        self.ziel = 0

    def start(self):
        self.dr = app_drucker.Drucker()
        self.dr._cfg()
        self.task = asyncio.create_task(self._lauf())

    def stop(self):
        if self.task:
            self.task.cancel()
            self.task = None

    async def _lauf(self):
        global _ntp_versucht
        while True:
            if netz.N.verbunden():
                if not app_uhr._synced and not _ntp_versucht:
                    _ntp_versucht = True
                    try:
                        import ntptime
                        ntptime.timeout = 2
                        ntptime.settime()
                        app_uhr._synced = True
                    except Exception:
                        pass
                if self.dr.cfg["a"]:
                    try:
                        self.dr.d = await asyncio.wait_for(self.dr._anfrage("GET", app_drucker.ABFRAGE), 6)
                        self.dr.fehl = ""
                    except Exception:
                        self.dr.fehl = "x"
            await asyncio.sleep_ms(4000)

    def dreh(self, r):
        self.ziel = (self.ziel + r) % len(ZIELE)

    def klick(self):
        self.kern.wechsle(ZIELE[self.ziel])

    def _drucker_text(self):
        dr = self.dr
        if not dr.cfg["a"]:
            return "Drucker: -"
        if not netz.N.verbunden() or not dr.d:
            return "Drucker: ?"
        try:
            st, datei, p, rest, ex, bd = dr._werte()
        except (KeyError, TypeError):
            return "Drucker: ?"
        if st in ("printing", "paused"):
            return "%s %d%% %s" % ("Druck" if st == "printing" else "Pause", round(p * 100),
                                   app_drucker.dauer(rest) if rest else "")
        return "Drucker " + app_drucker.STATUS.get(st, st).lower()

    def _wetter(self):
        for a in self.kern.apps:
            if a.name == "Wetter":
                return getattr(a, "kurz", "")
        return ""

    def _drucker_voll(self, o):
        """Druckerblock der grossen Ansicht (y = 74 ... 117)."""
        dr = self.dr
        ui.farbe(o, 11)
        o.hline(0, 74, 128, 1)
        if not dr.cfg["a"]:
            o.text("Drucker: -", 0, 78)
            return
        try:
            if not netz.N.verbunden() or not dr.d:
                raise KeyError
            st, datei, p, rest, ex, bd = dr._werte()
        except (KeyError, TypeError):
            ui.farbe(o, 2)
            o.text("Drucker: ?", 0, 78)
            return
        ui.farbe(o, 4 if st == "printing" else 2 if st == "paused" else 1 if st == "error" else 5)
        o.text(("%s %d%%" % (app_drucker.STATUS.get(st, st), round(p * 100)))[:16], 0, 78)
        ui.farbe(o, 11)
        o.rect(0, 87, 128, 9, 1)
        ui.farbe(o, 4 if st == "printing" else 2)
        o.fill_rect(2, 89, int(124 * p), 5, 1)
        ui.farbe(o, 1)
        o.text("D%d/%d" % (round(ex[0]), round(ex[1])), 0, 99)
        ui.farbe(o, 2)
        o.text("B%d/%d" % (round(bd[0]), round(bd[1])), 64, 99)
        ui.farbe(o, 5)
        o.text(("Rest " + app_drucker.dauer(rest)) if rest else datei[:16], 0, 109)

    def _bild_gross(self, o):
        if app_uhr._synced:
            t = app_uhr.ortszeit(time.time())
            datum = "%s %02d.%02d." % (app_uhr.TAGE[t[6]], t[2], t[1])
            zeit = "%02d:%02d" % (t[3], t[4])
            punkt = t[5] % 2 == 0
        else:
            datum, zeit, punkt = "Zeit fehlt", "00:00", False
        o.text(datum, 0, 0)
        ui.farbe(o, 5)
        ziffern.gross(o, zeit, 14, w=18, h=32, t=4, punkt=punkt)
        ui.farbe(o, 11)
        o.hline(0, 52, 128, 1)
        ssid = netz.N.ssid() if netz.N.verbunden() else "kein WLAN"
        ui.farbe(o, 4 if netz.N.verbunden() else 1)
        o.text(ssid[:16], 0, 56)
        w = self._wetter()
        ui.farbe(o, 2)
        o.text(w[:16] if w and netz.N.verbunden() else "Wetter: -", 0, 65)
        self._drucker_voll(o)
        ui.farbe(o, 3)
        o.text(">" + ZIELE[self.ziel], 128 - 8 * (len(ZIELE[self.ziel]) + 1), 119)
        ui.farbe(o, 13)
        o.text("lang", 0, 119)

    def bild(self, o, jetzt, frame):
        if o.height > 64:
            self._bild_gross(o)
            return
        if app_uhr._synced:
            t = app_uhr.ortszeit(time.time())
            o.text("%s %02d.%02d." % (app_uhr.TAGE[t[6]], t[2], t[1]), 0, 0)
            ziffern.gross(o, "%02d:%02d" % (t[3], t[4]), 10, w=14, h=24, t=3, punkt=t[5] % 2 == 0)
        else:
            o.text("Zeit fehlt", 0, 0)
            ziffern.gross(o, "00:00", 10, w=14, h=24, t=3, punkt=False)
        ssid = netz.N.ssid() if netz.N.verbunden() else "kein WLAN"
        wetter = self._wetter()
        o.text(("%s %s" % (ssid[:8], wetter) if wetter and netz.N.verbunden() else ssid)[:16], 0, 38)
        o.text(self._drucker_text()[:16], 0, 47)
        o.text(">" + ZIELE[self.ziel], 128 - 8 * (len(ZIELE[self.ziel]) + 1), 56)
        o.text("lang", 0, 56)


APP = Home