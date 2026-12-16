# Flappy: Drehen (egal wohin) oder Klick = flattern. Durch die Luecken fliegen, nichts beruehren.
import random

GRAVITATION = 0.30
SPRUNG = -2.5
LUECKE = 24
ABSTAND = 58
TEMPO = 40


class Spiel:
    BEZ = "Flappy"
    tempo = TEMPO

    def __init__(self):
        self.y = 28.0
        self.v = 0.0
        self.rohre = [[140, random.randrange(12, 40)], [140 + ABSTAND, random.randrange(12, 40)]]
        self.score = 0
        self.vorbei = False
        self.pause = False
        self.los = False
        self.t = 0

    def _flap(self):
        if self.vorbei:
            self.__init__()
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
            self.y = 28 + (3 if (self.t // 8) % 2 else -3)      # wartet schwebend auf den ersten Flügelschlag
            return
        self.v += GRAVITATION
        self.y += self.v
        for r in self.rohre:
            r[0] -= 2
        if self.rohre[0][0] < -10:
            self.rohre.pop(0)
            self.rohre.append([self.rohre[-1][0] + ABSTAND, random.randrange(12, 40)])
        for r in self.rohre:
            if r[0] - 4 < 24 < r[0] + 12 and not (r[1] < self.y - 2 and self.y + 2 < r[1] + LUECKE):
                self.vorbei = True
            if r[0] + 12 in (24, 25):                 # Rohr hinter dem Vogel (genau einmal zaehlen)
                self.score += 1 if r[0] + 12 == 24 else 0
        if self.y < 0 or self.y > 59:
            self.vorbei = True

    def zeichnen(self, o, best):
        for r in self.rohre:
            x, g = int(r[0]), r[1]
            o.rect(x, 0, 12, g, 1)
            o.rect(x - 1, g - 4, 14, 4, 1)
            o.rect(x, g + LUECKE, 12, 64 - g - LUECKE, 1)
            o.rect(x - 1, g + LUECKE, 14, 4, 1)
        y = int(self.y)
        o.ellipse(24, y, 4, 3, 1, True)
        o.pixel(26, y - 1, 0)
        o.fill_rect(27, y, 3, 2, 1)
        fl = 3 if self.v < 0 else 1
        o.line(21, y, 19, y + fl, 1)
        o.hline(0, 62, 128, 1)
        o.text("%d" % self.score, 60, 0)
        if not self.los:
            o.text("Dreh/Klick!", 24, 44)