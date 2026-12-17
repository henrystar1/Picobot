# encoder.py - Drehencoder ALPS EC12 (A=GP14, B=GP15, Taster=GP21, gegen GND)
from machine import Pin, disable_irq, enable_irq
import micropython
import time

micropython.alloc_emergency_exception_buf(100)

# Index = (altes AB << 2) | neues AB. Wert - 1 = Schritt (-1, 0, +1)
_TABELLE = bytes((1, 0, 2, 1,
                  2, 1, 1, 0,
                  0, 1, 1, 2,
                  1, 2, 0, 1))

SCHRITTE_PRO_RASTE = 2    # 2 = 30 Rasten / 15 Pulse, 4 = 15 Rasten / 15 Pulse
UMKEHREN = False          # True, falls rechts drehen -1 liefert
ENTPRELL_MS = 35
LANG_MS = 600


class Encoder:
    def __init__(self, a=14, b=15, taster=21):
        self.a = Pin(a, Pin.IN, Pin.PULL_UP)
        self.b = Pin(b, Pin.IN, Pin.PULL_UP)
        self.t = Pin(taster, Pin.IN, Pin.PULL_UP)

        self._ab = (self.a.value() << 1) | self.b.value()
        self._summe = 0
        self._dreh = 0

        self._unten = self.t.value() == 0
        self._wechsel = time.ticks_ms()
        self._seit = self._wechsel
        self._klick = False
        self._lang = False
        self._lang_gemeldet = self._unten   # beim Start gedrueckt: ignorieren

        flanken = Pin.IRQ_RISING | Pin.IRQ_FALLING
        self.a.irq(handler=self._ab_irq, trigger=flanken, hard=True)
        self.b.irq(handler=self._ab_irq, trigger=flanken, hard=True)
        self.t.irq(handler=self._t_irq, trigger=flanken, hard=True)

    # --- Interrupts (hard=True: nichts anlegen, kein print) ---
    def _ab_irq(self, pin):
        neu = (self.a.value() << 1) | self.b.value()
        self._summe += _TABELLE[(self._ab << 2) | neu] - 1
        self._ab = neu
        # nur in einer Raststellung auswerten
        if neu == 3 or (SCHRITTE_PRO_RASTE == 2 and neu == 0):
            if self._summe >= SCHRITTE_PRO_RASTE // 2:
                self._dreh += 1
            elif self._summe <= -(SCHRITTE_PRO_RASTE // 2):
                self._dreh -= 1
            self._summe = 0

    def _t_irq(self, pin):
        self._taster(self.t.value() == 0, time.ticks_ms())

    def _taster(self, unten, jetzt):
        if unten == self._unten:
            return
        if time.ticks_diff(jetzt, self._wechsel) < ENTPRELL_MS:
            return
        self._unten = unten
        self._wechsel = jetzt
        if unten:
            self._seit = jetzt
            self._lang_gemeldet = False
        elif not self._lang_gemeldet:
            if time.ticks_diff(jetzt, self._seit) >= LANG_MS:
                self._lang = True
            else:
                self._klick = True

    # --- aus der Hauptschleife ---
    def lesen(self):
        """Liefert (dreh, klick, lang) seit dem letzten Aufruf."""
        jetzt = time.ticks_ms()
        status = disable_irq()
        # holt eine Flanke nach, die in die Entprellsperre gefallen ist
        self._taster(self.t.value() == 0, jetzt)
        if (self._unten and not self._lang_gemeldet
                and time.ticks_diff(jetzt, self._seit) >= LANG_MS):
            self._lang = True
            self._lang_gemeldet = True
        # Selbstheilung: Stand von A/B neu einlesen. Ging durch einen Wackelkontakt eine Flanke verloren,
        # wuerde sonst ein falscher Zwischenstand haengen bleiben ("Encoder geht nur noch hoch/runter").
        neu = (self.a.value() << 1) | self.b.value()
        if neu != self._ab:
            self._ab = neu
            self._summe = 0
        elif neu == 3 or neu == 0:
            self._summe = 0
        dreh, klick, lang = self._dreh, self._klick, self._lang
        self._dreh = 0
        self._klick = False
        self._lang = False
        enable_irq(status)
        if UMKEHREN:
            dreh = -dreh
        return dreh, klick, lang
