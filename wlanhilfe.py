# wlanhilfe.py - gemeinsame Hilfe fuer Apps, die Internet/WLAN brauchen:
# ist der Pico nicht verbunden, baut sie die Verbindung mit einem gespeicherten Netz auf
# (oder zeigt "Mein WLAN" zum Auswaehlen), danach geht es in der App weiter.
import netz
from app_pico import PicoName


class WlanTor:
    def __init__(self):
        self.w = None

    @property
    def aktiv(self):
        return self.w is not None

    def ok(self):
        return netz.N.verbunden()

    def starten(self):
        self.w = PicoName()
        self.w.start()
        if self.w.cfg["wlan"] and self.w.zustand != "status":
            self.w._suchen("auto")

    def dreh(self, r):
        self.w.dreh(r)

    def klick(self):
        self.w.klick()

    def lang(self):
        """True, wenn die Hilfe den langen Druck selbst behandelt hat; sonst ist sie fertig (abgebrochen)."""
        if self.w.lang():
            return True
        self.w = None
        return False

    def tick(self, jetzt):
        """True, sobald verbunden."""
        if self.w is None:
            return False
        self.w.tick(jetzt)
        if self.w.zustand == "status":
            self.w = None
            return True
        return False

    def bild(self, o, jetzt, frame):
        self.w.bild(o, jetzt, frame)