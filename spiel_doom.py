# Doom (Mini): Ego-Shooter mit Raycasting. Drehen = umschauen, Klick = losgehen/stehenbleiben.
# Geschossen wird automatisch, sobald ein Monster im Fadenkreuz ist. Kill = 1 Punkt.
import math
import random


def _nix(i):
    pass


MONSTER = (7, 1, 5, 3, 8, 2)       # Farbindex je Monster (lila, rot, cyan, gelb, rosa, orange)


def _hyp(a, b):
    return math.sqrt(a * a + b * b)

KARTE = ("################",
         "#..............#",
         "#..####....#...#",
         "#..#........#..#",
         "#..#..#####.#..#",
         "#.....#...#....#",
         "#.###.#.#.#.##.#",
         "#.#...#.#...#..#",
         "#.#.###.#####..#",
         "#...#.........##",
         "###.#.#######..#",
         "#...#.#.....#..#",
         "#.###.#.###.#.##",
         "#.....#.#......#",
         "#..##.....#..#.#",
         "################")
STRAHLEN = 32                  # 32 Spalten a 4 Pixel (Pico rechnet im Python-Tempo)
BR = 128 // STRAHLEN
FOV = 1.1
ZEIT_TEMPO = 90
SCHRITT = 0.14
MAXD = 14.0


def frei(x, y):
    return 0 <= int(x) < 16 and 0 <= int(y) < 16 and KARTE[int(y)][int(x)] == "."


def strahl(px, py, a):
    """Entfernung und Seite der naechsten Wand in Blickrichtung a (DDA)."""
    dx, dy = math.cos(a), math.sin(a)
    mx, my = int(px), int(py)
    ddx = abs(1 / dx) if dx else 1e9
    ddy = abs(1 / dy) if dy else 1e9
    if dx < 0:
        sx, sdx = -1, (px - mx) * ddx
    else:
        sx, sdx = 1, (mx + 1 - px) * ddx
    if dy < 0:
        sy, sdy = -1, (py - my) * ddy
    else:
        sy, sdy = 1, (my + 1 - py) * ddy
    for _ in range(40):
        if sdx < sdy:
            sdx += ddx
            mx += sx
            seite = 0
        else:
            sdy += ddy
            my += sy
            seite = 1
        if not (0 <= mx < 16 and 0 <= my < 16) or KARTE[my][mx] == "#":
            return (sdx - ddx if seite == 0 else sdy - ddy), seite
    return MAXD, 0


class Spiel:
    BEZ = "Doom"
    tempo = ZEIT_TEMPO

    def __init__(self, h=64):
        self.h = h
        self.gross = h > 64
        self.vh = h - 8                  # Hoehe des 3D-Fensters (darunter die Anzeige)
        self.cy = self.vh // 2
        self.sk = self.vh / 56
        self.nr = 0
        self.px, self.py, self.a = 1.5, 1.5, 0.3
        self.leben = 100
        self.score = 0
        self.welle = 0
        self.geht = False
        self.vorbei = False
        self.pause = False
        self.feind = []
        self.t = 0
        self.blitz = 0
        self.cols = []
        self.zb = [MAXD] * STRAHLEN
        self._welle()
        self._rendern()

    def _welle(self):
        self.welle += 1
        n = min(8, 2 + self.welle)
        while len(self.feind) < n:
            x, y = random.randrange(1, 15) + 0.5, random.randrange(1, 15) + 0.5
            if frei(x, y) and _hyp(x - self.px, y - self.py) > 5:
                self.nr += 1
                self.feind.append([x, y, 3, 0, MONSTER[self.nr % 6]])

    def dreh(self, r):
        if not self.vorbei:
            self.a += 0.26 * (1 if r > 0 else -1)

    def klick(self):
        if self.vorbei:
            self.__init__(self.h)
        else:
            self.geht = not self.geht

    def _sicht(self, x, y):
        """Freie Sicht zwischen Spieler und Punkt?"""
        d = _hyp(x - self.px, y - self.py)
        n = int(d * 3) + 1
        for i in range(1, n):
            if not frei(self.px + (x - self.px) * i / n, self.py + (y - self.py) * i / n):
                return False
        return True

    def schritt(self):
        if self.vorbei:
            return
        self.t += 1
        if self.blitz:
            self.blitz -= 1
        if self.geht:
            nx, ny = self.px + math.cos(self.a) * SCHRITT, self.py + math.sin(self.a) * SCHRITT
            if frei(nx, self.py):
                self.px = nx
            if frei(self.px, ny):
                self.py = ny
        for f in self.feind:
            d = _hyp(self.px - f[0], self.py - f[1])
            if d < 9 and self._sicht(f[0], f[1]) and d > 0.7:
                nx, ny = f[0] + (self.px - f[0]) / d * 0.06, f[1] + (self.py - f[1]) / d * 0.06
                if frei(nx, f[1]):
                    f[0] = nx
                if frei(f[0], ny):
                    f[1] = ny
            elif d <= 0.7:
                f[3] += 1
                if f[3] % 5 == 1:
                    self.leben -= 6
                    self.blitz = 0
        if self.leben <= 0:
            self.vorbei = True
        # automatisch schiessen
        if self.t % 3 == 0:
            for f in sorted(self.feind, key=lambda f: _hyp(f[0] - self.px, f[1] - self.py)):
                d = math.atan2(f[1] - self.py, f[0] - self.px) - self.a
                d = (d + math.pi) % (2 * math.pi) - math.pi
                dist = _hyp(f[0] - self.px, f[1] - self.py)
                if abs(d) < 0.14 and dist < 9 and self._sicht(f[0], f[1]):
                    f[2] -= 1
                    self.blitz = 2
                    if f[2] <= 0:
                        self.feind.remove(f)
                        self.score += 1
                        if not self.feind:
                            self._welle()
                    break
        self._rendern()

    def _rendern(self):
        cols = []
        zb = self.zb
        for i in range(STRAHLEN):
            w = self.a + (i / STRAHLEN - 0.5) * FOV
            d, seite = strahl(self.px, self.py, w)
            d *= math.cos(w - self.a)
            zb[i] = d
            h = min(self.vh, int(50 * self.sk / max(d, 0.3)))
            cols.append((i * BR, self.cy - h // 2, h, 0 if d < 2.5 and seite == 0 else 1 if d < 5 else 2, i))
        self.cols = cols
        sprites = []
        for f in self.feind:
            d = math.atan2(f[1] - self.py, f[0] - self.px) - self.a
            d = (d + math.pi) % (2 * math.pi) - math.pi
            if abs(d) < FOV / 2 + 0.3:
                dist = _hyp(f[0] - self.px, f[1] - self.py) * math.cos(d)
                if dist > 0.3:
                    sprites.append((dist, d, f))
        sprites.sort(key=lambda s: -s[0])
        self.sprites = sprites

    def zeichnen(self, o, best):
        f = getattr(o, "farbe", _nix)
        vh, cy = self.vh, self.cy
        if self.gross:                                   # Decke und Boden in Farbe
            f(14)
            o.fill_rect(0, 0, 128, cy, 1)
            f(12)
            o.fill_rect(0, cy, 128, vh - cy, 1)
        for x, y, h, t, i in self.cols:
            f((10, 15, 11)[t])                           # Waende: nah hell/dunkel nach Seite, fern grau
            if t == 0 or self.gross:
                o.fill_rect(x, y, BR, h, 1)
            elif t == 1:
                o.vline(x + 1, y, h, 1)
                o.vline(x + 3, y, h, 1)
                if i % 2:
                    o.vline(x, y, h, 1)
            else:
                o.hline(x, y, BR, 1)
                o.hline(x, y + h - 1, BR, 1)
                if i % 2 == 0:
                    o.vline(x + 1, y, h, 1)
        for dist, d, fe in self.sprites:
            groesse = min(vh + 4, int(48 * self.sk / dist))
            cx = int((0.5 + d / FOV) * 128)
            breite = max(2, groesse * 6 // 10)
            y = cy - groesse // 2
            for x in range(cx - breite // 2, cx + breite // 2, BR):
                i = x // BR
                if 0 <= i < STRAHLEN and dist < self.zb[i]:
                    o.fill_rect(x, y, BR, groesse, 0)
                    f(fe[4])                             # jedes Monster hat seine eigene Farbe
                    o.fill_rect(x, y + 1, BR if (x // BR + y) % 2 else BR - 2, groesse - 2, 1)
            if groesse > 8 and 0 <= cx // BR < STRAHLEN and dist < self.zb[cx // BR]:
                e = max(1, groesse // 6)
                o.fill_rect(cx - breite // 4 - 1, y + groesse // 4, e, e, 0)
                o.fill_rect(cx + breite // 4, y + groesse // 4, e, e, 0)
                o.fill_rect(cx - breite // 6, y + groesse * 2 // 3, breite // 3 + 1, max(1, e // 2), 0)
        # Fadenkreuz und Waffe
        o.hline(60, cy, 3, 0)
        o.pixel(64, cy - 2, 0)
        o.pixel(64, cy + 2, 0)
        o.fill_rect(58, vh - 12, 12, 12, 0)
        f(13)
        o.fill_rect(60, vh - 10, 8, 10, 1)
        o.fill_rect(63, vh - 15, 2, 6, 1)
        if self.blitz:
            f(3)
            o.fill_rect(61, vh - 21, 6, 6, 1)
            o.rect(59, vh - 23, 10, 10, 1)
        # Anzeige unten
        o.fill_rect(0, vh, 128, 8, 0)
        f(0)
        o.hline(0, vh, 128, 1)
        f(1)
        o.text("HP%3d" % max(0, self.leben), 0, vh + 1)
        f(3)
        o.text("K%d W%d" % (self.score, self.welle), 80, vh + 1)
        if not self.geht:
            f(9)
            o.text("Klick=Los", 36, 0)
