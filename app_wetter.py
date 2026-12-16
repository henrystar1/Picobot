# Wetter: aktuelle Lage und 3-Tage-Vorhersage von open-meteo.com (kostenlos, ohne Anmeldung).
# Ort: Stadtname eintippen. Braucht WLAN mit Internet (Mein WLAN / Auto-WLAN).
import asyncio
import time
import httpc
import ui
import ziffern
from app_basis import App, Liste, Texteingabe
from wlanhilfe import WlanTor

API = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,weather_code,"
       "wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
       "&timezone=auto&forecast_days=3")
GEO = "https://geocoding-api.open-meteo.com/v1/search?name=%s&count=5&language=de&format=json"
TAGE = ("Heute", "Morg.", "Uebm.")
AKTIONEN = ["Neu laden", "Ort aendern", "WLAN waehlen"]


def wmo(code):
    """(Kategorie, Text) zu einem WMO-Wettercode."""
    if code == 0:
        return "sonne", "klar"
    if code == 1:
        return "sonne", "meist klar"
    if code == 2:
        return "teil", "wolkig"
    if code == 3:
        return "wolke", "bedeckt"
    if code in (45, 48):
        return "wolke", "Nebel"
    if 51 <= code <= 57:
        return "regen", "Nieselregen"
    if 61 <= code <= 67 or 80 <= code <= 82:
        return "regen", "Regen" if code < 80 else "Schauer"
    if 71 <= code <= 77 or code in (85, 86):
        return "schnee", "Schnee"
    if code >= 95:
        return "gewitter", "Gewitter"
    return "wolke", "?"


def symbol(o, art, x, y):
    """Kleines Wettersymbol, ca. 26x20 Pixel."""
    def sonne(cx, cy, r=5):
        o.ellipse(cx, cy, r, r, 1, True)
        for dx, dy in ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)):
            o.line(cx + dx * (r + 2), cy + dy * (r + 2), cx + dx * (r + 4), cy + dy * (r + 4), 1)

    def wolke(ox, oy):
        o.ellipse(ox + 7, oy + 8, 6, 5, 1, True)
        o.ellipse(ox + 15, oy + 6, 7, 6, 1, True)
        o.fill_rect(ox + 5, oy + 8, 17, 5, 1)
    if art == "sonne":
        sonne(x + 13, y + 10)
    elif art == "teil":
        sonne(x + 17, y + 6, 4)
        o.fill_rect(x, y + 6, 22, 14, 0)
        wolke(x, y + 4)
    else:
        wolke(x, y)
        if art == "regen":
            for k in range(4):
                o.line(x + 6 + k * 5, y + 15, x + 4 + k * 5, y + 19, 1)
        elif art == "schnee":
            for k in range(4):
                o.pixel(x + 6 + k * 5, y + 16 + (k % 2) * 3, 1)
                o.pixel(x + 7 + k * 5, y + 16 + (k % 2) * 3, 1)
        elif art == "gewitter":
            o.line(x + 13, y + 14, x + 10, y + 18, 1)
            o.line(x + 10, y + 18, x + 15, y + 18, 1)
            o.line(x + 15, y + 18, x + 12, y + 22, 1)


class Wetter(App):
    name = "Wetter"
    icon = ui.IC_WETTER
    takt = 300

    def __init__(self):
        self.cfg = None
        self.zustand = "start"
        self.tor = WlanTor()
        self.text = None
        self.orte = []
        self.liste = Liste()
        self.seite = 0
        self.daten = None
        self.fehler = ""
        self.task = None
        self.kurz = ""
        self.stand = None

    def _cfg(self):
        if self.cfg is None:
            self.cfg = self.laden({"lat": None, "lon": None, "ort": ""})
        return self.cfg

    # ---------- Ablauf ----------
    def start(self):
        self._cfg()
        self.seite = 0
        self._weiter()

    def stop(self):
        if self.task:
            self.task.cancel()
            self.task = None
        self.tor.w = None

    def _weiter(self):
        c = self.cfg
        if c["lat"] is None:
            self._ort_fragen()
        elif not self.tor.ok():
            self.tor.starten()
            self.zustand = "wlan"
        elif self.daten is None or time.ticks_diff(time.ticks_ms(), self.stand) > 900000:
            self._laden()
        else:
            self.zustand = "ok"

    def _ort_fragen(self):
        self.text = Texteingabe("Stadt", "", 20)
        self.zustand = "ort"

    def _laden(self):
        self.zustand, self.fehler = "lade", ""
        self.task = asyncio.create_task(self._hole())

    async def _hole(self):
        try:
            c = self.cfg
            self.daten = await httpc.json_holen(API % (c["lat"], c["lon"]), maxlen=5000, timeout=15)
            self.stand = time.ticks_ms()
            art, txt = wmo(self.daten["current"]["weather_code"])
            self.kurz = "%dC %s" % (round(self.daten["current"]["temperature_2m"]), txt)
            self.zustand = "ok"
        except Exception as e:
            self.fehler = "Keine Daten"
            self.zustand = "fehler"

    async def _suche(self, name):
        try:
            r = await httpc.json_holen(GEO % httpc.kodieren(name), maxlen=4000, timeout=15)
            self.orte = [(o["name"], o.get("admin1", ""), o.get("country", ""), o["latitude"], o["longitude"])
                         for o in r.get("results", [])]
            self.liste.i = 0
            self.zustand = "ortwahl" if self.orte else "fehler"
            self.fehler = "" if self.orte else "Ort unbekannt"
        except Exception:
            self.fehler, self.zustand = "Keine Antwort", "fehler"

    # ---------- Bedienung ----------
    def dreh(self, r):
        z = self.zustand
        if z in ("wlan", "wlan_ort"):
            self.tor.dreh(r)
        elif z == "ort":
            self.text.dreh(r)
        elif z == "ortwahl":
            self.liste.dreh(r, len(self.orte))
        elif z == "ok":
            if self.seite == 2 and 0 <= self.liste.i + r < len(AKTIONEN):
                self.liste.dreh(r, len(AKTIONEN))
            else:
                self.seite = max(0, min(2, self.seite + r))
                self.liste.i = 0

    def klick(self):
        z = self.zustand
        if z in ("wlan", "wlan_ort"):
            self.tor.klick()
        elif z == "ort":
            if self.text.klick():
                self.zustand = "lade"
                if not self.tor.ok():
                    self.tor.starten()
                    self.zustand = "wlan_ort"
                else:
                    self.task = asyncio.create_task(self._suche(self.text.text.strip()))
        elif z == "ortwahl":
            n, a, l, lat, lon = self.orte[self.liste.i]
            self.cfg.update({"lat": lat, "lon": lon, "ort": n})
            self.speichern(self.cfg)
            self.daten = None
            self._weiter()
        elif z == "ok" and self.seite == 2:
            a = self.liste.i
            if a == 0:
                self._laden()
            elif a == 1:
                self._ort_fragen()
            else:
                self.tor.starten()
                self.zustand = "wlan"
        elif z == "fehler":
            self._weiter()

    def lang(self):
        z = self.zustand
        if z in ("wlan", "wlan_ort"):
            if self.tor.w and self.tor.lang():
                return True
            self.zustand = "ok" if self.daten else "start"
            return z == "wlan_ort" or bool(self.daten)
        if z == "ort":
            if self.cfg["lat"] is None:
                return False
            self.zustand = "ok" if self.daten else "start"
            self._weiter()
            return True
        if z == "ortwahl":
            self._ort_fragen()
            return True
        if z in ("fehler", "lade"):
            self.stop()
            return False
        if z == "ok" and self.seite > 0:
            self.seite = 0
            return True
        return False

    def tick(self, jetzt):
        z = self.zustand
        if z in ("wlan", "wlan_ort") and self.tor.tick(jetzt):
            if z == "wlan_ort":
                self.zustand = "lade"
                self.task = asyncio.create_task(self._suche(self.text.text.strip()))
            else:
                self._laden()

    # ---------- Anzeige ----------
    def bild(self, o, jetzt, frame):
        z = self.zustand
        if z in ("wlan", "wlan_ort") and self.tor.w:
            self.tor.bild(o, jetzt, frame)
            return
        if z == "ort":
            self.text.bild(o)
            ui.zurueck(o, "Wahl")
            return
        a = "OK"
        if z in ("lade", "start", "wlan", "wlan_ort"):
            ui.titel(o, "Wetter")
            ui.mitte(o, "Lade" + "." * ((frame // 2) % 4), 28)
            a = ""
        elif z == "fehler":
            ui.titel(o, "Wetter")
            ui.mitte(o, self.fehler, 24)
            a = "Neu"
        elif z == "ortwahl":
            ui.titel(o, "Ort waehlen")
            self.liste.zeichnen(o, ["%s %s" % (n, a[:3] or l[:3]) for n, a, l, _, _ in self.orte], zeilen=4)
        else:
            d = self.daten
            c = d["current"]
            ui.titel(o, self.cfg["ort"][:13], "%d/3" % (self.seite + 1))
            if self.seite == 0:
                art, txt = wmo(c["weather_code"])
                symbol(o, art, 4, 14)
                t = round(c["temperature_2m"])
                x = 40
                if t < 0:
                    o.fill_rect(x - 2, 25, 7, 3, 1)
                    x += 7
                for ch in "%d" % abs(t):
                    ziffern.ziffer(o, x, 13, int(ch), 14, 24, 3)
                    x += 18
                o.ellipse(x + 1, 15, 2, 2, 1)
                o.text("C", x + 6, 12)
                o.text(txt[:11], 0, 38)
                o.text("%d km/h" % round(c["wind_speed_10m"]), 0, 46)
                a = "Neu"
            elif self.seite == 1:
                dd = d["daily"]
                for i in range(min(3, len(dd["time"]))):
                    art, _ = wmo(dd["weather_code"][i])
                    o.text("%-5s%3d/%-3d%3d%%" % (TAGE[i], round(dd["temperature_2m_min"][i]),
                                                  round(dd["temperature_2m_max"][i]),
                                                  dd["precipitation_probability_max"][i] or 0), 0, 14 + i * 12)
                o.text("min/max  Regen", 0, 46)
            else:
                self.liste.zeichnen(o, AKTIONEN)
        ui.zurueck(o, a)


APP = Wetter