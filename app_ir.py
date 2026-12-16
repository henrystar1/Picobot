# Infrarot: Signale lernen und benennen, Fernbedienungen mit eigenen Tasten bauen und senden.
# Nutzt das unveraenderte ir.py. Alles ist auch ueber die Website (Web-Steuerung) bedienbar.
#
# Daten:  ir_codes.json     = Signal-Bibliothek (von ir.py)
#         ir_fb.json        = Liste der Fernbedienungen (Name + Tastennamen)
#         ir_fb_<nr>.json   = die Tasten einer Fernbedienung (jede Taste traegt ihr eigenes Signal)
import os
import time
import ui
import speicher
import ir as irmod
from ir import Infrarot
from app_basis import App, Liste, Texteingabe, sauber

MENUE = ("Lernen", "Fernbedienung", "Signale", "Einstellungen")
SIG_AKT = ("Senden", "Wiederholungen", "Umbenennen", "Loeschen")
TASTE_AKT = ("Neu lernen", "Umbenennen", "Nach oben", "Loeschen")
TASTE_NEU = ("Direkt lernen", "Vorlagenname", "Aus Signalliste")
# Vorlagen fuer neue Fernbedienungen: der Assistent fragt die Tasten der Reihe nach ab
_NAV = ("Hoch", "Links", "OK", "Rechts", "Runter")
VORLAGEN = (
    ("Leer", ()),
    ("TV", ("Power", "Quelle", "Mute", "Vol+", "Vol-", "Ch+", "Ch-") + _NAV +
     ("Menu", "Zurueck", "Home", "Info", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0")),
    ("Beamer", ("Power", "Quelle", "Mute", "Vol+", "Vol-") + _NAV + ("Menu", "Zurueck", "Play", "Pause", "Stop")),
    ("Klima", ("Power", "Temp+", "Temp-", "Modus", "Luefter", "Swing", "Timer", "Eco")),
    ("Licht/LED", ("An", "Aus", "Heller", "Dunkler", "Rot", "Gruen", "Blau", "Weiss", "Blitz", "Fade")),
)
STANDARDNAMEN = ("Power", "Quelle", "Mute", "Vol+", "Vol-", "Ch+", "Ch-", "Hoch", "Runter", "Links", "Rechts", "OK",
                 "Menu", "Zurueck", "Home", "Info", "Play", "Pause", "Stop", "Vor", "Rueck", "An", "Aus", "Heller",
                 "Dunkler", "Modus", "Timer", "Temp+", "Temp-", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9")
PAUSE_MS = 1200                  # nach einer gelernten Taste so lange nichts annehmen (Taste noch gedrueckt)
TRAEGER = (38000, 36000, 40000)                              # Traegerfrequenz in Hz
STAERKE = ((21845, "1/3"), (32768, "1/2"), (10923, "1/6"))   # Anteil "an" je Takt (1/2 = mehr Licht)
FB_INDEX = "ir_fb.json"
MAX_FB = 8
MAX_TASTEN = 40


def datei_weg(name):
    for pfad in (speicher._pfad(name), name):
        try:
            os.remove(pfad)
        except OSError:
            pass


class IrApp(App):
    name = "Infrarot"
    icon = ui.IC_IR
    im_web = True

    def __init__(self):
        self.ir = None
        self.zustand = "menue"
        self.menue = Liste()
        self.liste = Liste()
        self.unter = Liste()
        self.meldung = ""
        self.meld_bis = 0
        self.text = None
        self._cb = None
        self._zur = "menue"
        self.fb = {"next": 1, "liste": []}
        self.fid = None
        self.tasten = []
        self.bearbeiten = False
        self.ti = 0
        self.cfg = {"t": 0, "s": 0}
        self.lern = None                 # Assistent: {"namen": [...], "k": 0, "neu": 0, "pause": 0, "ok": 0}
        self.lern_modus = "bib"          # "bib" = Signal in die Bibliothek, "taste" = direkt als Taste

    # ---------- Hardware und Daten ----------
    def _hw(self):
        if self.ir is None:
            self.cfg = self.laden({"t": 0, "s": 0})
            self._anwenden()
            self.fb = speicher.lesen(FB_INDEX) or {"next": 1, "liste": []}
            self.ir = Infrarot()
        return self.ir

    def _anwenden(self):
        irmod.TRAEGER = TRAEGER[self.cfg["t"] % 3]
        irmod.DUTY = STAERKE[self.cfg["s"] % 3][0]

    def _fb_nach_id(self, i):
        for e in self.fb["liste"]:
            if e["id"] == i:
                return e
        return None

    def _tasten_laden(self, i):
        d = speicher.lesen("ir_fb_%d.json" % i)
        return d["b"] if d else []

    def _tasten_sichern(self, i, tasten):
        speicher.schreiben("ir_fb_%d.json" % i, {"b": tasten})
        e = self._fb_nach_id(i)
        if e is not None:
            e["t"] = [t["n"] for t in tasten]
        speicher.schreiben(FB_INDEX, self.fb)

    def _fb_neu(self, name):
        if len(self.fb["liste"]) >= MAX_FB:
            return None
        i = self.fb["next"]
        self.fb["next"] = i + 1
        self.fb["liste"].append({"id": i, "n": sauber(name), "t": []})
        self._tasten_sichern(i, [])
        return i

    def _fb_loeschen(self, i):
        self.fb["liste"] = [e for e in self.fb["liste"] if e["id"] != i]
        datei_weg("ir_fb_%d.json" % i)
        speicher.schreiben(FB_INDEX, self.fb)

    def _fb_umbenennen(self, i, name):
        e = self._fb_nach_id(i)
        if e is not None:
            e["n"] = sauber(name)
            speicher.schreiben(FB_INDEX, self.fb)

    def _taste_neu(self, i, tasten, name, code):
        if len(tasten) >= MAX_TASTEN:
            return False
        tasten.append({"n": sauber(name), "c": dict(code)})
        self._tasten_sichern(i, tasten)
        return True

    def _code_aus_letztem(self):
        """Das empfangene Signal als kompakten Code (ohne Anzeigetext) fuer eine Taste."""
        s = self.ir.letztes
        return {"p": s["p"], "c": s["c"], "r": s["r"], "w": s.get("w", 0), "wt": s.get("wt"), "wg": s.get("wg")}

    def _taste_setzen(self, name, code):
        """Taste mit diesem Namen neu belegen oder anhaengen (self.fid / self.tasten)."""
        for t in self.tasten:
            if t["n"] == name:
                t["c"] = dict(code)
                break
        else:
            if len(self.tasten) >= MAX_TASTEN:
                return False
            self.tasten.append({"n": name, "c": dict(code)})
        self._tasten_sichern(self.fid, self.tasten)
        return True

    def _vorlage(self, name):
        for n, tasten in VORLAGEN:
            if n == name:
                return list(tasten)
        return []

    def _wiz_start(self, fid, namen, bis_voll=True):
        """Assistent: lernt die Tasten 'namen' nacheinander von der Original-Fernbedienung."""
        ir = self._hw()
        if not namen or self._fb_nach_id(fid) is None:
            return False
        ir.letztes = None
        if not ir.start():
            self._melde("IR geht nicht")
            return False
        self.fid = fid
        self.tasten = self._tasten_laden(fid)
        self.lern = {"namen": list(namen), "k": 0, "neu": 0, "pause": 0, "ok": 0}
        self.zustand = "wiz"
        return True

    def _wiz_weiter(self, schritt):
        w = self.lern
        w["k"] = max(0, w["k"] + schritt)
        if w["k"] >= len(w["namen"]):
            self._wiz_ende()
        else:
            self.ir.stop()
            self.ir.letztes = None
            self.ir.start()
            w["pause"] = 0

    def _wiz_erhalten(self):
        w = self.lern
        name = w["namen"][w["k"]]
        if not self._taste_setzen(name, self._code_aus_letztem()):
            self._melde("Zu viele Tasten")
            self._wiz_ende()
            return
        w["neu"] += 1
        w["k"] += 1
        jetzt = time.ticks_ms()
        w["ok"] = time.ticks_add(jetzt, 900)
        self.ir.stop()
        self.ir.letztes = None
        if w["k"] >= len(w["namen"]):
            self._wiz_ende()
        else:
            w["pause"] = time.ticks_add(jetzt, PAUSE_MS)

    def _wiz_ende(self):
        w, self.lern = self.lern, None
        if self.ir:
            self.ir.stop()
            self.ir.letztes = None
        if w and w["neu"]:
            self._melde("%d Tasten gelernt" % w["neu"] if w["neu"] > 1 else "Taste gelernt")
        if self.fid is not None and self._fb_nach_id(self.fid) is not None:
            self._fb_oeffnen(self.fid)
        else:
            self.zustand = "menue"

    def _signal_suchen(self, name):
        for c in self.ir.codes:
            if c["n"] == name:
                return c
        return None

    def _standardname(self):
        namen = [c["n"] for c in self.ir.codes]
        n = 1
        while "Signal %d" % n in namen:
            n += 1
        return "Signal %d" % n

    # ---------- Start / Stop ----------
    def start(self):
        self.__init__()
        self._hw()

    def stop(self):
        if self.ir:
            self.ir.stop()
        self.lern = None
        self.zustand = "menue"

    def _melde(self, text):
        self.meldung = text
        self.meld_bis = time.ticks_add(time.ticks_ms(), 1500)

    def _senden(self, code):
        self._melde("Gesendet" if self.ir.senden(code) else "Fehler")

    def _lernen(self, modus="bib"):
        ir = self._hw()
        ir.letztes = None
        self.lern_modus = modus
        if ir.start():
            self.zustand = "lernen"
        else:
            self._melde("IR geht nicht")

    def _name_fragen(self, titel, start, callback, zurueck, maxlen=14):
        self.text = Texteingabe(titel, start, maxlen)
        self._cb = callback
        self._zur = zurueck
        self.zustand = "name"

    def _fb_oeffnen(self, i):
        self.fid = i
        self.tasten = self._tasten_laden(i)
        self.zustand, self.liste.i, self.bearbeiten = "fb", 0, False

    # ---------- Bedienung ----------
    def _namen_fb(self):
        return [e["n"] for e in self.fb["liste"]] + ["+ Neue Fernb."]

    def _eintraege_fb(self):
        return [t["n"] for t in self.tasten] + ["+ Taste", "Fertig" if self.bearbeiten else "Bearbeiten",
                                                "Umbenennen", "Fernb. loeschen"]

    def dreh(self, richtung):
        z = self.zustand
        if z == "menue":
            self.menue.dreh(richtung, len(MENUE))
        elif z == "name":
            self.text.dreh(richtung)
        elif z == "signale" or z == "taste_sig":
            self.liste.dreh(richtung, max(1, len(self.ir.codes)))
        elif z == "wiz":
            self._wiz_weiter(1 if richtung > 0 else -1)
        elif z == "vorlage":
            self.unter.dreh(richtung, len(VORLAGEN))
        elif z == "taste_neu":
            self.unter.dreh(richtung, len(TASTE_NEU))
        elif z == "namen_wahl":
            self.liste.dreh(richtung, len(STANDARDNAMEN))
        elif z == "fb_liste":
            self.liste.dreh(richtung, len(self.fb["liste"]) + 1)
        elif z == "fb":
            self.liste.dreh(richtung, len(self._eintraege_fb()))
        elif z == "sig":
            self.unter.dreh(richtung, len(SIG_AKT))
        elif z == "taste_akt":
            self.unter.dreh(richtung, len(TASTE_AKT))
        elif z == "einst":
            self.unter.dreh(richtung, 2)

    def klick(self):
        z = self.zustand
        if z == "menue":
            i = self.menue.i
            if i == 0:
                self._lernen()
            elif i == 1:
                self.zustand, self.liste.i = "fb_liste", 0
            elif i == 2:
                self.zustand, self.liste.i = "signale", 0
            else:
                self.zustand, self.unter.i = "einst", 0
        elif z == "name":
            if self.text.klick():
                name = self.text.text.strip()
                self._cb(name)
        elif z == "wiz":
            self._wiz_weiter(1)                       # Taste ueberspringen
        elif z == "vorlage":
            namen = self._vorlage(VORLAGEN[self.unter.i][0])
            if namen:
                self._wiz_start(self.fid, namen)
            else:
                self._fb_oeffnen(self.fid)
        elif z == "taste_neu":
            a = self.unter.i
            if a == 0:
                self._lernen("taste")
            elif a == 1:
                self.zustand, self.liste.i = "namen_wahl", 0
            elif not self.ir.codes:
                self._melde("Keine Signale")
            else:
                self.zustand, self.liste.i = "taste_sig", 0
        elif z == "namen_wahl":
            self._wiz_start(self.fid, [STANDARDNAMEN[self.liste.i]])
        elif z == "gefunden":
            if self.lern_modus == "taste":
                self._name_fragen("Name der Taste", "", self._taste_aus_letztem, "fb")
            else:
                self._name_fragen("Signal benennen", "", self._signal_speichern, "menue")
        elif z == "signale":
            if self.ir.codes:
                self.zustand, self.unter.i = "sig", 0
        elif z == "sig":
            self._sig_aktion(SIG_AKT[self.unter.i])
        elif z == "fb_liste":
            if self.liste.i == len(self.fb["liste"]):
                if len(self.fb["liste"]) >= MAX_FB:
                    self._melde("Zu viele (%d)" % MAX_FB)
                else:
                    self._name_fragen("Name Fernbed.", "", self._fb_angelegt, "fb_liste")
            else:
                self._fb_oeffnen(self.fb["liste"][self.liste.i]["id"])
        elif z == "fb":
            self._fb_klick()
        elif z == "taste_sig":
            if self.ir.codes:
                code = self.ir.codes[self.liste.i]
                self._name_fragen("Name der Taste", code["n"], lambda n: self._taste_angelegt(n, code), "fb")
        elif z == "taste_akt":
            self._taste_aktion(TASTE_AKT[self.unter.i])
        elif z == "fb_loeschen":
            self._fb_loeschen(self.fid)
            self._melde("Geloescht")
            self.zustand, self.liste.i = "fb_liste", 0
        elif z == "einst":
            k = "t" if self.unter.i == 0 else "s"
            self.cfg[k] = (self.cfg[k] + 1) % 3
            self.speichern(self.cfg)
            self._anwenden()

    def _taste_aus_letztem(self, name):
        if self.ir.letztes and name:
            self._melde("Gelernt" if self._taste_setzen(name, self._code_aus_letztem()) else "Zu viele Tasten")
        self.ir.letztes = None
        self.zustand = "fb"

    def _signal_speichern(self, name):
        e = self.ir.speichern(name)
        self._melde({"ok": "Gespeichert", "voll": "Speicher voll"}.get(e, "Kein Signal"))
        self.ir.letztes = None
        self.zustand = "menue"

    def _sig_aktion(self, a):
        i = self.liste.i
        code = self.ir.codes[i]
        if a == "Senden":
            self._senden(code)
        elif a == "Wiederholungen":
            self._melde("%dx senden" % (self.ir.wdh_wechseln(i) + 1))
        elif a == "Umbenennen":
            def neu(n):
                code["n"] = n
                self.ir.sichern()
                self.zustand = "signale"
            self._name_fragen("Neuer Name", code["n"], neu, "sig")
        else:
            self.ir.loeschen(i)
            self.zustand, self.liste.i = "signale", 0

    def _fb_angelegt(self, name):
        i = self._fb_neu(name)
        if i is None:
            self._melde("Zu viele")
            self.zustand = "fb_liste"
        else:
            self.fid, self.tasten = i, []
            self.zustand, self.unter.i = "vorlage", 0

    def _taste_angelegt(self, name, code):
        if not self._taste_neu(self.fid, self.tasten, name, code):
            self._melde("Zu viele Tasten")
        self.zustand = "fb"

    def _fb_klick(self):
        n = len(self.tasten)
        i = self.liste.i
        if i < n:
            if self.bearbeiten:
                self.ti, self.unter.i, self.zustand = i, 0, "taste_akt"
            else:
                self._senden(self.tasten[i]["c"])
            return
        a = ("+ Taste", "Bearbeiten", "Umbenennen", "Fernb. loeschen")[i - n]
        if a == "+ Taste":
            if n >= MAX_TASTEN:
                self._melde("Zu viele Tasten")
            else:
                self.zustand, self.unter.i = "taste_neu", 0
        elif a == "Bearbeiten":
            self.bearbeiten = not self.bearbeiten
        elif a == "Umbenennen":
            def neu(name):
                self._fb_umbenennen(self.fid, name)
                self.zustand = "fb"
            self._name_fragen("Neuer Name", self._fb_nach_id(self.fid)["n"], neu, "fb")
        else:
            self.zustand = "fb_loeschen"

    def _taste_aktion(self, a):
        i = self.ti
        if a == "Neu lernen":
            self._wiz_start(self.fid, [self.tasten[i]["n"]])
        elif a == "Umbenennen":
            def neu(name):
                self.tasten[i]["n"] = name
                self._tasten_sichern(self.fid, self.tasten)
                self.zustand = "fb"
            self._name_fragen("Neuer Name", self.tasten[i]["n"], neu, "taste_akt")
        elif a == "Nach oben":
            if i > 0:
                self.tasten[i - 1], self.tasten[i] = self.tasten[i], self.tasten[i - 1]
                self._tasten_sichern(self.fid, self.tasten)
                self.liste.i = i - 1
            self.zustand = "fb"
        else:
            del self.tasten[i]
            self._tasten_sichern(self.fid, self.tasten)
            self.liste.i = 0
            self.zustand = "fb"

    def lang(self):
        z = self.zustand
        if z == "menue":
            return False
        if z == "wiz":
            self._wiz_ende()
            return True
        if z in ("lernen", "gefunden"):
            self.ir.stop()
            self.ir.letztes = None
            ziel = "fb" if self.lern_modus == "taste" else "menue"
        elif z == "name":
            ziel = self._zur
        else:
            ziel = {"signale": "menue", "fb_liste": "menue", "einst": "menue", "sig": "signale",
                    "fb": "fb_liste", "taste_sig": "taste_neu", "taste_akt": "fb",
                    "fb_loeschen": "fb", "taste_neu": "fb", "namen_wahl": "taste_neu"}.get(z, "menue")
        if z == "fb" and self.bearbeiten:      # erst Bearbeiten-Modus verlassen
            self.bearbeiten = False
            return True
        if z == "vorlage":                     # ohne Vorlage: leere Fernbedienung
            self._fb_oeffnen(self.fid)
            return True
        self.zustand = ziel
        return True

    def tick(self, jetzt):
        if not self.ir:
            return
        w = self.lern
        if w and not self.ir.an and w["pause"] and time.ticks_diff(jetzt, w["pause"]) >= 0:
            w["pause"] = 0                                   # Taste losgelassen: naechste lernen
            self.ir.letztes = None
            self.ir.start()
        if self.ir.an and self.ir.poll():
            if w:
                self._wiz_erhalten()
            else:
                self.zustand = "gefunden"
                self.ir.stop()

    # ---------- Anzeige ----------
    def bild(self, oled, jetzt, frame):
        z = self.zustand
        ir = self.ir
        if z == "name":
            self.text.bild(oled)
            ui.zurueck(oled, "Wahl")
            return
        aktion = "OK"
        if time.ticks_diff(self.meld_bis, jetzt) > 0:
            ui.titel(oled, "Infrarot")
            ui.mitte(oled, self.meldung, 28)
            aktion = ""
        elif z == "menue":
            ui.titel(oled, "Infrarot", "%d" % len(ir.codes))
            self.menue.zeichnen(oled, list(MENUE), zeilen=4)
        elif z == "lernen":
            ui.titel(oled, "Lernen")
            self._funk(oled, frame)
            ui.mitte(oled, "Taste auf der", 34)
            ui.mitte(oled, "Original-FB", 44)
            aktion = ""
        elif z == "wiz":
            w = self.lern
            n = len(w["namen"])
            ui.titel(oled, "Lerne", "%d/%d" % (min(w["k"] + 1, n), n))
            oled.rect(6, 11, 116, 13, 1)
            ui.mitte(oled, w["namen"][w["k"]][:14], 14)
            if time.ticks_diff(w["ok"], jetzt) > 0:
                ui.mitte(oled, "Gelernt!", 33)
            else:
                self._funk(oled, frame, 30, True)
                ui.mitte(oled, "Taste druecken", 37)
            oled.rect(6, 47, 116, 5, 1)
            oled.fill_rect(8, 49, max(0, 112 * w["k"] // n), 1, 1)
            ui.zurueck(oled, "Weiter")
            return
        elif z == "vorlage":
            ui.titel(oled, "Vorlage")
            self.unter.zeichnen(oled, ["%s %s" % (n, "(%d)" % len(t) if t else "") for n, t in VORLAGEN], zeilen=4)
            aktion = "Los"
        elif z == "taste_neu":
            ui.titel(oled, "+ Taste")
            self.unter.zeichnen(oled, list(TASTE_NEU), zeilen=4)
        elif z == "namen_wahl":
            ui.titel(oled, "Tastenname")
            self.liste.zeichnen(oled, list(STANDARDNAMEN), zeilen=4)
            aktion = "Lernen"
        elif z == "gefunden":
            ui.titel(oled, "Empfangen")
            ui.mitte(oled, ir.letztes["info"][:16], 20)
            ui.mitte(oled, "Jetzt benennen", 34)
            aktion = "Name"
        elif z == "signale":
            ui.titel(oled, "Signale", "%d" % len(ir.codes))
            self.liste.zeichnen(oled, [c["n"] for c in ir.codes] or ["(leer)"], zeilen=4)
        elif z == "sig":
            ui.titel(oled, ir.codes[self.liste.i]["n"][:16])
            self.unter.zeichnen(oled, list(SIG_AKT), zeilen=4)
        elif z == "fb_liste":
            ui.titel(oled, "Fernbedienung")
            self.liste.zeichnen(oled, self._namen_fb(), zeilen=4)
        elif z == "fb":
            ui.titel(oled, self._fb_nach_id(self.fid)["n"][:11], "Edit" if self.bearbeiten else "")
            self.liste.zeichnen(oled, self._eintraege_fb(), zeilen=4)
            aktion = "Edit" if self.bearbeiten and self.liste.i < len(self.tasten) else "Senden"
        elif z == "taste_sig":
            ui.titel(oled, "Signal waehlen")
            self.liste.zeichnen(oled, [c["n"] for c in ir.codes] or ["(leer)"], zeilen=4)
        elif z == "taste_akt":
            ui.titel(oled, self.tasten[self.ti]["n"][:16])
            self.unter.zeichnen(oled, list(TASTE_AKT), zeilen=4)
        elif z == "fb_loeschen":
            ui.titel(oled, "Loeschen?")
            ui.mitte(oled, self._fb_nach_id(self.fid)["n"][:16], 20)
            ui.mitte(oled, "wirklich?", 32)
            aktion = "Ja"
        else:
            ui.titel(oled, "Sendeeinstell.")
            self.unter.zeichnen(oled, ["Traeger %dk" % (TRAEGER[self.cfg["t"] % 3] // 1000),
                                       "Staerke " + STAERKE[self.cfg["s"] % 3][1]])
            aktion = "Aendern"
        ui.zurueck(oled, aktion)

    def _funk(self, oled, frame, y=20, klein=False):
        """Funkwellen laufen zur Empfaenger-Diode (gross: mit kleiner Fernbedienung links)."""
        x0 = 6 if klein else 26
        if not klein:
            oled.rect(8, y - 8, 12, 22, 1)
            oled.fill_rect(12, y - 5, 4, 3, 1)
            for px, py in ((11, 3), (14, 3), (17, 3), (11, 7), (17, 7)):
                oled.pixel(px, y + py, 1)
            oled.rect(102, y - 4, 20, 14, 1)
            oled.text("IR", 106, y - 1)
        breite = 108 - x0 if not klein else 112
        for k in range(5):
            x = x0 + ((k * (breite // 5) + frame * 5) % breite)
            h = 1 + (k % 3)
            oled.vline(x, y + 3 - h, 2 * h + 1, 1)

    # ---------- Website ----------
    def web_status(self):
        ir = self._hw()
        jetzt = time.ticks_ms()
        lern = None
        if self.lern:
            w = self.lern
            lern = {"m": "wiz", "k": w["k"], "n": len(w["namen"]), "name": w["namen"][w["k"]], "fb": self.fid,
                    "ok": time.ticks_diff(w["ok"], jetzt) > 0, "namen": w["namen"]}
        elif ir.an:
            lern = {"m": "lernen", "modus": self.lern_modus, "fb": self.fid}
        elif ir.letztes:
            lern = {"m": "name", "modus": self.lern_modus, "info": ir.letztes["info"], "fb": self.fid}
        info = "%d Signale, %d Fernbedienungen" % (len(ir.codes), len(self.fb["liste"]))
        signale = [("Signal lernen", "lernen", "")]
        for i, c in enumerate(ir.codes):
            signale.append((c["n"], "senden", str(i)))
            signale.append(("x " + c["n"], "weg", str(i)))
        felder = [("Signal umbenennen: Signal waehlen, neuer Name", "signn", [c["n"] for c in ir.codes])] if ir.codes else []
        return {"info": info, "lern": lern,
                "fb": [{"id": e["id"], "n": e["n"], "t": e.get("t", [])} for e in self.fb["liste"]],
                "vorlagen": [(n, len(t)) for n, t in VORLAGEN], "namen": list(STANDARDNAMEN),
                "signale": [c["n"] for c in ir.codes],
                "gruppen": [{"titel": "Signal-Bibliothek", "zu": True, "knoepfe": signale, "felder": felder}]}

    def web_befehl(self, c, a):
        ir = self._hw()
        if c == "lernen":
            self._lernen("bib")
        elif c == "name" and ir.letztes and a:
            if self.lern_modus == "taste" and self.fid is not None and self._fb_nach_id(self.fid):
                self.tasten = self._tasten_laden(self.fid)
                self._taste_aus_letztem(sauber(a))
            else:
                self._signal_speichern(sauber(a))
        elif c == "abbruch":
            if self.lern:
                self._wiz_ende()
            ir.stop()
            ir.letztes = None
            self.zustand = "menue"
        elif c == "wskip" and self.lern:
            self._wiz_weiter(1)
        elif c == "wback" and self.lern:
            self._wiz_weiter(-1)
        elif c == "wfertig" and self.lern:
            self._wiz_ende()
        elif c in ("senden", "weg"):
            if a.isdigit() and 0 <= int(a) < len(ir.codes):
                i = int(a)
                ir.senden(ir.codes[i]) if c == "senden" else ir.loeschen(i)
        elif c == "signn":
            alt, _, neu = a.partition("|")
            code = self._signal_suchen(alt)
            if code and sauber(neu):
                code["n"] = sauber(neu)
                ir.sichern()
        elif c == "fbneu":
            name, _, vorlage = a.partition("|")
            if sauber(name):
                i = self._fb_neu(name)
                if i is not None and vorlage:
                    self.lern_modus = "taste"
                    self._wiz_start(i, self._vorlage(vorlage))
        elif c.startswith("fb") and c[3:].isdigit():
            i = int(c[3:])
            if self._fb_nach_id(i) is None:
                return
            art = c[2]
            tasten = self._tasten_laden(i)
            k, _, rest = a.partition("|")
            if art == "s":
                if k.isdigit() and int(k) < len(tasten):
                    ir.senden(tasten[int(k)]["c"])
            elif art == "b":
                if k.isdigit() and int(k) < len(tasten):
                    del tasten[int(k)]
                    self._tasten_sichern(i, tasten)
            elif art == "t":
                sig, _, name = a.partition("|")
                code = self._signal_suchen(sig)
                if code:
                    self._taste_neu(i, tasten, name or sig, code)
            elif art == "n" and sauber(a):
                self._fb_umbenennen(i, a)
            elif art == "x":
                self._fb_loeschen(i)
            elif art == "l" and sauber(a):                       # eine Taste direkt lernen (neu oder ersetzen)
                self.lern_modus = "taste"
                self._wiz_start(i, [sauber(a)])
            elif art == "w":                                     # Vorlage: nur die Tasten, die noch fehlen
                vorh = [t["n"] for t in tasten]
                self.lern_modus = "taste"
                self._wiz_start(i, [n for n in self._vorlage(a) if n not in vorh])
            elif art == "r" and k.isdigit() and int(k) < len(tasten) and sauber(rest):       # Taste umbenennen
                tasten[int(k)]["n"] = sauber(rest)
                self._tasten_sichern(i, tasten)
            elif art == "m" and k.isdigit() and int(k) < len(tasten):                        # verschieben (-1/+1)
                n = int(k)
                m = n + (1 if rest == "1" else -1)
                if 0 <= m < len(tasten):
                    tasten[n], tasten[m] = tasten[m], tasten[n]
                    self._tasten_sichern(i, tasten)


APP = IrApp