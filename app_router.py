# Mini-Router: PicoBot geht in ein WLAN und gibt es ueber seinen Hotspot weiter.
# Die normale MicroPython-Firmware kann kein NAT, deshalb laeuft hier ein PROXY:
# am Handy/PC im PicoBot-Netz einstellen: Proxy 192.168.4.1, Port 8080.
# Nur in Netzen benutzen, in denen du das darfst.
import asyncio
import gc
import network
import socket
import time
import ui
import einst
from app_basis import App, Liste, funk_aus, hotspot_an
from app_wlan import scannen

AP_NAME = "PicoBot-Netz"
AP_PASSWORT = "picobot123"
PORT = 8080
ERLAUBT = "192.168.4."     # nur Geraete aus dem eigenen Hotspot
MAX_GLEICHZEITIG = 2       # jede Verbindung braucht 2 Sockets; der Pico hat nur wenig Netzwerkspeicher
MAX_WARTEND = 6            # weitere Anfragen warten oder werden abgewiesen
FEHLER = {12: "ENOMEM", 110: "Zeit", 104: "Reset", 111: "Abgelehnt", 113: "Kein Weg", 103: "Abbruch"}


def kurz(e):
    if isinstance(e, OSError) and e.args:
        return FEHLER.get(e.args[0], "E%s" % e.args[0])
    return type(e).__name__[:10]
GRUPPEN = ("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
           "0123456789", "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~ ")


def ziel_von(methode, url):
    """Gibt (host, port, pfad) zurueck."""
    if methode == b"CONNECT":                       # https
        host, port = url.rsplit(b":", 1)
        return host.decode(), int(port), b""
    if not url.startswith(b"http://"):
        raise ValueError("keine Proxy-Anfrage")
    rest = url[7:]
    i = rest.find(b"/")
    host, pfad = (rest, b"/") if i < 0 else (rest[:i], rest[i:])
    port = 80
    if b":" in host:
        host, p = host.rsplit(b":", 1)
        port = int(p)
    return host.decode(), port, pfad


class Router(App):
    name = "WLAN-Router"
    icon = ui.IC_ROUTER
    im_web = True
    takt = 300             # selten zeichnen = mehr Zeit fuers Netz

    def __init__(self):
        self.zustand = "wahl"
        self.liste = Liste()
        self.server = None
        self.aktiv = False
        self.offen = 0
        self.bytes = 0
        self.netze = []
        self.text = ""
        self.anfragen = 0
        self.fehler = 0
        self.wartend = 0
        self.dns = {}
        self.letzter = "-"
        self.inet = "pruefe..."

    # ---------- Ablauf ----------
    def start(self):
        self.__init__()
        self.cfg = self.laden({})

    def stop(self):
        self.aktiv = False
        if self.server:
            self.server.close()
            self.server = None
        if self.zustand != "wahl":
            funk_aus()
        self.zustand = "wahl"

    def _bekannte(self):
        """Gemeinsam gespeicherte WLANs (App Mein WLAN) plus das eigene, falls anders."""
        b = einst.bekannte()
        if self.cfg.get("ssid") and self.cfg["ssid"] not in [s for s, _ in b]:
            b.append((self.cfg["ssid"], self.cfg.get("pw", "")))
        return b

    def _eintraege(self):
        return ["-> " + s for s, _ in self._bekannte()] + ["Netz suchen"]

    def _verbinden(self):
        funk_aus()
        sta = network.WLAN(network.STA_IF)
        sta.active(True)
        sta.config(pm=0xa11140)                 # Stromsparen aus, sonst sehr lahm
        sta.connect(self.cfg["ssid"], self.cfg.get("pw", ""))
        self.sta = sta
        self.zustand = "verbinden"
        self.seit = time.ticks_ms()

    def dreh(self, richtung):
        if self.zustand == "wahl":
            self.liste.dreh(richtung, len(self._eintraege()))
        elif self.zustand == "netze":
            self.liste.dreh(richtung, len(self.netze))
        elif self.zustand == "pw":
            self.z = (self.z + richtung) % len(self._rad())

    def _rad(self):
        return ["OK", "<-", "abc>"] + list(GRUPPEN[self.gruppe])

    def klick(self):
        z = self.zustand
        if z == "wahl":
            b = self._bekannte()
            if self.liste.i >= len(b):
                self.zustand, self.gezeigt = "suche", False
            else:
                self.cfg = {"ssid": b[self.liste.i][0], "pw": b[self.liste.i][1]}
                self._verbinden()
        elif z == "netze" and self.netze:
            name, _, gesichert = self.netze[self.liste.i]
            self.cfg = {"ssid": name, "pw": ""}
            if gesichert:
                self.zustand, self.gruppe, self.z = "pw", 0, 3
            else:
                self.speichern(self.cfg)
                einst.netz_merken(name, "")
                self._verbinden()
        elif z == "pw":
            w = self._rad()[self.z]
            if w == "OK":
                self.speichern(self.cfg)
                einst.netz_merken(self.cfg["ssid"], self.cfg["pw"])
                self._verbinden()
            elif w == "<-":
                self.cfg["pw"] = self.cfg["pw"][:-1]
            elif w == "abc>":
                self.gruppe = (self.gruppe + 1) % len(GRUPPEN)
            else:
                self.cfg["pw"] += w
        elif z == "fehler":
            self.lang()

    def lang(self):
        if self.zustand == "wahl":
            return False
        self.stop()
        self.start()
        return True

    def tick(self, jetzt):
        if self.zustand == "suche" and self.gezeigt:
            self.netze = scannen()
            self.liste.i = 0
            self.zustand = "netze"
        elif self.zustand == "verbinden":
            if self.sta.isconnected():
                self._freigeben()
            elif self.sta.status() < 0 or time.ticks_diff(jetzt, self.seit) > 20000:
                self.zustand, self.text = "fehler", "Passwort/Empfang"

    def _freigeben(self):
        if self.sta.ifconfig()[0].startswith(ERLAUBT):
            self.zustand, self.text = "fehler", "IP-Bereich doppelt"
            return
        try:
            kanal = self.sta.config("channel")      # ein Funkchip = ein Kanal fuer beide
        except (OSError, ValueError):
            kanal = None
        self.ip = hotspot_an(AP_NAME, AP_PASSWORT, kanal).ifconfig()[0]
        self.aktiv = True
        self.zustand = "an"
        asyncio.create_task(self._server_starten())
        asyncio.create_task(self._internet_test())

    async def _internet_test(self):
        """Pruefen, ob das WLAN wirklich ins Internet fuehrt (Hotel/Schule: oft Login noetig)."""
        try:
            socket.getaddrinfo("example.com", 80)
        except OSError as e:
            self.inet = "DNS " + kurz(e)
            return
        try:
            r, w = await asyncio.wait_for(asyncio.open_connection("example.com", 80), 8)
            w.write(b"HEAD / HTTP/1.0\r\nHost: example.com\r\n\r\n")
            await w.drain()
            z = await asyncio.wait_for(r.readline(), 8)
            w.close()
            self.inet = "ok" if z.startswith(b"HTTP/1") else "Login noetig?"
        except Exception as e:
            self.inet = kurz(e)

    async def _server_starten(self):
        server = await asyncio.start_server(self._kunde, "0.0.0.0", PORT, backlog=3)
        if self.aktiv:
            self.server = server
        else:
            server.close()

    # ---------- Proxy ----------
    async def _aufloesen(self, host, port):
        """Namen nur einmal nachschlagen (blockiert sonst alle anderen Verbindungen)."""
        ip = self.dns.get(host)
        if ip is None:
            for _ in range(2):
                try:
                    ip = socket.getaddrinfo(host, port)[0][-1][0]
                    break
                except OSError:
                    await asyncio.sleep(0.3)
            else:
                raise OSError(-2)
            if len(self.dns) >= 24:
                del self.dns[list(self.dns)[0]]
            self.dns[host] = ip
        return ip

    async def _oeffnen(self, host, port):
        """Verbindung zum Ziel; bei Speichermangel (ENOMEM) kurz warten und neu versuchen."""
        ip = await self._aufloesen(host, port)
        for versuch in range(4):
            gc.collect()
            try:
                return await asyncio.wait_for(asyncio.open_connection(ip, port), 12)
            except OSError as e:
                if e.args and e.args[0] == 12 and versuch < 3:
                    await asyncio.sleep(0.5)
                    continue
                raise

    async def _kunde(self, r, w):
        zw = None
        belegt = wartet = False
        try:
            try:
                ip = w.get_extra_info("peername")[0]
            except Exception:
                ip = ERLAUBT
            if isinstance(ip, str) and not ip.startswith(ERLAUBT):
                self.letzter = "fremde IP"
                return
            try:
                zeile = await asyncio.wait_for(r.readline(), 8)
            except asyncio.TimeoutError:
                return                           # Safari haelt leere Vorab-Verbindungen offen
            if not zeile:
                return
            self.anfragen += 1
            methode, url, version = zeile.split()
            kopf = []
            while True:
                h = await asyncio.wait_for(r.readline(), 15)
                if h in (b"\r\n", b""):
                    break
                if not h.lower().startswith((b"proxy-", b"connection:")):
                    kopf.append(h)
            host, port, pfad = ziel_von(methode, url)
            if self.wartend >= MAX_WARTEND:          # zu viele Wartende: sofort abweisen
                self.letzter = "zu viele"
                return
            self.wartend += 1
            wartet = True
            for _ in range(400):                    # auf freien Platz warten (max. 20 s)
                if self.offen < MAX_GLEICHZEITIG:
                    break
                await asyncio.sleep(0.05)
            else:
                self.letzter = "Wartezeit"
                return
            self.wartend -= 1
            wartet = False
            self.offen += 1
            belegt = True
            zr, zw = await self._oeffnen(host, port)
            if methode == b"CONNECT":
                w.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                await w.drain()
            else:
                zw.write(methode + b" " + pfad + b" " + version + b"\r\n" + b"".join(kopf)
                         + b"Connection: close\r\n\r\n")
                await zw.drain()
            fertig = asyncio.Event()
            idle = 10 if methode == b"CONNECT" else 15       # Leerlauf gibt den Platz frei
            hin = asyncio.create_task(self._pumpe(r, zw, fertig, idle))
            her = asyncio.create_task(self._pumpe(zr, w, fertig, idle))
            await fertig.wait()
            hin.cancel()
            her.cancel()
        except Exception as e:
            print("Proxy:", type(e).__name__, e)
            self.fehler += 1
            self.letzter = kurz(e)
        finally:
            if wartet:
                self.wartend -= 1
            if belegt:
                self.offen -= 1
            for s in (zw, w):
                if s:
                    try:
                        s.close()
                        await s.wait_closed()
                    except OSError:
                        pass
            gc.collect()

    async def _pumpe(self, von, nach, fertig, idle=15):
        try:
            while self.aktiv:
                d = await asyncio.wait_for(von.read(512), idle)
                if not d:
                    break
                self.bytes += len(d)
                nach.write(d)
                await nach.drain()
        except (OSError, asyncio.TimeoutError):
            pass
        finally:
            fertig.set()

    # ---------- Anzeige ----------
    def bild(self, oled, jetzt, frame):
        z = self.zustand
        ui.titel(oled, "Router", "AN" if z == "an" else "")
        aktion = "OK"
        if z == "wahl":
            self.liste.zeichnen(oled, self._eintraege())
        elif z == "suche":
            ui.mitte(oled, "Suche...", 28)
            self.gezeigt = True
        elif z == "netze":
            self.liste.zeichnen(oled, [n[0] for n in self.netze] or ["(keine)"])
        elif z == "pw":
            oled.text("Passwort:", 0, 12)
            oled.text(self.cfg["pw"][-16:], 0, 23)
            w = self._rad()[self.z]
            ui.mitte(oled, "< %s >" % ("Leer" if w == " " else w), 40)
        elif z == "verbinden":
            ui.mitte(oled, "Verbinde...", 20)
            ui.mitte(oled, self.cfg["ssid"][:16], 34)
            aktion = ""
        elif z == "an":
            if (jetzt // 3000) % 2 == 0:             # Seite 1: Zugangsdaten
                oled.text(AP_NAME, 0, 12)
                oled.text("PW:" + AP_PASSWORT, 0, 22)
                oled.text("%s:%d" % (self.ip, PORT), 0, 33)
                oled.text("Proxy %6dkB" % (self.bytes // 1024), 0, 43)
            else:                                    # Seite 2: Diagnose
                oled.text("Inet:" + self.inet[:11], 0, 12)
                oled.text("Anfr:%d Fehl:%d" % (self.anfragen, self.fehler), 0, 22)
                oled.text("offen %d warte %d" % (self.offen, self.wartend), 0, 33)
                oled.text(self.letzter, 0, 43)
            aktion = ""
        else:
            ui.mitte(oled, "Ging nicht:", 18)
            ui.mitte(oled, self.text[:16], 32)
        ui.zurueck(oled, aktion)

    # ---------- Website: WLAN bequem am Handy eintragen ----------
    def web_status(self):
        c = self.laden({})
        return {"info": "Gespeichertes WLAN: " + c.get("ssid", "-"),
                "felder": [("WLAN-Name", "ssid"), ("Passwort", "pw")]}

    def web_befehl(self, c, a):
        if c in ("ssid", "pw"):
            cfg = self.laden({})
            cfg[c] = a
            self.speichern(cfg)


APP = Router