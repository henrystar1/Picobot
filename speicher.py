# =====================================================
#  PicoBot – Speicher
#  Speichert auf der SD-Karte (falls eingesteckt), sonst im Flash.
#  Dazu die Spielerverwaltung (Namen, Rekorde, Rangliste).
#
#  SD-Karten-Adapter an SPI1 (GP18 ist schon der Buzzer!):
#     SCK  -> GP10   MOSI -> GP11   MISO -> GP12   CS -> GP13
#  Für die SD-Karte wird die Datei sdcard.py gebraucht
#  (micropython-lib, Paket "sdcard"). Ohne sie läuft alles im Flash.
# =====================================================

import os
import json
from machine import Pin, SPI

SD_SPI_NR = 1
SD_SCK, SD_MOSI, SD_MISO, SD_CS = 10, 11, 12, 13
ORDNER = "picobot"

VERSION = "V5.6"

basis = ""            # "" = Flash, sonst Ordner auf der SD-Karte
sd_aktiv = False

_ID_ZEICHEN = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
MAX_SPIELER = 30
MAX_GERAETE = 60
# Persönliche Werte jedes Spielers
FELDER = ("spiele", "siege", "best_reaktion", "best_simon", "best_pi", "best_flaggen")


def sd_einbinden():
    global basis, sd_aktiv
    try:
        import sdcard
        try:
            os.umount("/sd")
        except Exception:
            pass
        spi = SPI(SD_SPI_NR, baudrate=1000000, sck=Pin(SD_SCK), mosi=Pin(SD_MOSI), miso=Pin(SD_MISO))
        karte = sdcard.SDCard(spi, Pin(SD_CS))
        os.mount(os.VfsFat(karte), "/sd")
        try:
            os.mkdir("/sd/" + ORDNER)
        except OSError:
            pass
        basis = "/sd/" + ORDNER
        sd_aktiv = True
        print("SD-Karte eingebunden:", basis)
    except Exception as e:
        basis = ""
        sd_aktiv = False
        print("Keine SD-Karte (%s) – ich speichere im Flash." % e)


def _pfad(name):
    return basis + "/" + name if basis else name


def schreiben(name, daten):
    try:
        with open(_pfad(name), "w") as f:
            json.dump(daten, f)
        return True
    except Exception as e:
        print("Speichern fehlgeschlagen:", name, e)
    if basis:                       # SD kaputt oder entfernt -> Notlösung Flash
        try:
            with open(name, "w") as f:
                json.dump(daten, f)
            return True
        except Exception as e:
            print("Auch im Flash fehlgeschlagen:", name, e)
    return False


def lesen(name):
    try:
        with open(_pfad(name)) as f:
            return json.load(f)
    except Exception:
        pass
    if basis:                       # ältere Dateien liegen noch im Flash
        try:
            with open(name) as f:
                return json.load(f)
        except Exception:
            pass
    return None


def name_bereinigen(n):
    n = "".join([c for c in str(n) if ord(c) >= 32 and c not in '<>&"\'\\/%']).strip()
    return n[:12]


class Spieler:
    def __init__(self):
        self.profile = {}      # Name -> persönliche Werte
        self.geraete = {}      # Geräte-ID (iPad, Handy …) -> Name
        d = lesen("spieler.json")
        if d:
            self.profile = d.get("profile", {})
            self.geraete = d.get("geraete", {})
        for p in self.profile.values():
            for k in FELDER:
                p.setdefault(k, 0)
        print("Spieler geladen:", len(self.profile))

    def sichern(self):
        schreiben("spieler.json", {"profile": self.profile, "geraete": self.geraete})

    def von_geraet(self, did):
        n = self.geraete.get(did)
        return n if n in self.profile else None

    def stats(self, name):
        p = self.profile.get(name) if name else None
        if p is None:
            return {k: 0 for k in FELDER}
        return p

    def liste(self):
        out = []
        for n, p in self.profile.items():
            e = {"n": n}
            for k in FELDER:
                e[k] = p.get(k, 0)
            out.append(e)
        return out

    def anmelden(self, did, name, umbenennen=False, uebernehmen=False, start=None):
        """Gibt (Name, None) oder (None, Fehlercode) zurück."""
        if not did or len(did) > 24 or not all(c in _ID_ZEICHEN for c in did):
            return None, "id"
        name = name_bereinigen(name)
        if not name:
            return None, "leer"
        if did not in self.geraete and len(self.geraete) >= MAX_GERAETE:
            return None, "voll"
        vorhanden = None
        for n in self.profile:
            if n.lower() == name.lower():
                vorhanden = n
        aktuell = self.geraete.get(did)
        if vorhanden:
            if vorhanden != aktuell:
                if not uebernehmen:
                    return None, "vergeben"
                self.geraete[did] = vorhanden
            name = vorhanden
        elif umbenennen and aktuell in self.profile:
            self.profile[name] = self.profile.pop(aktuell)
            for k in list(self.geraete):
                if self.geraete[k] == aktuell:
                    self.geraete[k] = name
            self.geraete[did] = name
        else:
            if len(self.profile) >= MAX_SPIELER:
                return None, "voll"
            p = {k: 0 for k in FELDER}
            if start:                       # erster Spieler erbt die bisherigen Rekorde
                for k in FELDER:
                    p[k] = int(start.get(k, 0))
            self.profile[name] = p
            self.geraete[did] = name
        self.sichern()
        return name, None