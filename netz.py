# netz.py - zentrale WLAN-Verbindung fuer alle Apps.
# Mit Auto-Connect (Einstellungen) verbindet sich der Pico im Hauptmenue von selbst mit einem
# gespeicherten WLAN (App "Mein WLAN"). Alle Apps nutzen dann diese eine Verbindung.
# Die Signalstaerke (3 Balken) zeigt main.py oben rechts an.
import time
import network
import einst

VERSUCH_MS = 9000       # so lange wartet er auf ein Netz, bevor das naechste drankommt
PAUSE_MS = 45000        # Pause, wenn keins der gespeicherten Netze klappt


def _sta():
    return network.WLAN(network.STA_IF)


class Netz:
    def __init__(self):
        self.auto = True
        self.zustand = "ruhe"          # ruhe | versuch | warte
        self.liste = []
        self.i = 0
        self.seit = 0
        self.pause_bis = 0
        self.rssi = None
        self.t_rssi = 0

    def verbunden(self):
        try:
            s = _sta()
            return s.active() and s.isconnected()
        except OSError:
            return False

    def ssid(self):
        try:
            return str(_sta().config("essid"))
        except (OSError, ValueError):
            return ""

    def balken(self):
        """0 = nicht verbunden, 1..3 = Signalstaerke"""
        if not self.verbunden():
            return 0
        r = self.rssi
        if r is None:
            return 2
        return 3 if r > -62 else 2 if r > -75 else 1

    def pausieren(self, jetzt, ms=120000):
        """Nach bewusstem Trennen nicht sofort wieder verbinden."""
        self.zustand, self.pause_bis = "warte", time.ticks_add(jetzt, ms)

    def starten(self, ssid, pw, jetzt):
        einst.hostname_setzen()
        s = _sta()
        s.active(True)
        try:
            s.config(pm=0xa11140)
        except (OSError, ValueError):
            pass
        s.connect(ssid, pw)
        self.seit = jetzt

    def tick(self, jetzt, erlaubt=True):
        """Alle paar 100 ms aufrufen. erlaubt=False: nichts anfangen (eine App benutzt das Funkmodul)."""
        if self.verbunden():
            if self.zustand != "ruhe":
                self.zustand = "ruhe"
            if time.ticks_diff(jetzt, self.t_rssi) > 3000:
                self.t_rssi = jetzt
                try:
                    self.rssi = _sta().status("rssi")
                except (OSError, ValueError):
                    self.rssi = None
            return
        self.rssi = None
        if not (self.auto and erlaubt):
            if self.zustand == "versuch":
                self.zustand = "ruhe"
            return
        if self.zustand == "ruhe":
            self.liste = einst.bekannte()
            if not self.liste:
                return
            self.i = 0
            self.zustand = "versuch"
            self.starten(*self.liste[0], jetzt)
        elif self.zustand == "versuch":
            try:
                st = _sta().status()
            except OSError:
                st = 0
            if (isinstance(st, int) and st < 0) or time.ticks_diff(jetzt, self.seit) > VERSUCH_MS:
                self.i += 1
                if self.i < len(self.liste):
                    self.starten(*self.liste[self.i], jetzt)
                else:
                    self.zustand, self.pause_bis = "warte", time.ticks_add(jetzt, PAUSE_MS)
        elif time.ticks_diff(jetzt, self.pause_bis) >= 0:
            self.zustand = "ruhe"


N = Netz()


def balken_zeichnen(o, n):
    """Kleines Signalsymbol oben rechts (3 Balken); leer, wenn nicht verbunden."""
    if n <= 0:
        return
    o.fill_rect(113, 0, 15, 8, 0)
    for k in range(3):
        h = 2 + k * 2
        if k < n:
            o.fill_rect(116 + k * 4, 7 - h, 3, h, 1)
        else:
            o.hline(116 + k * 4, 6, 3, 1)