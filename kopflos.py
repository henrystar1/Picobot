# Virtuelles Display + Tasten fuer den Betrieb ohne OLED (Steuerung nur ueber die Website).
import framebuf


class VirtOled(framebuf.FrameBuffer):
    """Verhaelt sich wie das SSD1306, zeichnet aber nur in den Speicher. Die Website holt sich buf.
    Zusaetzlich gibt es eine Farbebene: farbe(i) waehlt eine Palettenfarbe (1..15, siehe tft.PAL) fuer alles,
    was danach gezeichnet wird; 0 = Standardfarbe der Zeile. Nur das Farb-Display wertet sie aus."""

    def __init__(self, w=128, h=64):
        self.width = w
        self.height = h
        self.buf = bytearray(w * h // 8)
        super().__init__(self.buf, w, h, framebuf.MONO_VLSB)
        self.tft = None                  # optional: Farb-Display (tft.py)
        self.band = "app"                # Farbschema auf dem Farb-Display: app | spiel
        self.eigen = False               # True: Farb-Display zeichnet gerade selbst (Menue/Sperre in Farbe)
        self.plane = bytearray(w * h)    # Farbindex je Pixel (0 = Zeilenfarbe)
        self.cur = 0
        self.benutzt = False
        self.kopf = None                 # (Titel, rechts) fuer das farbige Listen-Menue
        self.fuss = None                 # Klick-Aktion in der Fusszeile
        self.liste = None                # (Texte, Auswahl, Info) einer Liste auf dem Bildschirm

    def fill(self, c):
        super().fill(c)
        if self.benutzt:
            n = len(self.plane)
            z = bytes(512)
            for i in range(0, n, 512):
                self.plane[i:i + 512] = z
            self.benutzt = False
        self.cur = 0
        self.kopf = self.fuss = self.liste = None

    def farbe(self, i):
        self.cur = i

    def _pl(self, x, y, w, h):
        c = self.cur
        if c:
            self.benutzt = True
        elif not self.benutzt:
            return
        W = self.width
        x0, x1 = max(0, x), min(W, x + w)
        y0, y1 = max(0, y), min(self.height, y + h)
        if x1 <= x0:
            return
        z = bytes((c,)) * (x1 - x0)
        for yy in range(y0, y1):
            self.plane[yy * W + x0:yy * W + x1] = z

    def fill_rect(self, x, y, w, h, c):
        super().fill_rect(x, y, w, h, c)
        if c:
            self._pl(x, y, w, h)

    def rect(self, x, y, w, h, c, f=False):
        super().rect(x, y, w, h, c, f)
        if c:
            self._pl(x, y, w, h)

    def hline(self, x, y, w, c):
        super().hline(x, y, w, c)
        if c:
            self._pl(x, y, w, 1)

    def vline(self, x, y, h, c):
        super().vline(x, y, h, c)
        if c:
            self._pl(x, y, 1, h)

    def line(self, x1, y1, x2, y2, c):
        super().line(x1, y1, x2, y2, c)
        if c:
            self._pl(min(x1, x2), min(y1, y2), abs(x2 - x1) + 1, abs(y2 - y1) + 1)

    def ellipse(self, x, y, xr, yr, c, f=False):
        super().ellipse(x, y, xr, yr, c, f)
        if c:
            self._pl(x - xr, y - yr, 2 * xr + 1, 2 * yr + 1)

    def pixel(self, x, y, *c):
        if not c:
            return super().pixel(x, y)
        super().pixel(x, y, c[0])
        if c[0]:
            self._pl(x, y, 1, 1)

    def text(self, s, x, y, c=1):
        super().text(s, x, y, c)
        if c:
            self._pl(x, y, 8 * len(s), 8)

    def show(self):
        if self.tft and not self.eigen:
            self.tft.zeige(self.buf, self.band, self.plane)

    def contrast(self, c):
        pass

    def poweron(self):
        pass

    def poweroff(self):
        pass

    def invert(self, v):
        pass

    def write_cmd(self, c):
        pass


def _komp():
    """Tabelle: 8 Bit (senkrecht) -> 4 Bit, je zwei benachbarte Zeilen werden mit ODER zusammengefasst."""
    t = bytearray(256)
    for v in range(256):
        r = 0
        for i in range(4):
            if v & (3 << (2 * i)):
                r |= 1 << i
        t[v] = r
    return t


_KOMP = None


def halbieren(src, dst):
    """128x128-Bild (src, 2048 Byte) auf 128x64 (dst, 1024 Byte) verkleinern - fuer die Website."""
    global _KOMP
    if _KOMP is None:
        _KOMP = _komp()
    k = _KOMP
    for p in range(8):
        a = (2 * p) * 128
        b = a + 128
        o = p * 128
        for x in range(128):
            dst[o + x] = k[src[a + x]] | (k[src[b + x]] << 4)


class Eingabe:
    """Tasten von der Website: l/r drehen, k Klick, g langer Druck."""

    def __init__(self):
        self.dreh = 0
        self.klick = False
        self.lang = False

    def geben(self, t, n=1):
        n = max(1, min(n, 20))
        if t == "r":
            self.dreh += n
        elif t == "l":
            self.dreh -= n
        elif t == "k":
            self.klick = True
        elif t == "g":
            self.lang = True

    def nehmen(self):
        d, k, l = self.dreh, self.klick, self.lang
        self.dreh, self.klick, self.lang = 0, False, False
        return d, k, l
