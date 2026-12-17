# Drucker: Fortschritt eines Klipper-3D-Druckers (Moonraker-Schnittstelle) als Balken oder Kreis.
# Adresse z.B. 192.168.1.50:81 (die Adresse deiner Mainsail/Fluidd-Seite; ohne Port wird 81 genommen).
# WLAN kommt aus der App "Pico-Name" (gespeichert) oder wird hier ausgewaehlt; auch ueber die Website einstellbar.
import gc
import json
import math
import time
import asyncio
import network
import einst
import ui
from app_basis import App, Liste, Texteingabe
from app_pico import PicoName

MENUE = ("Anzeigen", "Datei drucken", "Temperatur", "WLAN waehlen", "Adresse aendern")
# Temperatur-Menue: (Text, Duese, Bett) - None = Auswahl per Drehen
TEMPS = (("Duese einstellen", "extruder", None), ("Bett einstellen", "bed", None),
         ("PLA 205/60", 205, 60), ("PETG 235/80", 235, 80), ("ABS 250/100", 250, 100),
         ("Alles aus", 0, 0))
GRENZE = {"extruder": 300, "bed": 120}
ABFRAGE = "/printer/objects/query?print_stats&display_status&virtual_sdcard&extruder&heater_bed"
STATUS = {"printing": "Druckt", "paused": "Pause", "standby": "Bereit", "complete": "Fertig",
          "error": "Fehler", "cancelled": "Abbruch"}


def quote(s):
    """Prozent-Kodierung fuer URLs (Leerzeichen, Umlaute ...)."""
    return "".join([chr(b) if (48 <= b <= 57 or 65 <= b <= 90 or 97 <= b <= 122 or b in b"-_.~/") else "%%%02X" % b
                    for b in s.encode()])


def dauer(s):
    s = int(s)
    return "%dh%02d" % (s // 3600, s % 3600 // 60) if s >= 3600 else "%dmin" % (s // 60)


class Drucker(App):
    name = "Drucker"
    icon = ui.IC_DRUCKER
    takt = 400
    im_web = True

    def __init__(self):
        self.zustand = "menue"
        self.menue = Liste()
        self.unter = Liste()
        self.cfg = None
        self.d = None
        self.fehl = ""
        self.text = None
        self.w = None
        self.task = None
        self.meldung = ""
        self.meld_bis = 0
        self._ws = ""
        self.ziel = "live"            # wohin es nach dem WLAN-Verbinden geht
        self.busy = False
        self.pfad = ""
        self.datei = ""
        self.fehl_datei = ""
        self.eintraege = []           # [(Anzeige, ist_ordner, Name)]
        self.liste = Liste()
        self.heizer = "extruder"
        self.wert = 0

    @property
    def gross(self):
        """Live-Ansicht nutzt auf dem Farb-Display die ganze 128x128-Leinwand."""
        return self.zustand == "live"

    # ---------- Daten ----------
    def _cfg(self):
        if self.cfg is None:
            self.cfg = self.laden({"a": "", "v": 0})
        return self.cfg

    def start(self):
        self.__init__()
        self._cfg()
        self.task = asyncio.create_task(self._poller())
        if self._verbunden() and self.cfg["a"]:
            self.zustand = "live"

    def stop(self):
        if self.task:
            self.task.cancel()
            self.task = None

    def _verbunden(self):
        try:
            sta = network.WLAN(network.STA_IF)
            return sta.active() and sta.isconnected()
        except OSError:
            return False

    def _melde(self, t):
        self.meldung = t
        self.meld_bis = time.ticks_add(time.ticks_ms(), 1800)

    async def _anfrage(self, methode, pfad, maxlen=6000):
        host, _, port = self.cfg["a"].partition(":")
        r, w = await asyncio.open_connection(host, int(port or 81))
        try:
            w.write(("%s %s HTTP/1.0\r\nHost: %s\r\nContent-Length: 0\r\n\r\n" % (methode, pfad, host)).encode())
            await w.drain()
            roh = b""
            while len(roh) < maxlen:
                blk = await r.read(512)
                if not blk:
                    break
                roh += blk
        finally:
            w.close()
        kopf, _, koerper = roh.partition(b"\r\n\r\n")
        if kopf.split(b" ", 2)[1] != b"200":
            raise OSError("HTTP")
        if b"chunked" in kopf.lower():
            frei, rest = b"", koerper
            while rest:
                zeile, _, rest = rest.partition(b"\r\n")
                n = int(zeile.split(b";")[0] or b"0", 16)
                if not n:
                    break
                frei, rest = frei + rest[:n], rest[n + 2:]
            koerper = frei
        return json.loads(koerper)

    async def _poller(self):
        while True:
            if (self.zustand in ("live", "aktion", "bestaetig", "temp", "temp_wert") and not self.busy
                    and self._verbunden() and self.cfg["a"]):
                try:
                    self.d = await asyncio.wait_for(self._anfrage("GET", ABFRAGE), 6)
                    self.fehl = ""
                except Exception:
                    self.fehl = "Keine Antwort"
            await asyncio.sleep_ms(2500)

    async def _senden(self, pfad, text):
        try:
            await asyncio.wait_for(self._anfrage("POST", pfad), 6)
            self._melde(text)
        except Exception:
            self._melde("Fehlgeschlagen")

    async def _gcode(self, skripte, text):
        try:
            for s in skripte:
                await asyncio.wait_for(self._anfrage("POST", "/printer/gcode/script?script=" + quote(s)), 6)
            self._melde(text)
        except Exception:
            self._melde("Fehlgeschlagen")

    def _werte(self):
        """(Status, Datei, Anteil 0..1, Rest-Sekunden oder None, (Duese ist, soll), (Bett ist, soll))"""
        s = self.d["result"]["status"]
        ps, ds, vs = s.get("print_stats", {}), s.get("display_status", {}), s.get("virtual_sdcard", {})
        p = ds.get("progress") or vs.get("progress") or 0
        p = max(0.0, min(1.0, p))
        z = ps.get("print_duration") or 0
        rest = z * (1 - p) / p if p > 0.02 and z else None
        ex, bd = s.get("extruder", {}), s.get("heater_bed", {})
        return (ps.get("state", "?"), ps.get("filename") or "", p, rest,
                (ex.get("temperature", 0), ex.get("target", 0)), (bd.get("temperature", 0), bd.get("target", 0)))

    # ---------- Bedienung ----------
    def _adresse_fragen(self, dann):
        self.text = Texteingabe("IP:Port", self.cfg["a"], 21, True)
        self._dann, self.zustand = dann, "adresse"

    def _wlan_starten(self, auto):
        self.w = PicoName()
        self.w.start()
        if auto and self.w.cfg["wlan"] and self.w.zustand != "status":
            self.w._suchen("auto")
        self.zustand = "wlan"

    def _gehe(self, ziel):
        """live | dateien | temp - braucht Adresse und WLAN, wird bei Bedarf zuerst erledigt."""
        self.ziel = ziel
        if not self.cfg["a"]:
            self._adresse_fragen(ziel)
        elif not self._verbunden():
            self._wlan_starten(True)
        else:
            self._oeffne(ziel)

    def _oeffne(self, ziel):
        if ziel == "dateien":
            self.pfad = ""
            self._dateien_laden()
        elif ziel == "temp":
            self.zustand, self.liste.i = "temp", 0
        else:
            self.zustand = "live"

    # --- Dateien
    def _dateien_laden(self):
        self.zustand, self.eintraege, self.liste.i = "laden", [], 0
        asyncio.create_task(self._lade_dateien())

    async def _lade_dateien(self):
        self.busy = True
        e, fehler = [], ""
        try:
            gc.collect()
            pfad = "/server/files/directory?path=gcodes" + ("/" + quote(self.pfad) if self.pfad else "")
            res = (await asyncio.wait_for(self._anfrage("GET", pfad, 24000), 10))["result"]
            ordner = sorted([x["dirname"] for x in res.get("dirs", []) if not x["dirname"].startswith(".")])
            dateien = sorted(res.get("files", []), key=lambda f: -f.get("modified", 0))[:50]   # neueste zuerst
            if self.pfad:
                e.append((".. zurueck", True, ".."))
            e += [("/" + n, True, n) for n in ordner]
            e += [(f["filename"], False, f["filename"]) for f in dateien]
        except Exception:
            fehler = "Laden fehlgeschlagen"
        self.busy = False
        gc.collect()
        if self.zustand == "laden":
            self.eintraege, self.fehl_datei, self.zustand = e, fehler, "dateien"

    def _datei_klick(self):
        if not self.eintraege:
            return
        anzeige, ordner, n = self.eintraege[self.liste.i]
        if ordner:
            if n == "..":
                self.pfad = self.pfad.rpartition("/")[0]
            else:
                self.pfad = self.pfad + "/" + n if self.pfad else n
            self._dateien_laden()
        else:
            self.datei = self.pfad + "/" + n if self.pfad else n
            self.zustand, self.unter.i = "datei_best", 0

    # --- Temperatur
    def _ziel_temp(self, heizer):
        try:
            s = self.d["result"]["status"]
            return int(s["extruder" if heizer == "extruder" else "heater_bed"].get("target") or 0)
        except (KeyError, TypeError):
            return 0

    def _ist(self, heizer):
        try:
            s = self.d["result"]["status"]
            return round(s["extruder" if heizer == "extruder" else "heater_bed"]["temperature"])
        except (KeyError, TypeError):
            return None

    def _heizen(self, duese, bett):
        asyncio.create_task(self._gcode(["M104 S%d" % duese, "M140 S%d" % bett], "Temperatur gesetzt"))

    def _temp_klick(self):
        text, d, b = TEMPS[self.liste.i]
        if b is None:
            self.heizer = d
            self.wert = self._ziel_temp(d) or (200 if d == "extruder" else 60)
            self.zustand = "temp_wert"
        else:
            self._heizen(d, b)

    def _aktionen(self):
        if self.zustand == "bestaetig":
            return ["Nein", "Ja, abbrechen"]
        if self.zustand == "datei_best":
            return ["Druck starten", "Zurueck"]
        if self.d and self._werte()[0] in ("printing", "paused"):
            return ["Fortsetzen" if self._werte()[0] == "paused" else "Pause", "Abbrechen", "Temperatur", "Zurueck"]
        return ["Datei drucken", "Temperatur", "Zurueck"]

    def dreh(self, r):
        z = self.zustand
        if z == "menue":
            self.menue.dreh(r, len(MENUE))
        elif z == "adresse":
            self.text.dreh(r)
        elif z == "wlan":
            self.w.dreh(r)
        elif z == "live":
            self.cfg["v"] = 0 if self.cfg["v"] else 1
            self.speichern(self.cfg)
        elif z == "dateien":
            self.liste.dreh(r, max(1, len(self.eintraege)))
        elif z == "temp":
            self.liste.dreh(r, len(TEMPS))
        elif z == "temp_wert":
            self.wert = max(0, min(GRENZE[self.heizer], self.wert + 5 * r))
        elif z in ("aktion", "bestaetig", "datei_best"):
            self.unter.dreh(r, len(self._aktionen()))

    def klick(self):
        z = self.zustand
        if z == "menue":
            i = self.menue.i
            if i == 0:
                self._gehe("live")
            elif i == 1:
                self._gehe("dateien")
            elif i == 2:
                self._gehe("temp")
            elif i == 3:
                self._wlan_starten(False)
            else:
                self._adresse_fragen("menue")
        elif z == "adresse":
            if self.text.klick():
                self.cfg["a"] = self.text.text.strip()
                self.speichern(self.cfg)
                self.zustand = "menue"
                if self._dann != "menue":
                    self._gehe(self._dann)
        elif z == "wlan":
            self.w.klick()
        elif z == "live":
            if self.d:
                self.zustand, self.unter.i = "aktion", 0
            else:
                self._melde("Keine Daten")
        elif z == "aktion":
            a = self._aktionen()[self.unter.i]
            self.zustand = "live"
            if a in ("Pause", "Fortsetzen"):
                asyncio.create_task(self._senden("/printer/print/" + ("resume" if a == "Fortsetzen" else "pause"), "Gesendet"))
            elif a == "Abbrechen":
                self.zustand, self.unter.i = "bestaetig", 0
            elif a == "Temperatur":
                self._oeffne("temp")
            elif a == "Datei drucken":
                self._oeffne("dateien")
        elif z == "bestaetig":
            if self.unter.i == 1:
                asyncio.create_task(self._senden("/printer/print/cancel", "Abgebrochen"))
            self.zustand = "live"
        elif z == "dateien":
            self._datei_klick()
        elif z == "datei_best":
            if self.unter.i == 0:
                asyncio.create_task(self._senden("/printer/print/start?filename=" + quote(self.datei), "Druck gestartet"))
                self.zustand = "live"
            else:
                self.zustand = "dateien"
        elif z == "temp":
            self._temp_klick()
        elif z == "temp_wert":
            if self.heizer == "extruder":
                asyncio.create_task(self._gcode(["M104 S%d" % self.wert], "Duese %d C" % self.wert))
            else:
                asyncio.create_task(self._gcode(["M140 S%d" % self.wert], "Bett %d C" % self.wert))
            self.zustand = "temp"

    def lang(self):
        z = self.zustand
        if z == "menue":
            return False
        if z == "wlan":
            if not self.w.lang():
                self.zustand = "menue"
        elif z == "bestaetig":
            self.zustand = "aktion"
        elif z == "aktion":
            self.zustand = "live"
        elif z == "datei_best":
            self.zustand = "dateien"
        elif z == "temp_wert":
            self.zustand = "temp"
        elif z == "dateien" and self.pfad:
            self.pfad = self.pfad.rpartition("/")[0]
            self._dateien_laden()
        else:
            self.zustand = "menue"
        return True

    def tick(self, jetzt):
        if self.zustand == "wlan":
            self.w.tick(jetzt)
            if self.w.zustand == "status":
                if self.cfg["a"]:
                    self._oeffne(self.ziel)
                else:
                    self.zustand = "menue"
                    self._melde("Adresse fehlt")

    # ---------- Anzeige ----------
    def _ring(self, o, p, cx, cy, r):
        o.ellipse(cx, cy, r, r, 1)
        o.ellipse(cx, cy, r - 5, r - 5, 1)
        for k in range(0, int(360 * p) + 1, 3):
            a = math.radians(k - 90)
            c, s = math.cos(a), math.sin(a)
            o.line(cx + int(c * (r - 5)), cy + int(s * (r - 5)), cx + int(c * r), cy + int(s * r), 1)

    def _live(self, o):
        dy = (o.height - 64) // 2                          # auf der grossen Leinwand Meldungen mittig
        if not self._verbunden():
            ui.titel(o, "Drucker")
            ui.farbe(o, 1)
            ui.mitte(o, "Kein WLAN", 24 + dy)
            return "Zurueck"
        if not self.d:
            ui.titel(o, "Drucker")
            ui.farbe(o, 2)
            ui.mitte(o, self.fehl or "Lade...", 24 + dy)
            ui.farbe(o, 5)
            ui.mitte(o, self.cfg["a"][:16], 36 + dy)
            return ""
        st, datei, p, rest, ex, bd = self._werte()
        ui.titel(o, STATUS.get(st, st)[:9], "!" if self.fehl else "")
        e = "D%d/%d" % (round(ex[0]), round(ex[1]))
        b = "B%d/%d" % (round(bd[0]), round(bd[1]))
        r = "Rest " + dauer(rest) if rest else ""
        farbe = 4 if st == "printing" else 2 if st == "paused" else 1 if st == "error" else 5
        if o.height > 64:                                  # grosse Ansicht: mehr Werte auf einen Blick
            if self.cfg["v"]:                              # Kreis
                ui.farbe(o, farbe)
                self._ring(o, p, 64, 38, 28)
                t = "%d%%" % round(p * 100)
                ui.farbe(o, 9)
                o.text(t, 64 - len(t) * 4, 34)
            else:                                          # Balken
                ui.farbe(o, 9)
                t = "%d%%" % round(p * 100)
                o.text(t, 64 - len(t) * 4, 14)
                ui.farbe(o, 11)
                o.rect(0, 26, 128, 20, 1)
                ui.farbe(o, farbe)
                o.fill_rect(2, 28, int(124 * p), 16, 1)
            ui.farbe(o, 13)
            o.text(datei[:16], 0, 74)
            ui.farbe(o, 1)
            o.text("Duese %3d/%d" % (round(ex[0]), round(ex[1])), 0, 86)
            ui.farbe(o, 2)
            o.text("Bett   %3d/%d" % (round(bd[0]), round(bd[1])), 0, 97)
            ui.farbe(o, 5)
            o.text(r[:16] if r else "Rest: -", 0, 108)
            return "Aktion" if st in ("printing", "paused") else ""
        if self.cfg["v"]:                                  # Kreis
            cx, cy = 28, 36
            ui.farbe(o, farbe)
            self._ring(o, p, cx, cy, 22)
            t = "%d%%" % round(p * 100)
            ui.farbe(o, 9)
            o.text(t, cx - len(t) * 4, cy - 4)
            ui.farbe(o, 1)
            o.text(e, 56, 14)
            ui.farbe(o, 2)
            o.text(b, 56, 25)
            ui.farbe(o, 5)
            o.text(r[:9], 56, 36)
            ui.farbe(o, 13)
            o.text(datei[:9], 56, 46)
        else:                                              # Balken
            ui.farbe(o, 13)
            o.text(datei[:16], 0, 11)
            ui.farbe(o, 11)
            o.rect(0, 21, 128, 12, 1)
            ui.farbe(o, farbe)
            o.fill_rect(2, 23, int(124 * p), 8, 1)
            ui.farbe(o, 9)
            o.text("%d%% %s" % (round(p * 100), r), 0, 36)
            ui.farbe(o, 1)
            o.text("%s %s" % (e, b), 0, 46)
        return "Aktion" if st in ("printing", "paused") else ""

    def bild(self, o, jetzt, frame):
        z = self.zustand
        if z == "adresse":
            self.text.bild(o)
            ui.zurueck(o, "Wahl")
            return
        if z == "wlan":
            self.w.bild(o, jetzt, frame)
            return
        a = "OK"
        if time.ticks_diff(self.meld_bis, jetzt) > 0:
            ui.titel(o, "Drucker")
            ui.mitte(o, self.meldung[:16], 28)
            a = ""
        elif z == "menue":
            ui.titel(o, "Drucker")
            self.menue.zeichnen(o, list(MENUE), zeilen=4)
        elif z == "live":
            a = self._live(o)
        elif z == "laden":
            ui.titel(o, "Dateien")
            ui.mitte(o, "Lade" + "." * ((frame // 2) % 4), 28)
            a = ""
        elif z == "dateien":
            ui.titel(o, ("/" + self.pfad)[-16:] if self.pfad else "Dateien")
            namen = [e[0][:-6] if e[0].endswith(".gcode") else e[0] for e in self.eintraege]
            self.liste.zeichnen(o, [n[:15] for n in namen] or [self.fehl_datei or "(keine Dateien)"], zeilen=4)
            a = "Waehlen"
        elif z == "temp":
            ui.titel(o, "Temperatur")
            self.liste.zeichnen(o, [e[0] for e in TEMPS], zeilen=4)
        elif z == "temp_wert":
            ui.titel(o, "Duese" if self.heizer == "extruder" else "Bett")
            ui.mitte(o, "%d C" % self.wert, 22)
            ist = self._ist(self.heizer)
            ui.mitte(o, "ist %d" % ist if ist is not None else "", 36)
            a = "Setzen"
        else:
            ui.titel(o, {"bestaetig": "Abbrechen?", "datei_best": self.datei[-16:]}.get(z, "Druck"))
            self.unter.zeichnen(o, self._aktionen(), zeilen=4)
        ui.zurueck(o, a)

    # ---------- Website ----------
    def web_status(self):
        c = self._cfg()
        info = "Adresse: " + (c["a"] or "keine")
        if self.d:
            try:
                st, datei, p, rest, ex, bd = self._werte()
                info = "%s %d%% %s" % (STATUS.get(st, st), round(p * 100), datei)
            except (KeyError, TypeError):
                pass
        w = [e["s"] for e in einst.pico_laden()["wlan"]]
        return {"info": info + (" | WLAN: " + ", ".join(w) if w else ""),
                "felder": [("Drucker-Adresse (IP:Port)", "adr"), ("WLAN-Name", "ws"), ("WLAN-Passwort", "wp")]}

    def web_befehl(self, c, a):
        a = a.strip()
        if c == "adr":
            self._cfg()["a"] = a
            self.d = None
            self.speichern(self.cfg)
        elif c == "ws":
            self._ws = a
        elif c == "wp" and self._ws:
            p = einst.pico_laden()
            p["wlan"] = ([{"s": self._ws, "p": a}] + [e for e in p["wlan"] if e["s"] != self._ws])[:einst.MAX_WLAN]
            einst.pico_sichern(p)
            self._ws = ""


APP = Drucker