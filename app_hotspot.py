# Eigener Hotspot mit lustigem Namen. Klick = neuer Name.
import random
import ui
from app_basis import App, funk_aus, hotspot_an

PASSWORT = "picobot123"      # mindestens 8 Zeichen
NAMEN = (
    "Pretty Fly for a WLAN", "Kabelsalat Deluxe", "Funkloch Premium",
    "Das LAN der Dinge", "Bitte nicht fuettern", "WLANsinn",
    "Lieber ohne Kabel", "Wurstnetz 3000", "Router? Nie gehoert",
    "Hier gibts nur Kekse", "Netz mit Streuseln", "404 Netz nicht da",
)


def umbrechen(text, breite=16):
    zeilen = [""]
    for wort in text.split():
        if zeilen[-1] and len(zeilen[-1]) + 1 + len(wort) > breite:
            zeilen.append(wort)
        else:
            zeilen[-1] = (zeilen[-1] + " " + wort).strip()
    return zeilen


class Hotspot(App):
    name = "Hotspot"
    icon = ui.IC_HOTSPOT

    def start(self):
        self.ssid = ""
        self._wuerfeln()

    def _wuerfeln(self):
        funk_aus()
        self.ssid = random.choice([n for n in NAMEN if n != self.ssid])
        self.ap = hotspot_an(self.ssid, PASSWORT)

    def klick(self):
        self._wuerfeln()

    def stop(self):
        funk_aus()

    def _geraete(self):
        try:
            return len(self.ap.status("stations"))
        except (OSError, ValueError, TypeError):
            return 0

    def bild(self, oled, jetzt, frame):
        ui.titel(oled, "Hotspot", "AN")
        for i, z in enumerate(umbrechen(self.ssid)[:2]):
            ui.mitte(oled, z, 13 + i * 10)
        ui.mitte(oled, "PW:" + PASSWORT, 34)
        ui.mitte(oled, "Geraete: %d" % self._geraete(), 45)
        ui.zurueck(oled, "Wuerfel")


APP = Hotspot
