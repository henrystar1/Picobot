# sperre.py - Sperrbildschirm: kleiner Delfin vor Nachthimmel und Wellen (leicht animiert).
# Wird von main.py gezeichnet, wenn man im Hauptmenue lang drueckt.
import math
from array import array

# Sterne (x, y, Phase)
STERNE = ((8, 14, 0), (30, 22, 5), (52, 12, 9), (74, 20, 3), (96, 11, 7), (118, 24, 12), (14, 30, 8))


def _poly(o, x, y, pts, c=1):
    o.poly(x, y, array("h", pts), c, True)


def _delfin(o, ox, oy, mund, schwanz):
    """Delfin nach rechts schauend. ox/oy = linke obere Ecke, mund 0..6, schwanz -3..3."""
    # Koerper mit runder Stirn und langem Schnabel
    _poly(o, ox, oy, (12, 16, 22, 10, 34, 7, 44, 5, 51, 7, 55, 11, 62, 14, 66, 15, 66, 17, 55, 17,
                      53, 22, 44, 25, 34, 24, 24, 21, 14, 18))
    _poly(o, ox, oy, (37, 7, 27, -2, 28, 9))                                  # Rueckenflosse (nach hinten)
    _poly(o, ox, oy, (14, 17, 5, 12 + schwanz, 1, 12 + schwanz, 7, 18,
                      1, 24 - schwanz, 5, 24 - schwanz))                      # Schwanzflosse
    _poly(o, ox, oy, (44, 23, 38, 32, 49, 25))                                # Brustflosse
    _poly(o, ox, oy, (54, 18, 65, 18 + mund, 62, 20 + mund, 52, 23 + mund // 2))  # Unterkiefer
    o.line(ox + 24, oy + 19, ox + 44, oy + 22, 0)                             # Bauchlinie
    o.pixel(ox + 51, oy + 11, 0)                                              # Auge
    o.pixel(ox + 52, oy + 11, 0)
    o.pixel(ox + 51, oy + 12, 0)
    if mund == 0:
        o.hline(ox + 55, oy + 17, 11, 0)                                      # geschlossener Mund
        o.pixel(ox + 54, oy + 16, 0)                                          # Laecheln
    elif mund > 1:
        o.hline(ox + 55, oy + 17, 11, 0)


def zeichnen(o, frame, name=""):
    """Zeichnet den ganzen Bildschirm (128x64). frame = laufende Nummer."""
    # Nachthimmel: Mond und funkelnde Sterne
    o.ellipse(112, 12, 6, 6, 1, True)
    o.ellipse(115, 10, 5, 5, 0, True)
    for x, y, p in STERNE:
        if (frame + p) % 14 < 10:
            o.pixel(x, y, 1)
        if (frame + p) % 14 < 3:
            o.pixel(x - 1, y, 1)
            o.pixel(x + 1, y, 1)
            o.pixel(x, y - 1, 1)
            o.pixel(x, y + 1, 1)
    o.text(name[:12] or "PicoBot", 0, 0)
    # Delfin schaukelt sanft; alle ~5 s oeffnet er kurz den Mund
    t = frame % 64
    mund = (1, 3, 5, 6, 6, 5, 3)[t - 40] if 40 <= t < 47 else 0
    bob = round(math.sin(frame / 7) * 2)
    schwanz = round(math.sin(frame / 3) * 3)
    ox, oy = 28, 14 + bob
    _delfin(o, ox, oy, mund, schwanz)
    if mund:                                      # Luftblaeschen aus dem Maul
        for k in range(3):
            o.ellipse(ox + 66 + k * 5, oy + 12 - k * 4 - (t - 40), 1 + k // 2, 1 + k // 2, 1)
    # aufsteigende Blasen
    for k in range(3):
        y = 46 - ((frame * 2 + k * 23) % 30)
        o.ellipse(8 + k * 6, y, 1, 1, 1)
    # Wellen
    for r in range(3):
        y0 = 44 + r * 4
        for x in range(0, 128, 2):
            y = y0 + round(math.sin((x + frame * (2 + r)) / (7 + r * 2)) * 1.6)
            o.pixel(x, y, 1)
            o.pixel(x + 1, y, 1)
    o.hline(0, 57, 128, 0)
    o.text("Klick = Menue", 12, 56)