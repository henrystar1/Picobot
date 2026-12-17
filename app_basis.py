# app_basis.py - gemeinsame Basis aller PicoBot-Apps.
# Jede Methode ist leer vorbelegt: eine App ueberschreibt nur, was sie braucht.
import network
import speicher
import ui


BEHALTE_AP = False          # True im Betrieb ohne Display: der Hotspot "PicoBot" bleibt immer an


def funk_aus():
    """WLAN (Station und Hotspot) sicher abschalten."""
    for art in ((network.STA_IF,) if BEHALTE_AP else (network.STA_IF, network.AP_IF)):
        w = network.WLAN(art)
        try:
            w.active(False)
            w.deinit()
        except (OSError, AttributeError):
            pass


def hotspot_an(name, passwort, kanal=None):
    ap = network.WLAN(network.AP_IF)
    ap.config(ssid=name, key=passwort)
    if kanal:
        try:
            ap.config(channel=kanal)
        except (OSError, ValueError):
            pass
    ap.active(True)
    return ap


class App:
    name = "Ohne Name"                          # max. 13 Zeichen
    icon = b"\xff\x81\x81\x81\x81\x81\x81\xff"  # 8x8 Pixel, 1 Byte je Zeile
    takt = 100          # so oft (ms) wird neu gezeichnet
    im_web = False      # True = erscheint in der App "Web-Steuerung"
    gross = False       # True: App bekommt auf dem Farb-Display die volle 128x128-Leinwand (sonst 128x64)
    kern = None         # setzt main.py
    oled_bus = None     # setzt main.py

    def start(self):
        """App wird geoeffnet."""

    def stop(self):
        """App wird verlassen: Timer, IRQs, WLAN/BT abschalten."""

    def dreh(self, richtung):
        """Encoder gedreht: +1 oder -1."""

    def klick(self):
        """Encoder kurz gedrueckt."""

    def lang(self):
        """Lang gedrueckt. True = selbst verarbeitet (z. B. Untermenue zu),
        False = zurueck ins Hauptmenue."""
        return False

    def tick(self, jetzt):
        """Laeuft in jedem Schleifendurchlauf. Nicht blockieren."""

    def bild(self, oled, jetzt, frame):
        """Zeichnet in den Bereich y = 0..53, darunter ui.zurueck(oled)."""

    def web_status(self):
        """dict mit "info" (Text), "knoepfe" [(Text, c, a)], "felder" [(Text, c)]"""
        return {}

    def web_befehl(self, c, a):
        pass

    # --- Speichern: eine eigene Datei je App-Klasse ---
    def _datei(self):
        return "app_" + type(self).__name__.lower() + ".json"

    def laden(self, standard):
        daten = speicher.lesen(self._datei())
        return standard if daten is None else daten

    def speichern(self, daten):
        speicher.schreiben(self._datei(), daten)


class Liste:
    """Scrollbare Auswahlliste, drei Zeilen zwischen Titel und Fusszeile."""

    def __init__(self):
        self.i = 0

    def dreh(self, richtung, n):
        if n:
            self.i = (self.i + richtung) % n

    def zeichnen(self, oled, texte, y=11, zeilen=3, info=None):
        self.i = min(self.i, max(0, len(texte) - 1))
        if getattr(oled, "tft", None):             # Farb-Display zeichnet die Liste selbst (tft.liste)
            oled.liste = (texte, self.i, info or "")
        if info:
            oled.text(info[:16], 0, 45)
        oben = min(max(0, self.i - 1), max(0, len(texte) - zeilen))
        for z, t in enumerate(texte[oben:oben + zeilen]):
            aktiv = oben + z == self.i
            if aktiv:
                oled.fill_rect(0, y + z * 11, 128, 10, 1)
            oled.text(t[:16], 0, y + z * 11 + 1, 0 if aktiv else 1)


GRUPPEN = ("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "0123456789", "-_.!?+*#/()& ")
SONDER = "@$%^=:;,~<>[]{}'\"\\|`"      # nur fuer Passwoerter
UMLAUTE = (("\u00e4", "ae"), ("\u00f6", "oe"), ("\u00fc", "ue"), ("\u00c4", "Ae"), ("\u00d6", "Oe"),
           ("\u00dc", "Ue"), ("\u00df", "ss"))


def sauber(n, maxlen=14):
    """Namen fuers Display: nur einfache Zeichen, keine | (Trenner), Umlaute ersetzt."""
    n = str(n)
    for a, b in UMLAUTE:
        n = n.replace(a, b)
    return "".join([c for c in n if 32 <= ord(c) < 127 and c != "|"]).strip()[:maxlen]


class Texteingabe:
    """Text mit dem Encoder eingeben: drehen = Zeichen waehlen, Klick = anhaengen.
    "<-" loescht, "abc>" wechselt zwischen klein/GROSS/Ziffern/Zeichen, "OK" fertig."""

    def __init__(self, titel, text="", maxlen=14, passwort=False):
        self.titel = titel
        self.max = maxlen
        self.gruppen = GRUPPEN + (SONDER,) if passwort else GRUPPEN
        self.text = sauber(text, maxlen)
        self.gruppe = 0
        self.z = 0 if self.text else 3          # mit Vorgabe steht der Cursor auf OK

    def _rad(self):
        return ["OK", "<-", "abc>"] + list(self.gruppen[self.gruppe])

    def dreh(self, richtung):
        self.z = (self.z + richtung) % len(self._rad())

    def klick(self):
        """True, wenn der Nutzer auf OK gedrueckt hat und ein Name da ist."""
        w = self._rad()[self.z]
        if w == "OK":
            return bool(self.text.strip())
        if w == "<-":
            self.text = self.text[:-1]
        elif w == "abc>":
            self.gruppe = (self.gruppe + 1) % len(self.gruppen)
            self.z = 3
        elif len(self.text) < self.max:
            self.text += w
        return False

    def bild(self, oled):
        ui.titel(oled, self.titel[:16])
        oled.text((self.text + "_")[-16:], 0, 15)
        w = self._rad()[self.z]
        ui.mitte(oled, "< %s >" % ("Leer" if w == " " else w), 34)
        oled.text("%d/%d" % (len(self.text), self.max), 96, 45)