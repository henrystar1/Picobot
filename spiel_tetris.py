# Tetris: Drehen = Stein nach links/rechts, Klick = Stein drehen, zweimal schnell klicken = fallen lassen.
import random
import time

B, H = 10, 16                    # Spielfeld 10 x 16 Felder (Zelle: 4 Pixel auf 128x64, 8 Pixel auf 128x128)
FARBEN = (5, 3, 7, 4, 1, 6, 2)   # Farbindex je Stein: I cyan, O gelb, T lila, S gruen, Z rot, J blau, L orange


def _nix(i):
    pass
# Steine (Koordinaten in einer 4x4- bzw. 3x3-Box): I O T S Z J L
FORMEN = (((0, 1), (1, 1), (2, 1), (3, 1)), ((1, 0), (2, 0), (1, 1), (2, 1)), ((1, 0), (0, 1), (1, 1), (2, 1)),
          ((1, 0), (2, 0), (0, 1), (1, 1)), ((0, 0), (1, 0), (1, 1), (2, 1)), ((0, 0), (0, 1), (1, 1), (2, 1)),
          ((2, 0), (0, 1), (1, 1), (2, 1)))
GROESSE = (4, 2, 3, 3, 3, 3, 3)
PUNKTE = (0, 100, 300, 500, 800)


def drehen(zellen, g):
    return tuple((g - 1 - y, x) for x, y in zellen)


class Spiel:
    BEZ = "Tetris"

    def __init__(self, h=64):
        self.h = h
        self.gross = h > 64
        self.Z = 8 if self.gross else 4
        self.X0 = 2 if self.gross else 44
        self.feld = bytearray(B * H)
        self.score = 0
        self.zeilen = 0
        self.vorbei = False
        self.pause = False
        self.naechster = random.randrange(7)
        self.letzter_klick = 0
        self._neu()

    @property
    def level(self):
        return 1 + self.zeilen // 8

    @property
    def tempo(self):
        return max(110, 650 - 50 * (self.level - 1))

    def _neu(self):
        self.art, self.naechster = self.naechster, random.randrange(7)
        self.zellen = FORMEN[self.art]
        self.px, self.py = (B - GROESSE[self.art]) // 2, 0
        if self._kollision(self.zellen, self.px, self.py):
            self.vorbei = True

    def _kollision(self, zellen, px, py):
        for x, y in zellen:
            a, b = px + x, py + y
            if a < 0 or a >= B or b >= H or (b >= 0 and self.feld[b * B + a]):
                return True
        return False

    def _ablegen(self):
        for x, y in self.zellen:
            if self.py + y >= 0:
                self.feld[(self.py + y) * B + self.px + x] = self.art + 1
        voll = 0
        y = H - 1
        while y >= 0:
            if all(self.feld[y * B:(y + 1) * B]):
                self.feld[B:(y + 1) * B] = self.feld[0:y * B]       # alles darueber ein Feld runter
                self.feld[0:B] = bytearray(B)
                voll += 1
            else:
                y -= 1
        self.zeilen += voll
        self.score += PUNKTE[voll] * self.level
        self._neu()

    def _drehe(self):
        neu = drehen(self.zellen, GROESSE[self.art]) if self.art != 1 else self.zellen
        for dx in (0, 1, -1, 2, -2):
            if not self._kollision(neu, self.px + dx, self.py):
                self.zellen, self.px = neu, self.px + dx
                return True
        return False

    def dreh(self, r):
        if self.vorbei or self.pause:
            return
        nx = self.px + (1 if r > 0 else -1)
        if not self._kollision(self.zellen, nx, self.py):
            self.px = nx

    def klick(self):
        if self.vorbei:
            self.__init__(self.h)
            return
        jetzt = time.ticks_ms()
        if time.ticks_diff(jetzt, self.letzter_klick) < 300:         # Doppelklick: erst zurueckdrehen, dann fallen
            for _ in range(3):
                self._drehe()
            while not self._kollision(self.zellen, self.px, self.py + 1):
                self.py += 1
            self._ablegen()
            self.letzter_klick = 0
            return
        self.letzter_klick = jetzt
        self._drehe()

    def schritt(self):
        if self.vorbei or self.pause:
            return
        if self._kollision(self.zellen, self.px, self.py + 1):
            self._ablegen()
        else:
            self.py += 1

    def _zelle(self, o, a, b):
        Z = self.Z
        o.fill_rect(self.X0 + a * Z, b * Z, Z - 1, Z - 1, 1)

    def zeichnen(self, o, best):
        f = getattr(o, "farbe", _nix)
        Z, X0 = self.Z, self.X0
        f(11)
        o.vline(X0 - 2, 0, H * Z, 1)
        o.vline(X0 + B * Z + 1, 0, H * Z, 1)
        for i in range(B * H):
            if self.feld[i]:
                f(FARBEN[self.feld[i] - 1])
                self._zelle(o, i % B, i // B)
        f(FARBEN[self.art])
        for x, y in self.zellen:
            if self.py + y >= 0:
                self._zelle(o, self.px + x, self.py + y)
        if self.gross:                                 # Anzeige rechts neben dem Feld (x = 86 ... 127)
            for farbe, txt, y in ((3, "SCORE", 2), (9, "%5d" % self.score, 12), (2, "TOP", 24), (9, "%d" % best, 34),
                                  (5, "LEVEL", 46), (9, "%d" % self.level, 56), (4, "LINES", 68),
                                  (9, "%d" % self.zeilen, 78), (8, "NEXT", 92)):
                f(farbe)
                o.text(txt, 86, y)
            f(FARBEN[self.naechster])
            for x, y in FORMEN[self.naechster]:
                o.fill_rect(90 + x * 7, 102 + y * 7, 6, 6, 1)
            return
        f(3)
        o.text("SCORE", 0, 0)
        f(9)
        o.text("%5d" % self.score, 0, 9)
        f(5)
        o.text("LEVEL", 0, 24)
        f(9)
        o.text("%d" % self.level, 0, 33)
        f(2)
        o.text("TOP", 0, 48)
        f(9)
        o.text("%d" % best, 0, 56)
        f(8)
        o.text("NEXT", 90, 0)
        f(FARBEN[self.naechster])
        for x, y in FORMEN[self.naechster]:
            o.fill_rect(94 + x * 5, 14 + y * 5, 4, 4, 1)
        f(4)
        o.text("LINES", 88, 40)
        f(9)
        o.text("%d" % self.zeilen, 88, 49)
