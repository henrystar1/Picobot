# ziffern.py - grosse Sieben-Segment-Ziffern (Uhr, Timer, Stoppuhr)
SEG = {0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "acdefg", 7: "abc",
       8: "abcdefg", 9: "abcdfg"}


def ziffer(o, x, y, z, w=20, h=34, t=4):
    mh = (h - 3 * t) // 2
    r = {"a": (x + t, y, w - 2 * t, t), "d": (x + t, y + h - t, w - 2 * t, t),
         "g": (x + t, y + t + mh, w - 2 * t, t),
         "f": (x, y + t, t, mh), "b": (x + w - t, y + t, t, mh),
         "e": (x, y + 2 * t + mh, t, mh), "c": (x + w - t, y + 2 * t + mh, t, mh)}
    for s in SEG[z]:
        o.fill_rect(*r[s], 1)


def gross(o, text, y, w=14, h=26, t=3, punkt=True):
    """Zentrierter Text aus Ziffern und ':' ; punkt=False laesst den Doppelpunkt weg (Blinken)."""
    gap = 4
    breite = sum(4 if c == ":" else w for c in text) + gap * (len(text) - 1)
    x = (128 - breite) // 2
    for c in text:
        if c == ":":
            if punkt:
                o.fill_rect(x, y + h // 3 - 1, 3, 3, 1)
                o.fill_rect(x, y + 2 * h // 3 - 1, 3, 3, 1)
            x += 4 + gap
        else:
            ziffer(o, x, y, int(c), w, h, t)
            x += w + gap