# Ping/Port: Netzwerk-Werkzeuge. Ping misst, wie schnell ein Geraet antwortet (per TCP-Verbindung,
# der Pico kann kein ICMP-Ping). Port-Check zeigt, welche Dienste ein Geraet anbietet.
# Ziel: Name oder IP; leer = dein Router (Gateway).
import asyncio
import socket
import time
import netz
import ui
from app_basis import App, Liste, Texteingabe
from wlanhilfe import WlanTor

MENUE = ["Ping", "Port-Check", "Ein Port", "DNS-Test", "Ziel aendern"]
PORTS = ((21, "ftp"), (22, "ssh"), (23, "telnet"), (53, "dns"), (80, "http"), (139, "smb"), (443, "https"),
         (445, "smb"), (554, "rtsp"), (631, "ipp"), (1883, "mqtt"), (3389, "rdp"), (5000, "web"),
         (7125, "klipper"), (8000, "web"), (8080, "web"), (8123, "homeass."), (9100, "druck"))
ABGELEHNT = 111           # ECONNREFUSED: das Geraet lebt, der Port ist nur zu


def gateway():
    try:
        import network
        return network.WLAN(network.STA_IF).ifconfig()[2]
    except Exception:
        return ""


async def tcp(host, port, zeit=2.0):
    """-> (ms oder None, 'offen' | 'zu' | 'keine Antwort')"""
    t0 = time.ticks_ms()
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection(host, port), zeit)
        w.close()
        return time.ticks_diff(time.ticks_ms(), t0), "offen"
    except asyncio.TimeoutError:
        return None, "keine Antwort"
    except OSError as e:
        if e.args and e.args[0] == ABGELEHNT:
            return time.ticks_diff(time.ticks_ms(), t0), "zu"
        return None, "Fehler"


class Ping(App):
    name = "Ping/Port"
    icon = ui.IC_PING
    takt = 200

    def __init__(self):
        self.cfg = None
        self.zustand = "menue"
        self.liste = Liste()
        self.erg = Liste()
        self.zeilen = []
        self.task = None
        self.text = None
        self.tor = WlanTor()
        self.nach = None
        self.fertig = True
        self.fortschritt = 0

    def _cfg(self):
        if self.cfg is None:
            self.cfg = self.laden({"z": ""})
        return self.cfg

    def _ziel(self):
        return self._cfg()["z"] or gateway()

    def start(self):
        self._cfg()
        self.zustand = "menue"

    def stop(self):
        if self.task:
            self.task.cancel()
            self.task = None
        self.tor.w = None

    # ---------- Messungen ----------
    async def _ping(self, ziel):
        self.zeilen, self.fertig = [], False
        werte = []
        for i in range(5):
            ms, art = await tcp(ziel, 80, 2.0)
            if ms is None:
                ms, art = await tcp(ziel, 443, 2.0)
            if ms is None:
                self.zeilen.append("%d: keine Antwort" % (i + 1))
            else:
                werte.append(ms)
                self.zeilen.append("%d: %d ms" % (i + 1, ms))
            self.fortschritt = i + 1
            await asyncio.sleep_ms(200)
        self.zeilen.append("Antw. %d von 5" % len(werte))
        if werte:
            self.zeilen.append("Mittel %d ms" % (sum(werte) // len(werte)))
            self.zeilen.append("min %d max %d" % (min(werte), max(werte)))
        self.fertig = True

    async def _ports(self, ziel, liste):
        self.zeilen, self.fertig, self.fortschritt = [], False, 0
        self._n = len(liste)
        for i in range(0, len(liste), 3):
            teil = liste[i:i + 3]
            res = await asyncio.gather(*[tcp(ziel, p, 1.2) for p, _ in teil])
            for (p, n), (ms, art) in zip(teil, res):
                if art == "offen":
                    self.zeilen.append("%d %s" % (p, n))
            self.fortschritt = min(len(liste), i + 3)
        self.zeilen.append("fertig: %d offen" % len(self.zeilen))
        self.fertig = True

    async def _dns(self, name):
        self.zeilen, self.fertig = ["Suche " + name[:10]], False
        await asyncio.sleep_ms(50)
        try:
            t0 = time.ticks_ms()
            a = socket.getaddrinfo(name, 80)[0][-1][0]
            self.zeilen = [name[:16], a, "%d ms" % time.ticks_diff(time.ticks_ms(), t0)]
        except OSError:
            self.zeilen = [name[:16], "nicht gefunden"]
        self.fertig = True

    def _messen(self, art, arg=None):
        self.nach = (art, arg)
        if not netz.N.verbunden():
            self.tor.starten()
            self.zustand = "wlan"
            return
        self._los()

    def _los(self):
        art, arg = self.nach
        z = self._ziel()
        if not z:
            self.zeilen, self.fertig, self.zustand = ["kein Ziel"], True, "erg"
            return
        self.zustand, self.erg.i, self.fortschritt = "erg", 0, 0
        if art == "ping":
            c = self._ping(z)
        elif art == "ports":
            c = self._ports(z, PORTS)
        elif art == "port":
            c = self._ports(z, ((arg, "?"),))
        else:
            c = self._dns(z)
        self.task = asyncio.create_task(c)

    # ---------- Bedienung ----------
    def dreh(self, r):
        z = self.zustand
        if z == "menue":
            self.liste.dreh(r, len(MENUE))
        elif z == "erg":
            self.erg.dreh(r, max(1, len(self.zeilen)))
        elif z == "wlan":
            self.tor.dreh(r)
        elif z in ("ziel", "port"):
            self.text.dreh(r)

    def klick(self):
        z = self.zustand
        if z == "menue":
            i = self.liste.i
            if i == 0:
                self._messen("ping")
            elif i == 1:
                self._messen("ports")
            elif i == 2:
                self.text, self.zustand = Texteingabe("Portnummer", "", 5), "port"
            elif i == 3:
                self._messen("dns")
            else:
                self.text, self.zustand = Texteingabe("Ziel (Name/IP)", self._cfg()["z"], 30), "ziel"
        elif z == "ziel":
            if self.text.klick():
                self.cfg["z"] = self.text.text.strip()
                self.speichern(self.cfg)
                self.zustand = "menue"
        elif z == "port":
            if self.text.klick() and self.text.text.isdigit() and 0 < int(self.text.text) < 65536:
                self._messen("port", int(self.text.text))
        elif z == "wlan":
            self.tor.klick()
        elif z == "erg" and self.fertig:
            self.zustand = "menue"

    def lang(self):
        z = self.zustand
        if z == "menue":
            return False
        if z == "wlan":
            if not self.tor.lang():
                self.zustand = "menue"
        else:
            self.stop()
            self.zustand = "menue"
        return True

    def tick(self, jetzt):
        if self.zustand == "wlan" and self.tor.tick(jetzt):
            self._los()

    # ---------- Anzeige ----------
    def bild(self, o, jetzt, frame):
        z = self.zustand
        if z == "wlan" and self.tor.w:
            self.tor.bild(o, jetzt, frame)
            return
        if z in ("ziel", "port"):
            self.text.bild(o)
            ui.zurueck(o, "Wahl")
            return
        a = "OK"
        if z == "menue":
            ui.titel(o, ("Ziel " + self._ziel())[:16])
            self.liste.zeichnen(o, MENUE, zeilen=4)
        else:
            ui.titel(o, "%s" % ("..." if not self.fertig else self._ziel())[:16])
            if self.zeilen:
                self.erg.zeichnen(o, self.zeilen, zeilen=4)
            if not self.fertig:
                o.rect(0, 47, 128, 5, 1)
                o.fill_rect(1, 48, 126 * self.fortschritt // max(1, getattr(self, "_n", 5)), 3, 1)
                a = ""
            else:
                a = "Menue"
        ui.zurueck(o, a)


APP = Ping