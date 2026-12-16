# Web-Steuerung: Hotspot "PicoBot" + Website, laeuft nur solange die App offen ist.
# Die Website zeigt automatisch jede App mit im_web = True.
import asyncio
import json
import socket
import time
import app_basis
import netz
import ui
from app_basis import App, funk_aus, hotspot_an
from wlanhilfe import WlanTor

WLAN_NAME = "PicoBot"
PASSWORT = "picobot123"


def entschluesseln(s):
    teile = s.replace("+", " ").split("%")
    aus = bytearray(teile[0].encode())
    for t in teile[1:]:
        try:
            aus.append(int(t[:2], 16))
            aus.extend(t[2:].encode())
        except ValueError:
            aus.extend(("%" + t).encode())
    return aus.decode()


class Web(App):
    name = "Web-Steuerung"
    icon = ui.IC_WEB

    def __init__(self):
        self.aktiv = False
        self.server = None
        self.dns = None
        self.ip = "192.168.4.1"
        self.modus = "hotspot"          # hotspot = eigenes WLAN "PicoBot", heim = im Heimnetz (z. B. fuers iPad)
        self.phase = "lauf"             # wlan = verbindet sich gerade mit dem Heimnetz
        self.tor = WlanTor()
        self.dauer = False              # True = laeuft immer (Betrieb ohne Display), Hotspot bleibt an
        self.streams = []
        self.t_wache = 0
        self.weg_seit = None

    def _apps(self):
        return [a for a in self.kern.apps if a.im_web]

    # ---------- Dauerbetrieb ohne Display ----------
    def dauer_starten(self):
        self.dauer = True
        app_basis.BEHALTE_AP = True              # andere Apps duerfen den Hotspot nicht mehr abschalten
        self.modus, self.aktiv, self.phase = "hotspot", True, "lauf"
        self._ap_start()

    def _ap_start(self):
        self._server_zu()
        ap = hotspot_an(WLAN_NAME, PASSWORT)
        self.ip = ap.ifconfig()[0]
        self.dns = asyncio.create_task(self._dns())
        asyncio.create_task(self._server_starten())

    def _wache(self, jetzt):
        """Prueft alle 3 s, ob der Hotspot noch laeuft (eine App koennte ihn verstellt haben) und holt ihn zurueck."""
        if time.ticks_diff(jetzt, self.t_wache) < 3000:
            return
        self.t_wache = jetzt
        import network
        try:
            ap = network.WLAN(network.AP_IF)
            ok = ap.active() and ap.config("ssid") == WLAN_NAME
        except Exception:
            ok = False
        if ok:
            self.weg_seit = None
            return
        if self.weg_seit is None:
            self.weg_seit = jetzt
        elif time.ticks_diff(jetzt, self.weg_seit) > 6000:       # kurze Pausen (Verbinden) abwarten
            self.weg_seit = None
            self._ap_start()

    def start(self):
        if self.dauer:
            return
        self.modus = self.laden({"m": "hotspot"}).get("m", "hotspot")
        self.aktiv = True
        self._netz_starten()

    def _server_zu(self):
        if self.server:
            self.server.close()
            self.server = None
        if self.dns:
            self.dns.cancel()
            self.dns = None

    def _netz_starten(self):
        self._server_zu()
        self.tor.w = None
        if self.modus == "heim":
            if netz.N.verbunden():
                self._heim_bereit()
            else:
                funk_aus()
                self.phase = "wlan"
                self.tor.starten()
        else:
            funk_aus()
            self.phase = "lauf"
            self.ip = hotspot_an(WLAN_NAME, PASSWORT).ifconfig()[0]
            self.dns = asyncio.create_task(self._dns())
            asyncio.create_task(self._server_starten())

    def _heim_bereit(self):
        import network
        self.phase = "lauf"
        self.ip = network.WLAN(network.STA_IF).ifconfig()[0]
        asyncio.create_task(self._server_starten())

    def klick(self):
        if self.dauer:
            return
        if self.phase == "wlan":
            self.tor.klick()
            return
        self.modus = "heim" if self.modus == "hotspot" else "hotspot"
        self.speichern({"m": self.modus})
        self._netz_starten()

    def dreh(self, richtung):
        if self.phase == "wlan":
            self.tor.dreh(richtung)

    def lang(self):
        if self.phase == "wlan":
            if not self.tor.lang():                  # abgebrochen: zurueck zum Hotspot
                self.modus = "hotspot"
                self.speichern({"m": self.modus})
                self._netz_starten()
            return True
        return False

    def stop(self):
        if self.dauer:
            return
        self.aktiv = False
        self._server_zu()
        self.tor.w = None
        for a in self._apps():
            a.stop()
        if self.modus != "heim":
            funk_aus()                               # im Heimnetz bleibt die Verbindung bestehen

    def tick(self, jetzt):
        if self.phase == "wlan" and self.tor.tick(jetzt):
            self._heim_bereit()
        for a in self._apps():
            try:
                a.tick(jetzt)
            except Exception as e:
                print("Web:", a.name, e)
        if self.dauer:
            self._wache(jetzt)

    async def _server_starten(self):
        try:
            server = await asyncio.start_server(self._anfrage, "0.0.0.0", 80)
        except OSError:                              # Port noch belegt (Moduswechsel): gleich nochmal
            await asyncio.sleep_ms(500)
            if not self.aktiv:
                return
            server = await asyncio.start_server(self._anfrage, "0.0.0.0", 80)
        if self.aktiv and self.server is None:
            self.server = server
        else:
            server.close()

    def antwort(self, pfad):
        """Gibt (Inhaltstyp, Inhalt) zurueck."""
        pfad, _, query = pfad.partition("?")
        q = {}
        for teil in query.split("&"):
            k, _, v = teil.partition("=")
            q[k] = entschluesseln(v)
        apps = self._apps()
        if pfad == "/api/befehl":
            for a in apps:
                if a.name == q.get("app"):
                    a.web_befehl(q.get("c", ""), q.get("a", ""))
        if pfad.startswith("/api/"):
            aus = []
            for a in apps:
                try:
                    s = a.web_status()
                except Exception as e:
                    s = {"info": "Fehler: %s" % e}
                s["app"] = a.name
                aus.append(s)
            return "application/json", json.dumps(aus)
        with open("web.html") as f:          # jede andere Adresse: die Website
            return "text/html; charset=utf-8", f.read()

    async def _anfrage(self, r, w):
        try:
            zeile = await asyncio.wait_for(r.readline(), 5)
            while await asyncio.wait_for(r.readline(), 5) not in (b"\r\n", b""):
                pass
            pfad = zeile.split()[1].decode()
            if pfad.startswith("/api/stream"):
                await self._strom(w)
                return
            if pfad.startswith("/api/fb") or pfad.startswith("/api/taste"):
                if pfad.startswith("/api/taste"):
                    q = {}
                    for teil in pfad.partition("?")[2].split("&"):
                        k, _, v = teil.partition("=")
                        q[k] = v
                    try:
                        n = int(q.get("n", "1"))
                    except ValueError:
                        n = 1
                    self.kern.virt.geben(q.get("t", ""), n)
                daten = bytes(self.kern.oled.buf)
                w.write(("HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: %d\r\n"
                         "Cache-Control: no-store\r\nConnection: close\r\n\r\n" % len(daten)).encode())
                w.write(daten)
                await w.drain()
                return
            if not pfad.startswith("/api/"):             # die Website in kleinen Stuecken schicken (spart Speicher)
                import os
                kopf = ("HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: %d\r\n"
                        "Cache-Control: no-store\r\nConnection: close\r\n\r\n" % os.stat("web.html")[6])
                w.write(kopf.encode())
                with open("web.html", "rb") as f:
                    while True:
                        stueck = f.read(1024)
                        if not stueck:
                            break
                        w.write(stueck)
                        await w.drain()
                return
            typ, inhalt = self.antwort(pfad)
            daten = inhalt.encode()
            kopf = ("HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %d\r\n"
                    "Cache-Control: no-store\r\nConnection: close\r\n\r\n" % (typ, len(daten)))
            w.write(kopf.encode())
            w.write(daten)
            await w.drain()
        except Exception as e:
            print("Web:", type(e).__name__, e)
        finally:
            try:
                w.close()
                await w.wait_closed()
            except Exception:
                pass

    async def _strom(self, w):
        """Virtuelles Display: schickt das 1-KB-Bild jedes Mal, wenn es sich aendert (eine Verbindung statt Dauer-Abfragen)."""
        while len(self.streams) >= 2:                     # alte, vielleicht tote Verbindungen schliessen
            try:
                self.streams.pop(0).close()
            except Exception:
                pass
        self.streams.append(w)
        buf = self.kern.oled.buf
        alt = bytearray(len(buf))
        t_send = time.ticks_add(time.ticks_ms(), -10000)
        w.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nCache-Control: no-store\r\n"
                b"Connection: close\r\n\r\n")
        try:
            while w in self.streams:
                jetzt = time.ticks_ms()
                if alt != buf or time.ticks_diff(jetzt, t_send) > 2000:
                    alt[:] = buf
                    w.write(alt)
                    await w.drain()
                    t_send = jetzt
                await asyncio.sleep_ms(50)
        finally:
            if w in self.streams:
                self.streams.remove(w)

    async def _dns(self):
        # beantwortet jede Adresse mit der IP des Pico (Anmeldeseite)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind(("0.0.0.0", 53))
            s.setblocking(False)
            ip = bytes([int(x) for x in self.ip.split(".")])
            while True:
                try:
                    d, adr = s.recvfrom(512)
                    i = 12
                    while d[i]:
                        i += d[i] + 1
                    typ_a = d[i + 1:i + 3] == b"\x00\x01"
                    a = d[:2] + b"\x81\x80\x00\x01" + (b"\x00\x01" if typ_a else b"\x00\x00") + b"\x00" * 4 + d[12:i + 5]
                    if typ_a:
                        a += b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04" + ip
                    s.sendto(a, adr)
                except (OSError, IndexError):
                    await asyncio.sleep(0.03)
        finally:
            s.close()

    def bild(self, oled, jetzt, frame):
        if self.phase == "wlan" and self.tor.w:
            self.tor.bild(oled, jetzt, frame)
            return
        if self.dauer:
            ui.titel(oled, "Website", "AN")
            oled.text("WLAN: " + WLAN_NAME, 0, 14)
            oled.text("PW: " + PASSWORT, 0, 24)
            ui.mitte(oled, self.ip, 40)
            ui.zurueck(oled, "Dauerbetrieb")
        elif self.modus == "heim":
            ui.titel(oled, "Heimnetz", "AN")
            ui.mitte(oled, "Gleiches WLAN am", 14)
            ui.mitte(oled, "iPad, Browser:", 24)
            ui.mitte(oled, self.ip, 38)
            ui.zurueck(oled, "Hotspot")
        else:
            ui.titel(oled, "Website", "AN")
            oled.text("WLAN: " + WLAN_NAME, 0, 14)
            oled.text("PW: " + PASSWORT, 0, 24)
            ui.mitte(oled, self.ip, 40)
            ui.zurueck(oled, "Heimnetz")


APP = Web