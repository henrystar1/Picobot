# Wasserwaage: Dosenlibelle (Blase) oder zwei Roehren. Drehen = Ansicht wechseln, Klick = Nullpunkt setzen.
# Legt man den Pico flach hin, zeigt die Blase zur hoeheren Seite. Quer = links/rechts, Laengs = vorn/hinten.
import math
import time
import imu
import sensor
import ui
from app_basis import App


def _kreuz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _skal(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def klemme(x, a, b):
    return a if x < a else b if x > b else x


def neigung(acc, oben=None, vorne=None):
    """(laengs, quer) in Grad. Laengs > 0: Vorderkante (Displayoberkante) liegt hoeher. Quer > 0: rechte Seite hoeher."""
    oben = oben or sensor.OBEN
    vorne = vorne or sensor.VORNE
    g = math.sqrt(_skal(acc, acc))
    if g < 0.3:
        return None
    up = (acc[0] / g, acc[1] / g, acc[2] / g)
    rechts = _kreuz(vorne, oben)
    return (math.degrees(math.asin(klemme(_skal(up, vorne), -1, 1))),
            math.degrees(math.asin(klemme(_skal(up, rechts), -1, 1))))


class Wasserwaage(App):
    name = "Wasserwaage"
    icon = ui.IC_WASSER
    takt = 60

    def __init__(self):
        self.s = None
        self.ansicht = 0
        self.l = self.q = 0.0
        self.l0 = self.q0 = 0.0
        self.t = 0
        self.da = False

    def start(self):
        self.s = imu.holen(self.oled_bus)
        self.da = False

    def dreh(self, r):
        self.ansicht = (self.ansicht + 1) % 2

    def klick(self):
        if self.l0 or self.q0:
            self.l0 = self.q0 = 0.0
        else:
            self.l0, self.q0 = self.l, self.q

    def tick(self, jetzt):
        if time.ticks_diff(jetzt, self.t) < 25:
            return
        self.t = jetzt
        self.s.update(jetzt)
        if not self.s.ok:
            self.da = False
            return
        i = self.s.imu
        w = neigung((i.ax, i.ay, i.az))
        if w:
            if not self.da:
                self.l, self.q, self.da = w[0], w[1], True
            self.l += 0.25 * (w[0] - self.l)
            self.q += 0.25 * (w[1] - self.q)

    def _roehre(self, o, y, wert, beschr):
        o.rect(8, y, 112, 10, 1)
        o.vline(64, y - 2, 14, 1)
        o.vline(56, y + 2, 6, 1)
        o.vline(72, y + 2, 6, 1)
        x = 64 + int(klemme(wert, -10, 10) * 4.8)
        o.fill_rect(x - 4, y + 2, 9, 6, 1)
        t = "%s %+.1f" % (beschr, wert)
        o.text(t, 64 - 4 * len(t), y + 13)

    def bild(self, o, jetzt, frame):
        if not self.s.ok or not self.da:
            ui.titel(o, "Wasserwaage")
            ui.mitte(o, "kein Sensor", 24)
            ui.zurueck(o, "")
            return
        l, q = self.l - self.l0, self.q - self.q0
        if self.ansicht == 0:
            cx, cy, r = 64, 30, 21
            o.ellipse(cx, cy, r, r, 1)
            o.ellipse(cx, cy, 5, 5, 1)
            o.hline(cx - r - 3, cy, 6, 1)
            o.hline(cx + r - 3, cy, 6, 1)
            o.vline(cx, cy - r - 3, 6, 1)
            o.vline(cx, cy + r - 3, 6, 1)
            dx, dy = q / 15 * (r - 4), -l / 15 * (r - 4)
            d = math.sqrt(dx * dx + dy * dy)
            if d > r - 4:
                dx, dy = dx * (r - 4) / d, dy * (r - 4) / d
            o.ellipse(cx + int(dx), cy + int(dy), 3, 3, 1, True)
            o.text("Q%+4.1f" % q, 0, 12)
            o.text("L%+4.1f" % l, 0, 22)
            if abs(l) < 1 and abs(q) < 1:
                o.text("OK", 104, 12)
        else:
            self._roehre(o, 14, q, "Quer")
            self._roehre(o, 36, l, "Laengs")
        ui.zurueck(o, "Null" if not (self.l0 or self.q0) else "Frei")


APP = Wasserwaage