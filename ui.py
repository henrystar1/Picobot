# ui.py - Boot-Logo, Hauptmenue und gemeinsame Bildelemente (128x64, 1 Bit)

# 8x8-Icons, 1 Byte je Zeile
IC_WLAN = b"\x3c\x42\x81\x3c\x42\x00\x18\x18"
IC_HOTSPOT = b"\x81\xa5\x5a\x18\x18\x18\x3c\x7e"
IC_BT = b"\x10\x18\x54\x38\x38\x54\x18\x10"
IC_WEB = b"\x3c\x5a\x99\xff\x99\x99\x5a\x3c"
IC_INFO = b"\x3c\x42\x5a\x42\x5a\x5a\x42\x3c"
IC_QR = b"\xee\xaa\xee\x00\x5a\xe4\xae\xea"
IC_SPIEL = b"\x00\x7e\xff\xdb\xdb\xff\xe7\x66"
IC_ROUTER = b"\x24\x24\x24\x24\xff\x81\xa5\xff"
IC_IR = b"\x04\x12\x49\x29\x29\x49\x12\x04"
IC_EINST = b"\x18\x3c\xe7\xc3\xc3\xe7\x3c\x18"
IC_NAME = b"\x3c\x42\xa5\x81\xa5\x99\x42\x3c"
IC_DRUCKER = b"\x3c\x24\xff\x81\xbd\x81\xbd\x81"
IC_UHR = b"\x3c\x42\x91\x91\x8d\x81\x42\x3c"
IC_PORTAL = b"\x3c\x42\x99\xa5\xa5\x99\x42\x3c"
IC_HOME = b"\x18\x3c\x7e\xff\x7e\x7e\x66\x66"
IC_TIMER = b"\x7e\x42\x24\x18\x18\x24\x42\x7e"
IC_STOP = b"\x3c\x18\x3c\x42\x4a\x42\x42\x3c"
IC_RECHNER = b"\x7e\x42\x5a\x42\x6a\x6a\x42\x7e"
IC_WASSER = b"\x00\x00\xff\x81\x99\x81\xff\x00"
IC_SCHRITT = b"\x30\x78\x78\x30\x0c\x1e\x1e\x0c"
IC_WETTER = b"\x00\x1c\x3e\x7f\xff\xff\x7e\x00"
IC_PING = b"\x18\x24\x42\x99\x24\x18\x00\x00"
IC_HAUS = b"\x18\x3c\x7e\xff\xff\xe7\xe7\xff"
IC_LAN = b"\x7e\x42\x7e\x18\x18\xff\x81\xe7"
IC_KOMPASS = b"\x3c\x42\x89\x99\xb1\xa1\x42\x3c"

ZEILEN = 4          # sichtbare Menue-Eintraege
ZEILE_H = 13


def icon8(oled, bits, x, y, c=1):
    for r in range(8):
        for s in range(8):
            if bits[r] & (128 >> s):
                oled.pixel(x + s, y + r, c)


def mitte(oled, s, y, c=1):
    oled.text(s, max(0, (128 - len(s) * 8) // 2), y, c)


def farbe(oled, i):
    """Farbe fuer alles, was danach gezeichnet wird (nur Farb-Display): 1 rot, 2 orange, 3 gelb, 4 gruen, 5 cyan,
    6 blau, 7 lila, 8 rosa, 9 weiss, 10 ziegel, 11 grau, 12 dunkelgruen, 13 hellgrau, 14 dunkelblau, 15 braun; 0 = Standard."""
    f = getattr(oled, "farbe", None)
    if f:
        f(i)


def titel(oled, s, rechts=""):
    oled.kopf = (s, rechts)             # merkt sich das Farb-Display fuers Listen-Menue
    oled.text(s, 0, 0)
    if rechts:
        oled.text(rechts, 128 - 8 * len(rechts), 0)
    oled.hline(0, 9, 128, 1)


def zurueck(oled, aktion=""):
    """Fusszeile jeder App: links 'lang = zurueck', rechts die Klick-Aktion."""
    oled.fuss = aktion
    d = oled.height - 64                # auf der grossen 128x128-Leinwand ganz unten
    oled.hline(0, 54 + d, 128, 1)
    oled.line(0, 59 + d, 3, 56 + d, 1)
    oled.line(0, 59 + d, 3, 62 + d, 1)
    oled.hline(0, 59 + d, 8, 1)
    oled.text("lang", 11, 56 + d)
    if aktion:
        oled.text(aktion, 128 - 8 * len(aktion), 56 + d)


def boot(oled, version):
    # eigener kleiner Roboterkopf mit Antennen-Funken
    oled.rect(50, 8, 28, 22, 1)
    oled.rect(51, 9, 26, 20, 1)
    oled.fill_rect(56, 15, 5, 6, 1)
    oled.fill_rect(67, 15, 5, 6, 1)
    oled.hline(59, 25, 10, 1)
    oled.vline(64, 4, 4, 1)
    oled.fill_rect(63, 2, 3, 3, 1)
    for x1, y1, x2, y2 in ((59, 3, 55, 1), (69, 3, 73, 1), (59, 6, 55, 6), (69, 6, 73, 6)):
        oled.line(x1, y1, x2, y2, 1)
    oled.fill_rect(46, 15, 4, 8, 1)
    oled.fill_rect(78, 15, 4, 8, 1)
    mitte(oled, "PicoBot", 38)
    mitte(oled, version, 52)


def menue(oled, eintraege, auswahl):
    """eintraege = Liste von (name, icon)."""
    n = len(eintraege)
    oben = min(max(0, auswahl - 1), max(0, n - ZEILEN))
    for z in range(min(ZEILEN, n)):
        i = oben + z
        name, bild = eintraege[i]
        y = 6 + z * ZEILE_H
        c = 1
        if i == auswahl:                    # aktive Zeile invertiert, Ecken rund
            oled.fill_rect(0, y, 123, ZEILE_H, 1)
            for ex, ey in ((0, y), (122, y), (0, y + ZEILE_H - 1), (122, y + ZEILE_H - 1)):
                oled.pixel(ex, ey, 0)
            c = 0
        icon8(oled, bild, 4, y + 2, c)
        oled.text(name[:13], 17, y + 3, c)
    # Rollbalken
    for y in range(6, 58, 3):
        oled.pixel(126, y, 1)
    h = max(6, 52 * ZEILEN // n) if n > ZEILEN else 52
    pos = 6 + (52 - h) * oben // max(1, n - ZEILEN)
    oled.fill_rect(125, pos, 3, h, 1)