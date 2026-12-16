# Spiele mit dem Drehencoder: Snake, Pong, Ausbrechen, Tetris, Flappy, Doom.
# Drehen = steuern, Klick = Neustart (nach Spielende) / Pause, langer Druck = zurueck.
import random
import time
import ui
from app_basis import App, Liste

SPIELE = ("Snake", "Pong", "Ausbrechen", "Tetris", "Flappy", "Doom")
MODULE = (None, None, None, "spiel_tetris", "spiel_flappy", "spiel_doom")


class Snake:
    STEP = 150
    BEZ = "Snake"

    def __init__(self):
        self.x = [16, 15, 14]
        self.y = [7, 7, 7]
        self.d = 0                       # 0 rechts, 1 unten, 2 links, 3 oben
        self.neu_d = 0
        self.score = 0
        self.vorbei = False
        self.pause = False
        self._futter()

    @property
    def tempo(self):
        return max(70, 150 - 4 * self.score)

    def _futter(self):
        while True:
            fx, fy = random.randrange(32), random.randrange(14)
            if all((fx, fy) != (a, b) for a, b in zip(self.x, self.y)):
                self.fx, self.fy = fx, fy
                return

    def dreh(self, r):
        if not self.vorbei:
            self.neu_d = (self.d + (1 if r > 0 else 3)) % 4

    def klick(self):
        if self.vorbei:
            self.__init__()
        else:
            self.pause = not self.pause

    def schritt(self):
        if self.vorbei or self.pause:
            return
        self.d = self.neu_d
        nx = (self.x[0] + (1, 0, -1, 0)[self.d]) % 32
        ny = (self.y[0] + (0, 1, 0, -1)[self.d]) % 14
        if any(nx == a and ny == b for a, b in zip(self.x[:-1], self.y[:-1])):
            self.vorbei = True
            return
        self.x.insert(0, nx)
        self.y.insert(0, ny)
        if (nx, ny) == (self.fx, self.fy):
            self.score += 1
            self._futter()
        else:
            self.x.pop()
            self.y.pop()

    def zeichnen(self, o, best):
        o.text("Snake %d" % self.score, 0, 0)
        o.text("Top %d" % best, 72, 0)
        o.rect(0, 8, 128, 56, 1)
        for a, b in zip(self.x, self.y):
            o.fill_rect(a * 4, 8 + b * 4, 4, 4, 1)
        o.rect(self.fx * 4, 8 + self.fy * 4, 4, 4, 1)
        o.pixel(self.fx * 4 + 2, 8 + self.fy * 4 + 2, 1)


class Pong:
    STEP = 30
    BEZ = "Pong"
    H = 14

    def __init__(self):
        self.score = 0                   # eigene Punkte
        self.gegner = 0
        self.vorbei = False
        self.pause = False
        self.py = 36.0
        self.ay = 36.0
        self._ball(1)

    @property
    def tempo(self):
        return self.STEP

    def _ball(self, richtung):
        self.bx, self.by = 64.0, 36.0
        self.vx = 1.6 * richtung
        self.vy = random.choice((-1.0, -0.6, 0.6, 1.0))

    def dreh(self, r):
        self.py = min(64 - self.H / 2, max(8 + self.H / 2, self.py + 5 * (1 if r > 0 else -1)))

    def klick(self):
        if self.vorbei:
            self.__init__()
        else:
            self.pause = not self.pause

    def schritt(self):
        if self.vorbei or self.pause:
            return
        self.bx += self.vx
        self.by += self.vy
        if self.by < 9 or self.by > 62:
            self.vy = -self.vy
            self.by = min(62, max(9, self.by))
        # Gegner folgt dem Ball, aber nicht perfekt
        self.ay += max(-1.5, min(1.5, self.by - self.ay))
        self.ay = min(64 - self.H / 2, max(8 + self.H / 2, self.ay))
        if self.vx < 0 and self.bx <= 5 and abs(self.by - self.py) <= self.H / 2 + 1:
            self.vx = min(3.5, -self.vx * 1.06)
            self.vy = (self.by - self.py) / (self.H / 2) * 1.6
            self.bx = 5
        elif self.vx > 0 and self.bx >= 122 and abs(self.by - self.ay) <= self.H / 2 + 1:
            self.vx = max(-3.5, -self.vx * 1.06)
            self.vy = (self.by - self.ay) / (self.H / 2) * 1.6
            self.bx = 122
        elif self.bx < 0:
            self.gegner += 1
            self._ball(1)
        elif self.bx > 127:
            self.score += 1
            self._ball(-1)
        if self.score >= 7 or self.gegner >= 7:
            self.vorbei = True

    def zeichnen(self, o, best):
        o.text("%d" % self.score, 40, 0)
        o.text(":", 60, 0)
        o.text("%d" % self.gegner, 80, 0)
        o.hline(0, 8, 128, 1)
        for y in range(10, 64, 6):
            o.vline(64, y, 3, 1)
        h = int(self.H / 2)
        o.fill_rect(1, int(self.py) - h, 3, self.H, 1)
        o.fill_rect(124, int(self.ay) - h, 3, self.H, 1)
        o.fill_rect(int(self.bx) - 1, int(self.by) - 1, 3, 3, 1)


class Ausbrechen:
    STEP = 30
    BEZ = "Ausbrechen"

    def __init__(self, leben=3, score=0, tempo=1.4):
        self.leben = leben
        self.score = score
        self.v = tempo
        self.vorbei = False
        self.pause = False
        self.px = 56.0
        self.steine = [[True] * 8 for _ in range(4)]
        self._ball()

    @property
    def tempo(self):
        return self.STEP

    def _ball(self):
        self.bx, self.by = self.px + 8, 52.0
        self.vx = random.choice((-1, 1)) * self.v * 0.7
        self.vy = -self.v

    def dreh(self, r):
        self.px = min(112.0, max(0.0, self.px + 7 * (1 if r > 0 else -1)))

    def klick(self):
        if self.vorbei:
            self.__init__()
        else:
            self.pause = not self.pause

    def schritt(self):
        if self.vorbei or self.pause:
            return
        self.bx += self.vx
        self.by += self.vy
        if self.bx < 1 or self.bx > 126:
            self.vx = -self.vx
            self.bx = min(126, max(1, self.bx))
        if self.by < 9:
            self.vy = abs(self.vy)
        spalte, zeile = int(self.bx // 16), int((self.by - 10) // 7)
        if 0 <= zeile < 4 and 0 <= spalte < 8 and self.steine[zeile][spalte]:
            self.steine[zeile][spalte] = False
            self.vy = -self.vy
            self.score += 10
            if not any(any(z) for z in self.steine):          # Runde geschafft: schneller
                self.__init__(self.leben, self.score, min(2.6, self.v + 0.25))
        if self.vy > 0 and 58 <= self.by <= 61 and self.px - 1 <= self.bx <= self.px + 17:
            self.vy = -abs(self.vy)
            self.vx = (self.bx - (self.px + 8)) / 8 * 1.8
            self.by = 57
        elif self.by > 64:
            self.leben -= 1
            if self.leben <= 0:
                self.vorbei = True
            else:
                self._ball()

    def zeichnen(self, o, best):
        o.text("%d" % self.score, 0, 0)
        o.text("Top %d" % best, 56, 0)
        o.text("L%d" % self.leben, 112, 0)
        for r in range(4):
            for c in range(8):
                if self.steine[r][c]:
                    o.fill_rect(c * 16 + 1, 10 + r * 7, 14, 5, 1)
        o.fill_rect(int(self.px), 60, 16, 3, 1)
        o.fill_rect(int(self.bx) - 1, int(self.by) - 1, 2, 2, 1)


class Spiele(App):
    name = "Spiele"
    icon = ui.IC_SPIEL
    zeige_netz = False

    def start(self):
        self.menue = Liste()
        self.spiel = None
        self.rekord = self.laden({})
        self.modul = None
        self.gezaehlt = False
        self.t = 0

    def _best(self):
        return self.rekord.get(self.spiel.BEZ, 0) if self.spiel else 0

    def dreh(self, richtung):
        if self.spiel:
            self.spiel.dreh(richtung)
        else:
            self.menue.dreh(richtung, len(SPIELE))

    def klick(self):
        if self.spiel:
            self.spiel.klick()
            self.gezaehlt = self.spiel.vorbei
        else:
            i = self.menue.i
            if MODULE[i]:
                self.modul = MODULE[i]
                self.spiel = __import__(MODULE[i]).Spiel()      # grosse Spiele erst bei Bedarf laden
            else:
                self.modul = None
                self.spiel = (Snake, Pong, Ausbrechen)[i]()
            self.gezaehlt = False
            self.t = time.ticks_ms()
            self.takt = 40

    def lang(self):
        if self.spiel:
            self.spiel = None
            if self.modul:
                import sys
                sys.modules.pop(self.modul, None)
            self.takt = 100
            return True
        return False

    def tick(self, jetzt):
        s = self.spiel
        if not s:
            return
        n = 0
        while time.ticks_diff(jetzt, self.t) >= s.tempo and n < 4:
            self.t = time.ticks_add(self.t, s.tempo)
            s.schritt()
            n += 1
        if n == 4:
            self.t = jetzt
        if s.vorbei and not self.gezaehlt:
            self.gezaehlt = True
            if s.BEZ == "Pong":
                punkte = s.score if s.score > s.gegner else 0
            else:
                punkte = s.score
            if punkte > self.rekord.get(s.BEZ, 0):
                self.rekord[s.BEZ] = punkte
                self.speichern(self.rekord)

    def bild(self, oled, jetzt, frame):
        s = self.spiel
        if s is None:
            ui.titel(oled, "Spiele")
            self.menue.zeichnen(oled, ["%-9s%3d" % (n, self.rekord.get(n, 0)) for n in SPIELE])
            ui.zurueck(oled, "Start")
            return
        oled.band = "spiel"                 # Farb-Display: bunte Streifen statt einer Farbe
        s.zeichnen(oled, self._best())
        if s.vorbei:
            oled.fill_rect(20, 24, 88, 24, 0)
            oled.rect(20, 24, 88, 24, 1)
            if s.BEZ == "Pong":
                ui.mitte(oled, "Du gewinnst!" if s.score > s.gegner else "Verloren", 28)
            else:
                ui.mitte(oled, "Game over", 28)
            ui.mitte(oled, "Klick=neu", 38)
        elif s.pause:
            ui.mitte(oled, "PAUSE", 28)


APP = Spiele