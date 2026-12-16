# Kompass - nutzt das unveraenderte sensor.py (I2C1: SDA GP2, SCL GP3)
import math
import time
from machine import Pin, I2C
import ui
from app_basis import App, Liste
import imu
import einbau

KALIB_MS = 15000
MENUE = ("Einbau einlernen", "Kompass drehen", "Einbau zuruecks.")
TEXTE = (("Flach hinlegen", "Display oben", "ruhig halten"),
         ("Oberkante runter", "ca. 45 Grad", "ruhig halten"),
         ("Flach, dann die", "rechte Seite", "runter kippen"),
         ("Drehen + kippen", "alle Richtungen", ""))
RICHTUNGEN = ("N", "NO", "O", "SO", "S", "SW", "W", "NW")


class Kompass(App):
    name = "Kompass"
    icon = ui.IC_KOMPASS
    im_web = True

    def __init__(self):
        self.sens = None
        self.kalib_bis = None
        self.t = 0
        self.ergebnis = ""
        self.zustand = "kompass"          # kompass, menue, einbau
        self.menue = Liste()
        self.ein = None

    def _hw(self):
        if self.sens is None:
            self.sens = imu.holen(self.oled_bus)
        return self.sens

    def start(self):
        self.ergebnis = ""
        self.zustand = "kompass"
        self.ein = None
        self._hw()

    def stop(self):
        if self.kalib_bis is not None:
            self.sens.kalib = False
            self.kalib_bis = None

    def dreh(self, richtung):
        if self.zustand == "menue":
            self.menue.dreh(richtung, len(MENUE))

    def lang(self):
        if self.kalib_bis is not None:                 # Kalibrierung abbrechen
            self.sens.kalib = False
            self.kalib_bis = None
            return True
        if self.zustand != "kompass":
            self.zustand = "menue" if self.zustand == "einbau" and self.ein and not self.ein.fertig else "kompass"
            self.ein = None
            return True
        return False

    def klick(self):
        z = self.zustand
        if self.kalib_bis is not None:
            return
        if z == "kompass":
            self.zustand = "menue"
            self.menue.i = 0
        elif z == "menue":
            i = self.menue.i
            if i == 0:
                self._hw()
                self.ein = einbau.Einlernen()
                self.zustand = "einbau"
            elif i == 1:
                self.zustand = "kompass"
                self._hw().kalib_start()
                self.kalib_bis = time.ticks_add(time.ticks_ms(), KALIB_MS)
            else:
                einbau.zuruecksetzen()
                s = self._hw()
                s.off, s.sk = [0.0, 0.0, 0.0], [1.0, 1.0, 1.0]
                self.zustand = "kompass"
                self.ergebnis = "Standard"
        elif z == "einbau":
            e = self.ein
            if e and e.fertig:
                self.zustand = "kompass" if e.mapping else "menue"
                self.ein = None

    def tick(self, jetzt):
        if self.sens is None or time.ticks_diff(jetzt, self.t) < 25:
            return
        self.t = jetzt
        self.sens.update(jetzt, True)
        e = self.ein
        if e is not None and not e.fertig and self.sens.ok:
            i = self.sens.imu
            e.update(jetzt, (i.ax, i.ay, i.az), (i.mx, i.my, i.mz))
            if e.fertig and e.mapping:
                e.speichern(self.sens)
                self.ergebnis = "Einbau ok"
        if self.kalib_bis is not None and time.ticks_diff(jetzt, self.kalib_bis) >= 0:
            self.kalib_bis = None
            self.ergebnis = "ok" if self.sens.kalib_ende() else "nochmal"

    def bild(self, oled, jetzt, frame):
        g = self.sens.grad
        if self.zustand == "menue":
            ui.titel(oled, "Kompass")
            self.menue.zeichnen(oled, list(MENUE))
            ui.zurueck(oled, "OK")
            return
        if self.zustand == "einbau" and self.ein is not None:
            self._bild_einbau(oled, jetzt, frame)
            return
        if self.kalib_bis is not None:
            ui.titel(oled, "Kalibrierung")
            ui.mitte(oled, "Dreh und kipp", 16)
            ui.mitte(oled, "in alle Seiten", 26)
            rest = max(0, time.ticks_diff(self.kalib_bis, jetzt))
            oled.rect(10, 40, 108, 8, 1)
            oled.fill_rect(12, 42, 104 - 104 * rest // KALIB_MS, 4, 1)
        elif g is None:
            ui.titel(oled, "Kompass")
            ui.mitte(oled, "kein Signal", 22)
            ui.mitte(oled, "Kabel pruefen", 34)
        else:
            cx, cy, r = 64, 29, 22
            oled.ellipse(cx, cy, r, r, 1)
            for name, versatz in (("N", 0), ("O", 90), ("S", 180), ("W", 270)):
                a = math.radians(versatz - g)
                oled.text(name, cx + int(15 * math.sin(a)) - 4, cy - int(15 * math.cos(a)) - 4)
            oled.vline(cx, 1, 8, 1)                   # feste Spitze = vorne
            oled.text("%3d" % g, 0, 20)
            oled.text(RICHTUNGEN[int((g + 22.5) // 45) % 8], 104, 20)
            oled.text(self.ergebnis, 0, 0)
        ui.zurueck(oled, "Menue")

    def _bild_einbau(self, oled, jetzt, frame):
        e = self.ein
        ui.titel(oled, "Einbau", "%d/4" % min(4, e.schritt + 1))
        if e.fertig:
            ui.mitte(oled, e.ergebnis, 16)
            if e.mapping:
                ui.mitte(oled, "gespeichert", 28)
                ui.mitte(oled, "Kompass bereit", 40)
            else:
                ui.mitte(oled, "nicht gespeichert", 28)
                ui.mitte(oled, "nochmal versuchen", 40)
            ui.zurueck(oled, "OK")
            return
        if e.meldung:
            ui.mitte(oled, e.meldung, 26)
            ui.zurueck(oled)
            return
        t = TEXTE[e.schritt]
        for k, zeile in enumerate(t):
            if zeile:
                ui.mitte(oled, zeile, 12 + k * 10)
        if e.schritt in (1, 2) and not e.bereit:
            ui.mitte(oled, "erst flach legen", 42)
        else:
            oled.rect(10, 44, 108, 7, 1)
            oled.fill_rect(12, 46, 104 * e.fortschritt(jetzt) // 100, 3, 1)
        ui.zurueck(oled)

    def web_status(self):
        g = self._hw().grad
        return {"info": "kein Signal" if g is None else "%d Grad %s" % (g, RICHTUNGEN[int((g + 22.5) // 45) % 8])}


APP = Kompass