# Netz-Info: verbindet sich mit dem im Router gespeicherten WLAN und zeigt alles dazu an.
# Drehen = Seite wechseln. Klick auf "Internet-Test" = Test starten.
import gc
import os
import socket
import time
import network
import speicher
import ui
from machine import ADC
from app_basis import App, funk_aus

SEITEN = ("Verbindung", "IP-Adresse", "DNS / Maske", "MAC", "Internet-Test", "System")


def temperatur():
    try:
        return 27 - (ADC(4).read_u16() * 3.3 / 65535 - 0.706) / 0.001721
    except Exception:
        return None


def mac_text(m):
    h = "".join("%02X" % b for b in m)
    return ":".join(h[i:i + 2] for i in range(0, 12, 2))


class NetInfo(App):
    name = "Netz-Info"
    icon = ui.IC_INFO

    def start(self):
        self.seite = 0
        self.sta = None
        self.test = None
        self.laeuft = False
        self.gezeigt = False
        self.zustand = "keins"
        self.cfg = speicher.lesen("app_router.json") or {}
        self._verbinden()

    def _verbinden(self):
        if not self.cfg.get("ssid"):
            self.zustand = "keins"
            return
        funk_aus()
        sta = network.WLAN(network.STA_IF)
        sta.active(True)
        try:
            sta.config(pm=0xa11140)
        except (OSError, ValueError):
            pass
        sta.connect(self.cfg["ssid"], self.cfg.get("pw", ""))
        self.sta = sta
        self.zustand = "verbinde"
        self.seit = time.ticks_ms()

    def stop(self):
        funk_aus()

    def dreh(self, richtung):
        self.seite = (self.seite + richtung) % len(SEITEN)

    def klick(self):
        if self.zustand in ("fehler", "keins"):
            self.cfg = speicher.lesen("app_router.json") or {}
            self._verbinden()
        elif SEITEN[self.seite] == "Internet-Test" and self.zustand == "da":
            self.test, self.laeuft, self.gezeigt = None, True, False

    def tick(self, jetzt):
        if self.zustand == "verbinde":
            if self.sta.isconnected():
                self.zustand = "da"
            elif self.sta.status() < 0 or time.ticks_diff(jetzt, self.seit) > 20000:
                self.zustand = "fehler"
        elif self.laeuft and self.gezeigt:          # erst "Teste..." zeigen, dann messen
            self.test = self._messen()
            self.laeuft = False

    def _messen(self):
        try:
            t = time.ticks_ms()
            adr = socket.getaddrinfo("example.com", 80)[0][-1]
            dns = time.ticks_diff(time.ticks_ms(), t)
        except OSError as e:
            return ("DNS Fehler", str(e.args[0]) if e.args else "")
        s = socket.socket()
        try:
            s.settimeout(5)
            t = time.ticks_ms()
            s.connect(adr)
            return ("ok", "DNS %dms TCP %dms" % (dns, time.ticks_diff(time.ticks_ms(), t)))
        except OSError as e:
            return ("Kein Netz", str(e.args[0]) if e.args else "")
        finally:
            s.close()

    # ---------- Anzeige ----------
    def _system(self, oled):
        gc.collect()
        try:
            v = os.statvfs("/")
            flash = v[0] * v[3] // 1024
        except OSError:
            flash = 0
        t = temperatur()
        oled.text("RAM frei %dkB" % (gc.mem_free() // 1024), 0, 12)
        oled.text("Flash %d kB" % flash, 0, 22)
        oled.text("Temp %s C" % ("-" if t is None else "%.1f" % t), 0, 33)
        oled.text("SD-Karte: " + ("ja" if speicher.sd_aktiv else "nein"), 0, 43)

    def _paar(self, oled, a, b):
        oled.text(a[0], 0, 12)
        oled.text(a[1][:16], 0, 22)
        oled.text(b[0], 0, 33)
        oled.text(b[1][:16], 0, 43)

    def bild(self, oled, jetzt, frame):
        s = SEITEN[self.seite]
        ui.titel(oled, "Netz-Info", "%d/%d" % (self.seite + 1, len(SEITEN)))
        aktion = ""
        if s == "System":
            self._system(oled)
        elif self.zustand != "da":
            text = {"keins": ("Erst im Router", "WLAN waehlen"), "verbinde": ("Verbinde...", self.cfg.get("ssid", "")),
                    "fehler": ("Verbinden", "fehlgeschlagen")}[self.zustand]
            ui.mitte(oled, text[0], 20)
            ui.mitte(oled, text[1][:16], 32)
            aktion = "Neu" if self.zustand != "verbinde" else ""
        else:
            ip, maske, gw, dns = self.sta.ifconfig()
            if s == "Verbindung":
                try:
                    rssi = "%d dBm" % self.sta.status("rssi")
                except (OSError, ValueError):
                    rssi = "?"
                try:
                    kanal = "%d" % self.sta.config("channel")
                except (OSError, ValueError):
                    kanal = "?"
                self._paar(oled, ("Netz", self.cfg["ssid"]), ("Signal " + rssi, "Kanal " + kanal))
            elif s == "IP-Adresse":
                self._paar(oled, ("IP-Adresse", ip), ("Gateway", gw))
            elif s == "DNS / Maske":
                self._paar(oled, ("DNS-Server", dns), ("Netzmaske", maske))
            elif s == "MAC":
                m = mac_text(self.sta.config("mac"))
                oled.text("MAC-Adresse", 0, 12)
                oled.text(m[:8], 0, 22)
                oled.text(m[9:], 0, 33)
            else:
                aktion = "Test"
                if self.laeuft:
                    ui.mitte(oled, "Teste...", 26)
                    self.gezeigt = True
                elif self.test is None:
                    ui.mitte(oled, "Klick = Test", 26)
                else:
                    ui.mitte(oled, self.test[0], 18)
                    ui.mitte(oled, self.test[1][:16], 32)
                    if self.test[1].startswith("DNS ") and "TCP" in self.test[1]:
                        ui.mitte(oled, "example.com", 44)
        ui.zurueck(oled, aktion)


APP = NetInfo
