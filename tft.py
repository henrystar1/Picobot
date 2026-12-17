# Farb-Display ST7789 (1,3", 240x240, SPI) als Anzeige fuer das 128x64-Bild.
# Verdrahtung: SCL=GP6, SDA=GP7, DC=GP8, RES=GP9, BLK=GP16 (CS gibt es bei diesen Modulen meist nicht)
import time
import array
import framebuf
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

def fc(r, g, b):
    """Farbe fuers framebuf (RGB565, Bytes vertauscht, passt zum Senden an das Display)."""
    v = rgb(r, g, b)
    return ((v & 255) << 8) | (v >> 8)


# Comic-Farben
SCHWARZ = fc(0, 0, 0)
WEISS = fc(255, 255, 255)
GELB = fc(255, 224, 40)
ROT = fc(240, 40, 60)
NAVY = fc(20, 24, 70)
KARTE = fc(50, 70, 150)
HELLBLAU = fc(120, 210, 255)
WAL = fc(40, 130, 230)
BAUCH = fc(200, 235, 255)
TIEFBLAU = fc(10, 60, 150)
PALETTE = (fc(240, 60, 80), fc(255, 150, 20), fc(40, 190, 90), fc(40, 150, 240), fc(170, 80, 220),
           fc(255, 90, 170), fc(20, 190, 200))
SICHTBAR = 5         # Menue-Zeilen auf dem Farb-Display
LISTE_Z = 4          # Zeilen in den Listen-Menues der Apps (darunter die Fusszeile)

# Farbindex 1..15 fuer die Farbebene (VirtOled.farbe): 2 Byte je Eintrag (RGB565, Hi/Lo), 0 = Zeilenfarbe
_PAL = ((0, 0, 0), (240, 50, 60), (255, 150, 20), (255, 224, 40), (50, 200, 90), (40, 210, 230), (70, 120, 255),
        (170, 80, 220), (255, 110, 180), (255, 255, 255), (200, 110, 60), (130, 140, 160), (20, 120, 60),
        (200, 205, 215), (30, 60, 150), (110, 60, 40))


HOEHE = 120          # 64 Zeilen * 1,875
Y0 = 60              # Bild mittig (je 60 Zeilen Rand oben/unten)


@micropython.viper
def _skalieren(src: ptr8, dst: ptr8, tab: ptr8, plane: ptr8, pal: ptr8, d0: int):
    """128 Breite (1 Bit, senkrechte Bytes) -> 240 Breite RGB565 (Faktor 1,875), 120 Zeilen ab Zielzeile d0.
    tab: je Quellzeile 4 Byte (Vorder-/Hintergrund), plane: Farbindex je Pixel, pal: Palette (2 Byte je Index)."""
    i = 0
    for dy in range(120):
        sy = ((d0 + dy) * 8) // 15
        t = sy * 4
        hf = tab[t]
        lf = tab[t + 1]
        hb = tab[t + 2]
        lb = tab[t + 3]
        zeile = (sy >> 3) * 128
        pz = sy * 128
        bit = sy & 7
        for dx in range(240):
            sx = (dx * 8) // 15
            if (src[zeile + sx] >> bit) & 1:
                k = plane[pz + sx]
                if k:
                    dst[i] = pal[k * 2]
                    dst[i + 1] = pal[k * 2 + 1]
                else:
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
        self.alt2 = bytearray(2048)          # Bild der grossen 128x128-Leinwand (Spiele, Home, Drucker)
        self.tab = bytearray(512)            # Farbe je Bildzeile (Titel gelb, Fuss hellblau, Spiele bunt)
        self.pal = bytearray(32)
        for k in range(16):
            v = rgb(*_PAL[k])
            self.pal[k * 2], self.pal[k * 2 + 1] = v >> 8, v & 255
        self.hoch = False
        self.band = None
        self.leer = bytearray(128 * 128)   # Ersatz, falls ein Bild ohne Farbebene kommt
        self.fb = framebuf.FrameBuffer(self.out, 240, HOEHE, framebuf.RGB565)
        self.gb = bytearray(8)
        self.g = framebuf.FrameBuffer(self.gb, 8, 8, framebuf.MONO_HLSB)
        self.key = None
        self.voll = False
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

    def _tabelle(self, band, zeilen):
        """Farben je Quellzeile: 'app' = gelber Titel, Inhalt im Schema, hellblauer Fuss; 'spiel' = bunte Streifen."""
        t, b = self.tab, self.bg
        for sy in range(zeilen):
            if band == "spiel":
                f = rgb(255, 224, 40) if sy < 10 else _SPIEL[(sy >> 3) % 7]
                b = rgb(0, 6 + sy * 64 // zeilen // 3, 24 + sy * 64 // zeilen)
            else:
                f = rgb(255, 224, 40) if sy < 10 else rgb(120, 210, 255) if sy >= zeilen - 10 else self.fg
            t[sy * 4], t[sy * 4 + 1], t[sy * 4 + 2], t[sy * 4 + 3] = f >> 8, f & 255, b >> 8, b & 255

    def zeige(self, buf, band="app", plane=None):
        """buf: 1024 Byte (128x64) oder 2048 Byte (128x128), MONO_VLSB. Sendet nur, wenn sich das Bild geaendert hat."""
        jetzt = time.ticks_ms()
        hoch = len(buf) > 1024
        alt = self.alt2 if hoch else self.alt
        if time.ticks_diff(jetzt, self.t) < 40 or (buf == alt and band == self.band and hoch == self.hoch):
            return
        if band != self.band or hoch != self.hoch:
            self.band = band
            self._tabelle(band, 128 if hoch else 64)
        self.t = jetzt
        self.key = None
        if self.voll or hoch != self.hoch:   # vorher Vollbild oder anderes Format: erst aufraeumen
            self.voll = False
            self.hoch = hoch
            self.loeschen()
            self.alt[:] = b"\xff" * 1024
            self.alt2[:] = b"\xff" * 2048
        alt[:] = buf
        if plane is None:
            plane = self.leer
        if hoch:
            for h in (0, 120):
                _skalieren(alt, self.out, self.tab, plane, self.pal, h)
                self._fenster(h, h + HOEHE - 1)
                self.spi.write(self.out)
        else:
            _skalieren(alt, self.out, self.tab, plane, self.pal, 0)
            self._fenster(Y0, Y0 + HOEHE - 1)
            self.spi.write(self.out)

    # ---- Comic-Oberflaeche in voller Aufloesung (240x240, Farbe) ----
    # Gezeichnet wird in zwei Haelften (je 240x120) in denselben Puffer, damit kein zusaetzlicher RAM noetig ist.

    def _halbe(self, f, *a):
        self.voll = True
        for h in (0, 120):
            f(self.fb, h, *a)
            self._fenster(h, h + 119)
            self.spi.write(self.out)

    def _text(self, fb, oy, s, x, y, sc, col, schatten=True):
        """Grosse Schrift (8x8-Zeichensatz, sc-fach vergroessert), optional mit schwarzem Comic-Schatten."""
        if y + 8 * sc + 2 <= oy or y >= oy + HOEHE:
            return
        for durchgang in ((2, 0) if schatten else (0,)):
            cx = x
            for ch in s:
                self.g.fill(0)
                self.g.text(ch, 0, 0, 1)
                f = col if durchgang == 0 else SCHWARZ
                for r in range(8):
                    b = self.gb[r]
                    if b:
                        for c in range(8):
                            if b & (128 >> c):
                                fb.fill_rect(cx + c * sc + durchgang, y + r * sc + durchgang - oy, sc, sc, f)
                cx += 8 * sc

    def _rrect(self, fb, oy, x, y, w, h, r, col):
        fb.fill_rect(x + r, y - oy, w - 2 * r, h, col)
        fb.fill_rect(x, y + r - oy, w, h - 2 * r, col)

    def _icon(self, fb, oy, bits, x, y, sc, col):
        for r in range(8):
            for c in range(8):
                if bits[r] & (128 >> c):
                    fb.fill_rect(x + c * sc, y + r * sc - oy, sc, sc, col)

    def _menue(self, fb, oy, eintraege, auswahl, oben, version):
        fb.fill(NAVY)
        # Kopfzeile: gelbes Comic-Panel mit Rasterpunkten
        fb.fill_rect(0, 0 - oy, 240, 30, GELB)
        for yy in range(3, 28, 6):
            for xx in range(3 + (yy // 6 % 2) * 3, 240, 6):
                fb.pixel(xx, yy - oy, fc(255, 170, 40))
        fb.fill_rect(0, 30 - oy, 240, 3, SCHWARZ)
        self._text(fb, oy, "PICOBOT", 8, 7, 2, ROT)
        self._text(fb, oy, version, 240 - 8 * len(version) - 6, 11, 1, SCHWARZ, False)
        n = len(eintraege)
        for z in range(min(SICHTBAR, n)):
            i = oben + z
            name, bild = eintraege[i]
            x, y, w, h = 6, 37 + z * 40, 218, 36
            sel = i == auswahl
            if sel:
                self._rrect(fb, oy, x + 4, y + 4, w, h, 6, SCHWARZ)         # Schatten
            self._rrect(fb, oy, x - 2, y - 2, w + 4, h + 4, 7, SCHWARZ)     # Umriss
            self._rrect(fb, oy, x, y, w, h, 6, GELB if sel else KARTE)
            cx, cy = x + 20, y + 18
            fb.ellipse(cx, cy - oy, 16, 16, SCHWARZ, True)
            fb.ellipse(cx, cy - oy, 14, 14, PALETTE[i % len(PALETTE)], True)
            self._icon(fb, oy, bild, cx - 8, cy - 8, 2, WEISS)
            self._text(fb, oy, name[:11], x + 42, y + 10, 2, SCHWARZ if sel else WEISS, not sel)
        # Rollbalken
        fb.fill_rect(231, 37 - oy, 7, 198, SCHWARZ)
        fb.fill_rect(232, 38 - oy, 5, 196, KARTE)
        if n > SICHTBAR:
            hh = max(16, 196 * SICHTBAR // n)
            pos = 38 + (196 - hh) * oben // (n - SICHTBAR)
            fb.fill_rect(232, pos - oy, 5, hh, ROT)

    def menue(self, eintraege, auswahl, version):
        """Hauptmenue in Farbe: gelb hinterlegte Auswahl, bunte Icon-Blasen, Comic-Rahmen."""
        n = len(eintraege)
        oben = min(max(0, auswahl - 2), max(0, n - SICHTBAR))
        key = (auswahl, oben, n)
        if key == self.key:
            return
        self.key = key
        self._halbe(self._menue, eintraege, auswahl, oben, version)

    def _boot(self, fb, oy, version):
        fb.fill(NAVY)
        # Comic-Explosion hinter dem Roboter
        pts = array.array("h")
        for k in range(24):
            r = 112 if k % 2 == 0 else 78
            # grobe Kreispunkte ohne math: 24 feste Richtungen
            dx, dy = _DIR[k]
            pts.append(dx * r // 100)
            pts.append(dy * r // 100)
        fb.poly(120, 100 - oy, pts, SCHWARZ, True)
        fb.poly(120, 100 - oy, array.array("h", [(v * 94) // 100 for v in pts]), GELB, True)
        # Roboterkopf
        self._rrect(fb, oy, 78, 66, 84, 70, 10, SCHWARZ)
        self._rrect(fb, oy, 82, 70, 76, 62, 8, fc(120, 220, 255))
        fb.fill_rect(118, 48 - oy, 4, 20, SCHWARZ)
        fb.ellipse(120, 46 - oy, 8, 8, SCHWARZ, True)
        fb.ellipse(120, 46 - oy, 6, 6, ROT, True)
        for ex in (98, 128):
            fb.fill_rect(ex - 2, 84 - oy, 20, 20, SCHWARZ)
            fb.fill_rect(ex, 86 - oy, 16, 16, WEISS)
            fb.fill_rect(ex + 5, 91 - oy, 7, 7, SCHWARZ)
        fb.fill_rect(98, 116 - oy, 44, 4, SCHWARZ)
        fb.fill_rect(66, 88 - oy, 12, 24, SCHWARZ)
        fb.fill_rect(162, 88 - oy, 12, 24, SCHWARZ)
        self._text(fb, oy, "PICOBOT", 36, 158, 3, ROT)
        self._text(fb, oy, version, 120 - 8 * len(version), 196, 2, GELB)

    def boot(self, version):
        self.key = None
        self._halbe(self._boot, version)

    def _sperre(self, fb, oy, frame, name):
        fb.fill(HELLBLAU)
        w = abs(frame % 24 - 12) - 6                         # Schwanz wackelt -6..6
        # Wolken
        for wx, wy in ((40, 40), (190, 60)):
            for dx, rx in ((-14, 16), (0, 20), (16, 14)):
                fb.ellipse(wx + dx, wy - oy, rx, 12, WEISS, True)
        # Schwanzflosse (erst schwarz versetzt = Umriss, dann blau)
        fl = (50, 112, 20, 92 + w, 6, 100 + w, 28, 124, 6, 148 - w, 20, 156 - w, 50, 138)
        for ox, oyy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
            fb.poly(ox, oyy - oy, array.array("h", fl), SCHWARZ, True)
        fb.poly(0, -oy, array.array("h", fl), WAL, True)
        # Koerper
        fb.ellipse(110, 130 - oy, 89, 52, SCHWARZ, True)
        fb.ellipse(110, 130 - oy, 85, 48, WAL, True)
        fb.ellipse(124, 150 - oy, 62, 20, BAUCH, True)
        # Auge, Backe, Laecheln
        fb.ellipse(172, 116 - oy, 11, 11, SCHWARZ, True)
        fb.ellipse(172, 116 - oy, 9, 9, WEISS, True)
        fb.ellipse(175, 117 - oy, 4, 4, SCHWARZ, True)
        fb.ellipse(160, 138 - oy, 8, 5, fc(255, 130, 170), True)
        for a, b, c, d in ((166, 146, 180, 154), (180, 154, 196, 150), (166, 147, 180, 155), (180, 155, 196, 151)):
            fb.line(a, b - oy, c, d - oy, SCHWARZ)
        # Fontaene
        for k in range(5):
            h = (frame * 3 + k * 9) % 44
            dx = (k - 2) * (h // 4 + 2)
            fb.ellipse(112 + dx, 76 - h - oy, 5, 5, SCHWARZ, True)
            fb.ellipse(112 + dx, 76 - h - oy, 3, 3, WEISS, True)
        fb.fill_rect(110, 78 - oy, 4, 8, WEISS)
        # Wellen
        fb.fill_rect(0, 196 - oy, 240, 44, TIEFBLAU)
        for k in range(-1, 8):
            wx = k * 36 + (frame * 3) % 36
            wy = 186 + (6 if k % 2 else 0)
            fb.ellipse(wx, wy - oy, 22, 12, SCHWARZ, True)
            fb.ellipse(wx, wy - oy, 19, 9, WAL, True)
        fb.fill_rect(0, 200 - oy, 240, 40, TIEFBLAU)
        # Name oben im Comic-Schild
        name = name[:14]
        bw = 16 * len(name) + 16
        bx = (240 - bw) // 2
        self._rrect(fb, oy, bx - 2, 4, bw + 4, 28, 6, SCHWARZ)
        self._rrect(fb, oy, bx, 6, bw, 24, 5, GELB)
        self._text(fb, oy, name, bx + 8, 10, 2, SCHWARZ, False)
        self._text(fb, oy, "Klick = weiter", 120 - 56, 222, 1, WEISS, False)

    def sperre(self, frame, name):
        """Sperrbildschirm: bunter Comic-Wal mit Fontaene und Wellen."""
        self.key = None
        self._halbe(self._sperre, frame, name)


    def _liste(self, fb, oy, kopf, rechts, texte, auswahl, oben, fuss, info, zeilen):
        fb.fill(NAVY)
        fb.fill_rect(0, 0 - oy, 240, 30, GELB)
        for yy in range(3, 28, 6):
            for xx in range(3 + (yy // 6 % 2) * 3, 240, 6):
                fb.pixel(xx, yy - oy, fc(255, 170, 40))
        fb.fill_rect(0, 30 - oy, 240, 3, SCHWARZ)
        frei = 224 - (8 * len(rechts) + 8 if rechts else 0)
        sc = 2 if len(kopf) * 16 <= frei else 1
        self._text(fb, oy, kopf[:frei // (8 * sc)], 8, 7 if sc == 2 else 11, sc, ROT)
        if rechts:
            self._text(fb, oy, rechts, 240 - 8 * len(rechts) - 6, 11, 1, SCHWARZ, False)
        n = len(texte)
        for z in range(min(zeilen, n)):
            i = oben + z
            name = texte[i]
            x, y, w, h = 6, 37 + z * 40, 218, 36
            sel = i == auswahl
            if sel:
                self._rrect(fb, oy, x + 4, y + 4, w, h, 6, SCHWARZ)         # Schatten
            self._rrect(fb, oy, x - 2, y - 2, w + 4, h + 4, 7, SCHWARZ)     # Umriss
            self._rrect(fb, oy, x, y, w, h, 6, GELB if sel else KARTE)
            fb.ellipse(x + 18, y + 18 - oy, 12, 12, SCHWARZ, True)
            fb.ellipse(x + 18, y + 18 - oy, 10, 10, PALETTE[i % len(PALETTE)], True)
            if len(name) <= 11:
                self._text(fb, oy, name, x + 38, y + 10, 2, SCHWARZ if sel else WEISS, not sel)
            else:
                self._text(fb, oy, name[:21], x + 38, y + 14, 1, SCHWARZ if sel else WEISS, False)
        hl = zeilen * 40 - 4
        fb.fill_rect(231, 37 - oy, 7, hl, SCHWARZ)
        fb.fill_rect(232, 38 - oy, 5, hl - 2, KARTE)
        if n > zeilen:
            hh = max(16, (hl - 2) * zeilen // n)
            pos = 38 + (hl - 2 - hh) * oben // (n - zeilen)
            fb.fill_rect(232, pos - oy, 5, hh, ROT)
        if info:                                   # Zusatzzeile unter der Liste
            self._rrect(fb, oy, 4, 160, 222, 36, 7, SCHWARZ)
            self._rrect(fb, oy, 6, 162, 218, 32, 6, TIEFBLAU)
            if len(info) <= 12:
                self._text(fb, oy, info, 14, 170, 2, WEISS, False)
            else:
                self._text(fb, oy, info[:24], 14, 174, 1, WEISS, False)
        # Fusszeile: links "lang" = zurueck, rechts die Klick-Aktion
        self._rrect(fb, oy, 4, 200, 222, 38, 7, SCHWARZ)
        self._rrect(fb, oy, 6, 202, 218, 34, 6, HELLBLAU)
        self._text(fb, oy, "<lang", 14, 211, 2, SCHWARZ, False)
        if fuss:
            if len(fuss) <= 8:
                self._text(fb, oy, fuss, 214 - 16 * len(fuss), 211, 2, ROT, False)
            else:
                self._text(fb, oy, fuss[:12], 214 - 8 * len(fuss[:12]), 215, 1, ROT, False)

    def liste(self, kopf, rechts, texte, auswahl, fuss="", info=""):
        """Liste einer App in Farbe: gleicher Comic-Stil wie das Startmenue, unten die Fusszeile."""
        zeilen = 3 if info else LISTE_Z
        n = len(texte)
        auswahl = min(auswahl, max(0, n - 1))
        oben = min(max(0, auswahl - 1), max(0, n - zeilen))
        key = (kopf, rechts, fuss, info, auswahl, tuple(texte))
        if key == self.key:
            return
        self.key = key
        self._halbe(self._liste, kopf or "", rechts or "", texte, auswahl, oben, fuss or "", info or "", zeilen)


# Streifenfarben fuer Spiele (RGB565, nicht vertauscht)
_SPIEL = (rgb(255, 90, 90), rgb(255, 170, 40), rgb(255, 230, 60), rgb(80, 230, 120), rgb(60, 200, 255),
          rgb(150, 120, 255), rgb(255, 110, 200))

# 24 Richtungen (x, y) mal 100, fuer die Comic-Explosion
_DIR = ((100, 0), (97, 26), (87, 50), (71, 71), (50, 87), (26, 97), (0, 100), (-26, 97), (-50, 87), (-71, 71),
        (-87, 50), (-97, 26), (-100, 0), (-97, -26), (-87, -50), (-71, -71), (-50, -87), (-26, -97), (0, -100),
        (26, -97), (50, -87), (71, -71), (87, -50), (97, -26))
