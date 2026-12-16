# Farb-Display ST7789 (1,3", 240x240, SPI) als Anzeige fuer das 128x64-Bild.
# Verdrahtung: SCL=GP6, SDA=GP7, DC=GP8, RES=GP9, BLK=GP16 (CS gibt es bei diesen Modulen meist nicht)
import time
import micropython
from machine import Pin, SPI

PIN_SCK, PIN_MOSI, PIN_DC, PIN_RES, PIN_BLK = 6, 7, 8, 9, 16


def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


# Farbschemata: (Vordergrund, Hintergrund)
FARBEN = {
    "gruen": (rgb(80, 255, 120), rgb(0, 12, 4)),
    "bernstein": (rgb(255, 176, 0), rgb(16, 8, 0)),
    "weiss": (rgb(255, 255, 255), rgb(0, 0, 0)),
    "blau": (rgb(255, 255, 255), rgb(0, 24, 96)),
    "cyan": (rgb(120, 230, 255), rgb(0, 8, 16)),
}
# MADCTL und Versatz des 240x240-Fensters im 240x320-Speicher je Drehung
DREHUNG = {0: (0x00, 0, 0), 1: (0x60, 0, 0), 2: (0xC0, 0, 80), 3: (0xA0, 80, 0)}

HOEHE = 120          # 64 Zeilen * 1,875
Y0 = 60              # Bild mittig (je 60 Zeilen Rand oben/unten)


@micropython.viper
def _skalieren(src: ptr8, dst: ptr8, hf: int, lf: int, hb: int, lb: int):
    """128x64 (1 Bit, senkrechte Bytes) -> 240x120 RGB565 (Faktor 1,875)."""
    i = 0
    for dy in range(120):
        sy = (dy * 8) // 15
        zeile = (sy >> 3) * 128
        bit = sy & 7
        for dx in range(240):
            if (src[zeile + (dx * 8) // 15] >> bit) & 1:
                dst[i] = hf
                dst[i + 1] = lf
            else:
                dst[i] = hb
                dst[i + 1] = lb
            i += 2


class TFT:
    def __init__(self, farbe="gruen", drehung=0, spi=None):
        self.spi = spi or SPI(0, baudrate=40_000_000, polarity=1, phase=1, sck=Pin(PIN_SCK), mosi=Pin(PIN_MOSI))
        self.dc = Pin(PIN_DC, Pin.OUT, value=0)
        self.res = Pin(PIN_RES, Pin.OUT, value=1)
        self.blk = Pin(PIN_BLK, Pin.OUT, value=0)
        self.fg, self.bg = FARBEN.get(farbe, FARBEN["gruen"])
        self.madctl, self.xo, self.yo = DREHUNG.get(drehung, DREHUNG[0])
        self.out = bytearray(240 * HOEHE * 2)
        self.alt = bytearray(1024)
        self.t = 0
        self._init()
        self.loeschen()
        self.blk.value(1)

    def _cmd(self, c, daten=b""):
        self.dc.value(0)
        self.spi.write(bytes([c]))
        if daten:
            self.dc.value(1)
            self.spi.write(daten)

    def _init(self):
        self.res.value(0)
        time.sleep_ms(20)
        self.res.value(1)
        time.sleep_ms(120)
        self._cmd(0x01)                      # Software-Reset
        time.sleep_ms(150)
        self._cmd(0x11)                      # Sleep out
        time.sleep_ms(120)
        self._cmd(0x3A, b"\x55")             # 16 Bit/Pixel
        self._cmd(0x36, bytes([self.madctl]))
        self._cmd(0x21)                      # Inversion an (IPS-Module brauchen das)
        self._cmd(0x13)                      # Normal
        time.sleep_ms(10)
        self._cmd(0x29)                      # Display an
        time.sleep_ms(120)

    def _fenster(self, y0, y1):
        x0, x1 = self.xo, self.xo + 239
        y0, y1 = y0 + self.yo, y1 + self.yo
        self._cmd(0x2A, bytes([x0 >> 8, x0 & 255, x1 >> 8, x1 & 255]))
        self._cmd(0x2B, bytes([y0 >> 8, y0 & 255, y1 >> 8, y1 & 255]))
        self._cmd(0x2C)
        self.dc.value(1)

    def loeschen(self):
        hb, lb = self.bg >> 8, self.bg & 255
        for i in range(0, len(self.out), 2):
            self.out[i] = hb
            self.out[i + 1] = lb
        self._fenster(0, 239)
        for _ in range(2):                   # 240 Zeilen = 2 x 120
            self.spi.write(self.out)

    def zeige(self, buf):
        """buf: 1024 Byte (MONO_VLSB). Sendet nur, wenn sich das Bild geaendert hat (max. ~25 Bilder/s)."""
        jetzt = time.ticks_ms()
        if time.ticks_diff(jetzt, self.t) < 40 or buf == self.alt:
            return
        self.t = jetzt
        self.alt[:] = buf
        _skalieren(self.alt, self.out, self.fg >> 8, self.fg & 255, self.bg >> 8, self.bg & 255)
        self._fenster(Y0, Y0 + HOEHE - 1)
        self.spi.write(self.out)