# Einstellungen: Display, Encoder, Display-Ausschalter, Sperrbildschirm und Selbsttest.
# Alles wird gespeichert (einst.json) und beim Start von main.py angewendet.
import os
import time
from machine import Pin, I2C
import einst
import netz
import speicher
import ui
from app_basis import App, Liste


class Einstellungen(App):
    name = "Einstellungen"
    icon = ui.IC_EINST
    takt = 150

    def start(self):
        self.d = einst.laden()
        self.liste = Liste()
        self.test = False
        self.t_liste = Liste()
        self.sensor = None
        self.ir_pin = Pin(4, Pin.IN, Pin.PULL_UP)
        self.enc = [Pin(14, Pin.IN, Pin.PULL_UP), Pin(15, Pin.IN, Pin.PULL_UP), Pin(21, Pin.IN, Pin.PULL_UP)]
        self.meldung = ""
        self.meld_bis = 0

    def _eintraege(self):
        d = self.d
        s = einst.SCHLAF[d["s"] % len(einst.SCHLAF)]
        return ["Hell: %d/%d" % (d["h"] % 4 + 1, len(einst.HELL)),
                "Display: " + ("180 Grad" if d["d"] else "normal"),
                "Encoder: " + ("umgekehrt" if d["u"] else "normal"),
                "Aus: " + ("nie" if not s else "%d s" % s),
                "Auto-WLAN: " + ("an" if d["n"] else "aus"),
                "Portal-Auto: " + ("an" if d["p"] else "aus"),
                "Sperren", "Selbsttest"]

    def _melde(self, t):
        self.meldung = t
        self.meld_bis = time.ticks_add(time.ticks_ms(), 1500)

    def _sensor_da(self):
        try:
            bus = I2C(1, sda=Pin(2), scl=Pin(3), freq=400000)
            return [a for a in bus.scan() if a in (0x68, 0x69)]
        except Exception:
            return []

    def _piep(self):
        b = Pin(18, Pin.OUT)
        b.value(1)
        time.sleep_ms(80)
        b.value(0)

    def _test_zeilen(self):
        try:
            s = os.statvfs("/")
            flash = "Flash %d kB" % (s[0] * s[3] // 1024)
        except OSError:
            flash = "Flash ?"
        if self.sensor is None:
            self.sensor = self._sensor_da()
        return ["SD: " + ("ok" if speicher.basis else "keine"),
                "Sensor: " + ("ok" if self.sensor else "fehlt"),
                flash,
                "IR-Empf: %d" % self.ir_pin.value(),
                "Enc A%d B%d T%d" % tuple(p.value() for p in self.enc),
                "Buzzer: Klick"]

    def dreh(self, richtung):
        if self.test:
            self.t_liste.dreh(richtung, 6)
        else:
            self.liste.dreh(richtung, 8)

    def klick(self):
        if self.test:
            if self.t_liste.i == 5:
                self._piep()
            return
        i, d = self.liste.i, self.d
        if i == 0:
            d["h"] = (d["h"] + 1) % len(einst.HELL)
        elif i == 1:
            d["d"] = 0 if d["d"] else 1
        elif i == 2:
            d["u"] = 0 if d["u"] else 1
        elif i == 3:
            d["s"] = (d["s"] + 1) % len(einst.SCHLAF)
        elif i == 4:
            d["n"] = 0 if d["n"] else 1
            netz.N.auto = bool(d["n"])
        elif i == 5:
            d["p"] = 0 if d["p"] else 1
        elif i == 6:
            self.kern.sperren()
            return
        else:
            self.test, self.sensor = True, None
            self.t_liste.i = 0
            return
        einst.anwenden(self.kern.oled, d)
        einst.sichern(d)
        self.kern.einst = dict(d)

    def lang(self):
        if self.test:
            self.test = False
            return True
        return False

    def bild(self, oled, jetzt, frame):
        if self.test:
            ui.titel(oled, "Selbsttest")
            self.t_liste.zeichnen(oled, self._test_zeilen(), zeilen=4)
            ui.zurueck(oled, "Piep" if self.t_liste.i == 5 else "")
            return
        ui.titel(oled, "Einstellungen")
        self.liste.zeichnen(oled, self._eintraege(), zeilen=4)
        ui.zurueck(oled, "Aendern" if self.liste.i < 6 else "OK")


APP = Einstellungen