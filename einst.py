# einst.py - gemeinsame Einstellungen (Display, Encoder, Pico-Name). Wird von main.py und den Apps genutzt.
import speicher

DATEI = "einst.json"
PICO = "pico.json"
HELL = (5, 40, 120, 255)          # Kontrast-Stufen
SCHLAF = (0, 30, 60, 300)         # Display-Aus nach x Sekunden (0 = nie)
STANDARD = {"h": 2, "d": 0, "u": 0, "s": 0, "n": 1, "p": 1}   # Helligkeit, Drehung, Encoder umkehren, Schlaf, Auto-WLAN, Portal-Auto
MAX_WLAN = 6


def laden():
    d = dict(STANDARD)
    gespeichert = speicher.lesen(DATEI)
    if isinstance(gespeichert, dict):
        d.update(gespeichert)
    return d


def sichern(d):
    speicher.schreiben(DATEI, d)


def anwenden(oled, d):
    """Display (Helligkeit, Drehung) und Encoder-Richtung setzen."""
    try:
        oled.contrast(HELL[d["h"] % len(HELL)])
        r = 1 if d["d"] else 0
        oled.write_cmd(0xA0 | r)            # Spalten spiegeln
        oled.write_cmd(0xC0 | (r << 3))     # Zeilen spiegeln
    except (OSError, AttributeError):
        pass
    try:
        import encoder
        encoder.UMKEHREN = bool(d["u"])
    except ImportError:
        pass


def host(name):
    """Netzwerkname (Hostname): nur Buchstaben, Ziffern und Bindestrich."""
    h = "".join([c if (c.isalpha() and ord(c) < 128) or c.isdigit() else "-" if c in " _.-" else ""
                 for c in str(name)])
    return h.strip("-")[:24] or "picobot"


def pico_laden():
    d = {"name": "PicoBot", "wlan": []}
    g = speicher.lesen(PICO)
    if isinstance(g, dict):
        d.update(g)
    return d


def pico_sichern(d):
    speicher.schreiben(PICO, d)


def hostname_setzen():
    try:
        import network
        network.hostname(host(pico_laden()["name"]))
    except (ImportError, AttributeError, ValueError, OSError):
        pass


def bekannte():
    """Gespeicherte WLANs [(ssid, passwort)], zuletzt benutztes zuerst."""
    return [(e["s"], e["p"]) for e in pico_laden()["wlan"]]


def netz_merken(ssid, pw):
    d = pico_laden()
    d["wlan"] = ([{"s": ssid, "p": pw}] + [e for e in d["wlan"] if e["s"] != ssid])[:MAX_WLAN]
    pico_sichern(d)


def auto_setzen(an):
    d = laden()
    d["n"] = 1 if an else 0
    sichern(d)