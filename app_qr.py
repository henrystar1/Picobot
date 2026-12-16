# WLAN-QR: startet einen Hotspot und zeigt dessen QR-Code. Handy-Kamera drauf = verbinden.
# Die QR-Codes stehen in qr_daten.py (erzeugt mit qr_erzeugen.py am PC).
import ui
import app_hotspot
from app_basis import App, Liste, funk_aus, hotspot_an

try:
    import qr_daten
except ImportError:
    qr_daten = None


def qr_zeichnen(oled, zeilen, x0=0, y0=0, skala=2, rand=3):
    """Heller Hintergrund, dunkle Module = ausgeschaltete Pixel (so liest die Kamera es)."""
    n = len(zeilen)
    oled.fill_rect(x0, y0, n * skala + 2 * rand, n * skala + 2 * rand, 1)
    for y in range(n):
        z = zeilen[y]
        for x in range(n):
            if (z >> (n - 1 - x)) & 1:
                oled.fill_rect(x0 + rand + x * skala, y0 + rand + y * skala, skala, skala, 0)


class WlanQr(App):
    name = "WLAN-QR"
    icon = ui.IC_QR
    takt = 400

    def start(self):
        self.liste = Liste()
        self.zustand = "wahl"
        self.namen = list(app_hotspot.NAMEN) + ["PicoBot"]

    def stop(self):
        funk_aus()

    def dreh(self, richtung):
        if self.zustand == "wahl":
            self.liste.dreh(richtung, len(self.namen))

    def klick(self):
        if self.zustand == "wahl":
            self.ssid = self.namen[self.liste.i]
            funk_aus()
            hotspot_an(self.ssid, app_hotspot.PASSWORT)
            self.zustand = "qr"

    def lang(self):
        if self.zustand == "qr":
            funk_aus()
            self.zustand = "wahl"
            return True
        return False

    def bild(self, oled, jetzt, frame):
        if self.zustand == "wahl":
            ui.titel(oled, "WLAN-QR", "%d/%d" % (self.liste.i + 1, len(self.namen)))
            self.liste.zeichnen(oled, self.namen)
            ui.mitte(oled, "Name waehlen", 45)
            ui.zurueck(oled, "Zeigen")
            return
        zeilen = qr_daten.QR.get(self.ssid) if qr_daten else None
        if not zeilen:
            ui.titel(oled, "WLAN-QR")
            ui.mitte(oled, "Kein QR-Code", 20)
            ui.mitte(oled, "qr_erzeugen.py", 32)
            ui.mitte(oled, "am PC starten", 42)
            ui.zurueck(oled)
            return
        qr_zeichnen(oled, zeilen)
        oled.text("Scanne", 70, 4)
        oled.text("mich:", 70, 14)
        for i, z in enumerate(app_hotspot.umbrechen(self.ssid, 7)[:3]):
            oled.text(z, 70, 28 + i * 9)
        oled.text("<lang", 72, 56)


APP = WlanQr
