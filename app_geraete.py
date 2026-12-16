# LAN-Geraete: zeigt alle Geraete im eigenen Netz (Handy, TV, Router, Drucker, ...) mit IP-Adresse.
# Klick auf ein Geraet = grosse Anzeige mit IP, Name und offenen Diensten.
# Technik: der Pico kann kein Ping/ARP. Er klopft deshalb per TCP an (jedes Geraet im Netz antwortet mit "offen"
# oder "abgelehnt") und fragt per Bonjour/UPnP nach Namen. Geraete, die ALLES verschweigen (strenge Firewall), fehlen.
import asyncio
import time
import netz
import ui
from app_basis import App, Liste
from wlanhilfe import WlanTor

SWEEP_MS = 450


def netzdaten():
    try:
        import network
        c = network.WLAN(network.STA_IF).ifconfig()
        return c[0], c[1], c[2]
    except Exception:
        return "", "255.255.255.0", ""


def sortschluessel(ip):
    return int(ip.rsplit(".", 1)[1])


class LanGeraete(App):
    name = "LAN-Geraete"
    icon = ui.IC_LAN
    takt = 150
    im_web = True

    def __init__(self):
        self.ger = {}
        self.zustand = "liste"
        self.liste = Liste()
        self.task = None
        self.fertig = True
        self.fortschritt = 0
        self.tor = WlanTor()
        self.ich = ""
        self.gw = ""
        self.detail = None            # ip
        self.dienste = None           # None = wird geprueft
        self.dtask = None
        self.web_aktiv = False

    # ---------- Suche ----------
    def _ips(self):
        import lansuche
        self.ich, maske, self.gw = netzdaten()
        return lansuche.alle_ips(self.ich, maske) if self.ich else []

    def _eintrag(self, ip):
        return self.ger.setdefault(ip, {"n": "", "i": "", "p": []})

    async def _scan(self):
        import lansuche
        self.fertig, self.fortschritt = False, 0
        self.ger = {}
        ips = self._ips()
        if not ips:
            self.fertig = True
            return
        pre = ips[0].rsplit(".", 1)[0] + "."
        self._eintrag(self.ich)
        namen = lansuche.Namen()
        namen.start()

        def merken(n=0, gesamt=1, lebt=None):
            self.fortschritt = 100 * n // max(1, gesamt)
            namen.tick()
            for ip, ports in (lebt or {}).items():
                e = self._eintrag(ip)
                e["p"] = sorted(ports)
            for ip, e in namen.liste.items():
                if ip.startswith(pre):
                    x = self._eintrag(ip)
                    x["n"], x["i"] = e["n"], e["i"]
        try:
            await lansuche.anklopfen(ips, lansuche.SWEEP_PORTS, SWEEP_MS, 16, merken)
            for _ in range(12):                  # Namen-Antworten kommen noch eine Weile
                merken()
                await asyncio.sleep_ms(120)
        finally:
            namen.stop()
            self.fortschritt = 100
            self.fertig = True

    def _scan_starten(self):
        self.stop_tasks()
        self.fertig, self.fortschritt = False, 0
        self.task = asyncio.create_task(self._scan())
        self.zustand = "scan"
        self.liste.i = 0

    async def _dienste(self, ip):
        import lansuche
        self.dienste = None
        res = await lansuche.dienste(ip)
        self.dienste = res

    def stop_tasks(self):
        for t in (self.task, self.dtask):
            if t:
                t.cancel()
        self.task = self.dtask = None

    # ---------- App ----------
    def start(self):
        self.zustand = "liste"
        if not netz.N.verbunden():
            self.tor.starten()
            self.zustand = "wlan"
        else:
            self._scan_starten()

    def stop(self):
        self.stop_tasks()
        self.web_aktiv = False
        self.tor.w = None

    def tick(self, jetzt):
        if self.zustand == "wlan" and self.tor.tick(jetzt):
            self._scan_starten()
        if self.zustand == "scan" and self.fertig:
            self.zustand = "liste"

    def _ips_sortiert(self):
        return sorted(self.ger, key=sortschluessel)

    def _eintraege(self):
        return self._ips_sortiert()

    def dreh(self, r):
        z = self.zustand
        if z in ("liste", "scan"):
            self.liste.dreh(r, len(self.ger) + 1)
        elif z == "wlan":
            self.tor.dreh(r)

    def klick(self):
        z = self.zustand
        if z == "wlan":
            self.tor.klick()
        elif z in ("liste", "scan"):
            ips = self._ips_sortiert()
            if self.liste.i >= len(ips):
                self._scan_starten()
            else:
                self.detail = ips[self.liste.i]
                self.zustand = "detail"
                self.dienste = None
                if self.dtask:
                    self.dtask.cancel()
                self.dtask = asyncio.create_task(self._dienste(self.detail))
        elif z == "detail":
            self.dienste = None
            if self.dtask:
                self.dtask.cancel()
            self.dtask = asyncio.create_task(self._dienste(self.detail))

    def lang(self):
        z = self.zustand
        if z == "wlan":
            if not self.tor.lang():
                self.zustand = "liste"
            return True
        if z == "detail":
            if self.dtask:
                self.dtask.cancel()
                self.dtask = None
            self.zustand = "liste"
            return True
        if z == "scan":
            self.stop_tasks()
            self.fertig = True
            self.zustand = "liste"
            return True
        return False

    # ---------- Anzeige ----------
    def _gross(self, o, text, y):
        from ziffern import ziffer
        n = len(text)
        punkte = text.count(".")
        zif = n - punkte
        gap = 2
        w = min(12, (126 - punkte * 3 - gap * (n - 1)) // max(1, zif))
        h = w * 2 + 2
        t = 2 if w < 10 else 3
        x = (128 - (zif * w + punkte * 3 + gap * (n - 1))) // 2
        for c in text:
            if c == ".":
                o.fill_rect(x, y + h - 2, 2, 2, 1)
                x += 3 + gap
            else:
                ziffer(o, x, y, int(c), w, h, t)
                x += w + gap

    def _anzeigename(self, ip):
        e = self.ger[ip]
        if e["n"]:
            return e["n"]
        if ip == self.ich:
            return "PicoBot (ich)"
        if ip == self.gw:
            return "Router"
        return e["i"] or "?"

    def bild(self, o, jetzt, frame):
        z = self.zustand
        if z == "wlan" and self.tor.w:
            self.tor.bild(o, jetzt, frame)
            return
        if z == "detail" and self.detail in self.ger:
            ip = self.detail
            e = self.ger[ip]
            ui.titel(o, "Geraet")
            self._gross(o, ip, 12)
            ui.mitte(o, self._anzeigename(ip)[:16], 33)
            if self.dienste is None:
                ui.mitte(o, "pruefe" + "." * ((frame // 2) % 4), 43)
            elif self.dienste:
                ui.mitte(o, " ".join([n for p, n in self.dienste])[:16], 43)
            else:
                ui.mitte(o, e["i"][:16] or "keine Dienste", 43)
            ui.zurueck(o, "Neu")
            return
        ips = self._ips_sortiert()
        if z == "scan" or not self.fertig:
            ui.titel(o, "Suche %d%%" % self.fortschritt, "%d" % len(ips))
        else:
            pre = ips[0].rsplit(".", 1)[0] + ".x" if ips else "kein Netz"
            ui.titel(o, pre[:12], "%d" % len(ips))
        texte = ["%-5s" % (".%d" % sortschluessel(ip)) + self._anzeigename(ip) for ip in ips]
        texte.append("~ neu suchen")
        self.liste.zeichnen(o, texte)
        if z == "scan" and not self.fertig:
            o.hline(0, 53, 128 * self.fortschritt // 100, 1)
        ui.zurueck(o, "Details" if self.liste.i < len(ips) else "Suchen")

    # ---------- Website ----------
    def web_status(self):
        self.web_aktiv = True
        ips = self._ips_sortiert()
        liste = [{"ip": ip, "n": self._anzeigename(ip), "i": self.ger[ip]["i"], "p": self.ger[ip]["p"]} for ip in ips]
        info = "%d Geraete" % len(ips) + ("" if self.fertig else ", suche %d%%" % self.fortschritt)
        if not netz.N.verbunden():
            info = "Kein Heimnetz (Web-Steuerung im Modus Heimnetz starten)"
        return {"info": info, "lan": {"fertig": self.fertig, "g": liste},
                "knoepfe": [("Neu suchen", "suchen", "")]}

    def web_befehl(self, c, a):
        if c == "suchen" and netz.N.verbunden():
            if self.task:
                self.task.cancel()
            self.fertig, self.fortschritt = False, 0
            self.task = asyncio.create_task(self._scan())


APP = LanGeraete