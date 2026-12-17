# Flappy: Drehen (egal wohin) oder Klick = flattern. Durch die Luecken fliegen, nichts beruehren.
import random

GRAVITATION = 0.30
SPRUNG = -2.5
LUECKE = 24                      # auf 128x64; auf 128x128 groesser (siehe __init__)
ABSTAND = 58
TEMPO = 40


def _nix(i):
    pass


class Spiel:
    BEZ = "Flappy"
    tempo = TEMPO

    def __init__(self, h=64):
        self.h = h
        self.luecke = LUECKE if h <= 64 else 36
        self.mitte = h // 2 - 4
        self.y = float(self.mitte)
        self.v = 0.0
        self.rohre = [[140, self._hoehe()], [140 + ABSTAND, self._hoehe()]]
        self.score = 0
        self.vorbei = False
        self.pause = False
        self.los = False
        self.t = 0

    def _hoehe(self):
        return random.randrange(12, self.h - self.luecke - 12 + 1)

    def _flap(self):
        if self.vorbei:
            self.__init__(self.h)
            return
        self.los = True
        self.v = SPRUNG

    def dreh(self, r):
        self._flap()

    def klick(self):
        self._flap()

    def schritt(self):
        if self.vorbei or not self.los:
            self.t += 1
            self.y = self.mitte + (3 if (self.t // 8) % 2 else -3)      # wartet schwebend auf den ersten Flügelschlag
            return
        self.v += GRAVITATION
        self.y += self.v
        for r in self.rohre:
            r[0] -= 2
        if self.rohre[0][0] < -10:
            self.rohre.pop(0)
            self.rohre.append([self.rohre[-1][0] + ABSTAND, self._hoehe()])
        for r in self.rohre:
            if r[0] - 4 < 24 < r[0] + 12 and not (r[1] < self.y - 2 and self.y + 2 < r[1] + self.luecke):
                self.vorbei = True
            if r[0] + 12 in (24, 25):                 # Rohr hinter dem Vogel (genau einmal zaehlen)
                self.score += 1 if r[0] + 12 == 24 else 0
        if self.y < 0 or self.y > self.h - 5:
            self.vorbei = True

    def zeichnen(self, o, best):
        f = getattr(o, "farbe", _nix)
        h, L = self.h, self.luecke
        f(12)                                              # Wiese am Boden
        o.fill_rect(0, h - 3, 128, 3, 1)
        for r in self.rohre:
            x, g = int(r[0]), r[1]
            f(4)                                           # Rohr gruen, Kappe hellgruen
            o.fill_rect(x, 0, 12, g, 1)
            o.fill_rect(x, g + L, 12, h - 3 - g - L, 1)
            f(13)
            o.fill_rect(x - 1, g - 4, 14, 4, 1)
            o.fill_rect(x - 1, g + L, 14, 4, 1)
            o.vline(x + 2, 0, g - 4, 0)                    # Glanzstreifen
            o.vline(x + 2, g + L + 4, h - 7 - g - L, 0)
        y = int(self.y)
        f(3)                                               # Vogel gelb, Fluegel orange, Schnabel rot
        o.ellipse(24, y, 4, 3, 1, True)
        f(2)
        o.line(21, y, 19, y + (3 if self.v < 0 else 1), 1)
        f(1)
        o.fill_rect(27, y, 3, 2, 1)
        o.pixel(26, y - 1, 0)
        f(9)
        o.text("%d" % self.score, 60, 0)
        if not self.los:
            f(3)
            o.text("Dreh/Klick!", 24, h // 2 + 12)
