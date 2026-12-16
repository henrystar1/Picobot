# Mein WLAN: zentrale Stelle fuer WLAN und Namen. Gib dem Pico einen Namen und lass ihn in dein WLAN. Der Name erscheint im Router
# (Geraeteliste) und die WLAN-Daten bleiben gespeichert. Beim naechsten Mal: "Verbinden".
import time
import network
import einst
import netz
import ui
from app_basis import App, Liste, Texteingabe, funk_aus, sauber
from app_wlan import scannen

MENUE = ("Verbinden", "Netz hinzufuegen", "Gespeichert", "Name aendern", "Auto-Connect")
SAVED_AKT = ("Verbinden", "Loeschen")
FEHLER = {-1: "Verbindung scheitert", -2: "Netz nicht gefunden", -3: "Passwort falsch"}


class PicoName(App):
    name = "Mein WLAN"
    icon = ui.IC_NAME
    takt = 100

    def __init__(self):
        self.zustand = "menue"
        self.menue = Liste()
        self.liste = Liste()
        self.unter = Liste()
        self.cfg = None
        self.text = None
        self._cb = None
        self._zur = "menue"
        self.netze = []
        self.modus = "auto"
        self.gezeigt = False
        self.seit = 0
        self.fehler = ""
        self.meldung = ""
        self.meld_bis = 0
        self.ssid = ""
        self.sta = None

    # ---------- Ablauf ----------
    def start(self):
        self.__init__()
        self.cfg = einst.pico_laden()
        self.sta = network.WLAN(network.STA_IF)
        try:
            if self.sta.active() and self.sta.isconnected():
                self.zustand = "status"
        except OSError:
            pass

    def stop(self):                    # Verbindung bleibt bestehen, damit der Pico im WLAN sichtbar bleibt
        self.zustand = "menue"

    def _melde(self, t):
        self.meldung = t
        self.meld_bis = time.ticks_add(time.ticks_ms(), 1800)

    def _sichern(self):
        einst.pico_sichern(self.cfg)

    def _name_fragen(self, titel, start, callback, zurueck, maxlen=20, passwort=False):
        self.text = Texteingabe(titel, start, maxlen, passwort)
        self._cb, self._zur, self.zustand = callback, zurueck, "name"

    def _suchen(self, modus):
        self.modus, self.gezeigt, self.zustand = modus, False, "suche"
        self.meld_bis = 0

    def _netz_speichern(self, ssid, pw):
        einst.netz_merken(ssid, pw)
        self.cfg = einst.pico_laden()

    def _verbinden(self, ssid, pw):
        funk_aus()
        einst.hostname_setzen()
        self.sta = network.WLAN(network.STA_IF)
        self.sta.active(True)
        try:
            self.sta.config(pm=0xa11140)
        except (OSError, ValueError):
            pass
        self.sta.connect(ssid, pw)
        self.ssid, self.seit, self.zustand = ssid, time.ticks_ms(), "verbinden"

    # ---------- Bedienung ----------
    def dreh(self, r):
        z = self.zustand
        if z == "menue":
            self.menue.dreh(r, len(MENUE))
        elif z == "name":
            self.text.dreh(r)
        elif z == "netze":
            self.liste.dreh(r, len(self.netze))
        elif z == "gespeichert":
            self.liste.dreh(r, max(1, len(self.cfg["wlan"])))
        elif z == "gesp_akt":
            self.unter.dreh(r, 2)

    def klick(self):
        z = self.zustand
        if z == "menue":
            i = self.menue.i
            if i == 0:
                if not self.cfg["wlan"]:
                    self._melde("Erst Netz hinzufuegen")
                else:
                    self._suchen("auto")
            elif i == 1:
                self._suchen("neu")
            elif i == 2:
                self.zustand, self.liste.i = "gespeichert", 0
            elif i == 3:
                self._name_fragen("Name des Pico", self.cfg["name"], self._name_neu, "menue")
            else:
                netz.N.auto = not netz.N.auto
                einst.auto_setzen(netz.N.auto)
                if hasattr(self, "kern") and self.kern:
                    self.kern.einst["n"] = 1 if netz.N.auto else 0
        elif z == "name":
            if self.text.klick():
                self._cb(self.text.text.strip())
        elif z == "netze":
            n = self.netze[self.liste.i]
            if n[2]:
                self._name_fragen("Passwort", "", lambda p: self._neu(n[0], p), "netze", 40, True)
            else:
                self._neu(n[0], "")
        elif z == "gespeichert":
            if self.cfg["wlan"]:
                self.zustand, self.unter.i = "gesp_akt", 0
        elif z == "gesp_akt":
            e = self.cfg["wlan"][self.liste.i]
            if self.unter.i == 0:
                self._verbinden(e["s"], e["p"])
            else:
                del self.cfg["wlan"][self.liste.i]
                self._sichern()
                self.zustand, self.liste.i = "gespeichert", 0
        elif z == "status":
            funk_aus()
            netz.N.pausieren(time.ticks_ms())      # bewusst getrennt: nicht gleich wieder verbinden
            self.zustand = "menue"
        elif z == "fehler":
            self.zustand = "menue"

    def _neu(self, ssid, pw):
        self._netz_speichern(ssid, pw)
        self._verbinden(ssid, pw)

    def _name_neu(self, n):
        self.cfg["name"] = sauber(n, 20)
        self._sichern()
        funk_aus()                       # neuer Name gilt beim naechsten Verbinden
        self.zustand = "menue"
        self._melde("Name: " + einst.host(n))

    def lang(self):
        z = self.zustand
        if z == "menue":
            return False
        if z == "name":
            self.zustand = self._zur
        elif z == "gesp_akt":
            self.zustand = "gespeichert"
        elif z in ("netze", "gespeichert", "suche", "status", "fehler"):
            self.zustand = "menue"
        else:                              # verbinden: abbrechen
            funk_aus()
            self.zustand = "menue"
        return True

    def tick(self, jetzt):
        z = self.zustand
        if z == "suche" and self.gezeigt:
            try:
                self.netze = scannen()
            except OSError as e:
                self.netze = []
                self.fehler = str(e)
            if self.modus == "neu":
                self.zustand, self.liste.i = "netze", 0
                if not self.netze:
                    self.zustand = "menue"
                    self._melde("Kein Netz gefunden")
            else:
                for n in self.netze:                      # staerkstes bekanntes Netz zuerst
                    for e in self.cfg["wlan"]:
                        if e["s"] == n[0]:
                            self._verbinden(e["s"], e["p"])
                            return
                self.zustand = "menue"
                self._melde("Kein bekanntes Netz")
        elif z == "verbinden":
            if self.sta.isconnected():
                self.zustand = "status"
                return
            st = self.sta.status()
            if (isinstance(st, int) and st < 0) or time.ticks_diff(jetzt, self.seit) > 20000:
                self.fehler = FEHLER.get(st, "Zeit abgelaufen")
                funk_aus()
                self.zustand = "fehler"

    # ---------- Anzeige ----------
    def bild(self, oled, jetzt, frame):
        z = self.zustand
        if z == "name":
            self.text.bild(oled)
            ui.zurueck(oled, "Wahl")
            return
        aktion = "OK"
        if time.ticks_diff(self.meld_bis, jetzt) > 0:
            ui.titel(oled, "Pico-Name")
            ui.mitte(oled, self.meldung[:16], 28)
            aktion = ""
        elif z == "menue":
            ui.titel(oled, einst.host(self.cfg["name"])[:11])
            m = list(MENUE)
            m[4] = "Auto: " + ("an" if netz.N.auto else "aus")
            self.menue.zeichnen(oled, m, zeilen=4)
        elif z == "suche":
            ui.titel(oled, "WLAN")
            ui.mitte(oled, "Suche" + "." * ((frame // 3) % 4), 28)
            self.gezeigt = True
            aktion = ""
        elif z == "netze":
            ui.titel(oled, "Netz waehlen", "%d" % len(self.netze))
            self.liste.zeichnen(oled, [("*" if n[2] else " ") + n[0] for n in self.netze], zeilen=4)
        elif z == "gespeichert":
            ui.titel(oled, "Gespeichert", "%d" % len(self.cfg["wlan"]))
            self.liste.zeichnen(oled, [e["s"] for e in self.cfg["wlan"]] or ["(leer)"], zeilen=4)
        elif z == "gesp_akt":
            ui.titel(oled, self.cfg["wlan"][self.liste.i]["s"][:16])
            self.unter.zeichnen(oled, list(SAVED_AKT), zeilen=4)
        elif z == "verbinden":
            ui.titel(oled, "Verbinde")
            ui.mitte(oled, self.ssid[:16], 20)
            ui.mitte(oled, "." * (1 + (frame // 3) % 6), 34)
            aktion = ""
        elif z == "status":
            ui.titel(oled, "Im WLAN")
            oled.text(self._essid()[:16], 0, 14)
            oled.text(self.sta.ifconfig()[0][:16], 0, 25)
            oled.text(einst.host(self.cfg["name"])[:16], 0, 36)
            aktion = "Trennen"
        else:
            ui.titel(oled, "Fehler")
            ui.mitte(oled, self.fehler[:16], 24)
            aktion = "OK"
        ui.zurueck(oled, aktion)

    def _essid(self):
        try:
            return str(self.sta.config("essid"))
        except (OSError, ValueError):
            return self.ssid or "?"


APP = PicoName