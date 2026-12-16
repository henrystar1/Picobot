# Virtuelles Display + Tasten fuer den Betrieb ohne OLED (Steuerung nur ueber die Website).
import framebuf


class VirtOled(framebuf.FrameBuffer):
    """Verhaelt sich wie das SSD1306, zeichnet aber nur in den Speicher. Die Website holt sich buf."""

    def __init__(self, w=128, h=64):
        self.width = w
        self.height = h
        self.buf = bytearray(w * h // 8)
        super().__init__(self.buf, w, h, framebuf.MONO_VLSB)
        self.tft = None                  # optional: Farb-Display (tft.py)
        self.band = "app"                # Farbschema auf dem Farb-Display: app | spiel
        self.eigen = False               # True: Farb-Display zeichnet gerade selbst (Menue/Sperre in Farbe)

    def show(self):
        if self.tft and not self.eigen:
            self.tft.zeige(self.buf, self.band)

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
