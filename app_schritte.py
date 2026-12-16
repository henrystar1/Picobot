# Schrittzaehler: zaehlt mit dem Bewegungssensor, auch wenn die App nicht offen ist
# (solange der Pico laeuft und "Zaehlen" an ist). Stand wird gespeichert.
import math
import time
import imu
import ui
import ziffern
from app_basis import App, Liste

STUFEN = (("hoch", 0.18), ("mittel", 0.28), ("niedrig", 0.40))     # Empfindlichkeit -> Schwelle in g
MENUE_ANZ = 3


class Schritte(App):
    name = "Schritte"
    icon = ui.IC_SCHRITT
    takt = 250

    def __init__(self):
        self.cfg = None
        self.s = None
        self.t = 0
        self.f = 1.0                 # geglaettete Beschleunigung
        self.b = 1.0                 # Grundlinie (~1 g)
        self.scharf = True
        self.t_schritt = 0
        self.serie = 0
        self.schmutzig = False
        self.t_speicher = 0
        self.seite = 0
        self.liste = Liste()
        self.defekt = False

    def _cfg(self):
        if self.cfg is None:
            self.cfg = self.laden({"an": True, "n": 0, "e": 1})
        return self.cfg

    def hintergrund(self, jetzt):
        c = self._cfg()
        if self.defekt:
            return False
        if time.ticks_diff(jetzt, self.t) < 30:
            return False
        self.t = jetzt
        if self.schmutzig and time.ticks_diff(jetzt, self.t_speicher) > 30000:
            self.speichern(c)
            self.schmutzig, self.t_speicher = False, jetzt
        if not c["an"]:
            return False
        try:
            if self.s is None:
                self.s = imu.holen(self.oled_bus)
            self.s.update(jetzt)
        except Exception:
            self.defekt = True
            return False
        if not self.s.ok:
            return False
        i = self.s.imu
        self.schritt_pruefen(math.sqrt(i.ax * i.ax + i.ay * i.ay + i.az * i.az), jetzt)
        return False

    def schritt_pruefen(self, m, jetzt):
        """Fuettert einen Messwert (in g). Erkennt Schritte als Ausschlag ueber der Grundlinie."""
        self.f += 0.45 * (m - self.f)
        self.b += 0.01 * (self.f - self.b)
        hoch = STUFEN[self._cfg()["e"]][1]
        ab = self.f - self.b
        if self.scharf and ab > hoch and time.ticks_diff(jetzt, self.t_schritt) > 280:
            self.scharf = False
            if time.ticks_diff(jetzt, self.t_schritt) > 1500:
                self.serie = 1
            else:
                self.serie += 1
            self.t_schritt = jetzt
            if self.serie == 3:               # erst eine Serie gilt als Gehen (rueckwirkend 3)
                self._cfg()["n"] += 3
            elif self.serie > 3:
                self._cfg()["n"] += 1
            self.schmutzig = True
        elif ab < hoch * 0.4:
            self.scharf = True

    def start(self):
        self._cfg()
        self.seite = 0

    def stop(self):
        self.speichern(self._cfg())
        self.schmutzig = False

    def dreh(self, r):
        if self.seite == 0:
            self.seite = 1
            self.liste.i = 0
        else:
            self.liste.dreh(r, MENUE_ANZ)

    def klick(self):
        c = self._cfg()
        if self.seite == 0:
            self.seite = 1
            return
        i = self.liste.i
        if i == 0:
            c["an"] = not c["an"]
        elif i == 1:
            c["e"] = (c["e"] + 1) % len(STUFEN)
        else:
            c["n"] = 0
        self.speichern(c)

    def lang(self):
        if self.seite == 1:
            self.seite = 0
            return True
        return False

    def bild(self, o, jetzt, frame):
        c = self._cfg()
        if self.seite == 0:
            ui.titel(o, "Schritte", "" if c["an"] else "aus")
            ziffern.gross(o, "%d" % min(c["n"], 99999) if c["n"] < 100000 else "99999", 13, w=14, h=26)
            o.text("%.2f km" % (c["n"] * 0.0007), 0, 43)
            o.text("%d kcal" % (c["n"] * 0.04), 72, 43)
            ui.zurueck(o, "Menue")
        else:
            ui.titel(o, "Schritte")
            self.liste.zeichnen(o, ["Zaehlen: " + ("an" if c["an"] else "aus"),
                                    "Empf.: " + STUFEN[c["e"]][0], "Auf 0 setzen"])
            ui.zurueck(o, "OK")


APP = Schritte