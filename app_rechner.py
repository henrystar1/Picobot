# Taschenrechner: Drehen waehlt die Taste, Klick tippt sie. = rechnet, C loescht alles, < loescht ein Zeichen.
import ui
from app_basis import App

TASTEN = "1234567890+-*/.()=C<"
ERLAUBT = "0123456789+-*/.() "


def formatiere(x):
    if isinstance(x, float):
        if x != x or x in (float("inf"), float("-inf")):
            raise ValueError
        if x == int(x) and abs(x) < 1e12:
            return str(int(x))
        return "%.8g" % x
    return str(x)


def rechne(ausdruck):
    """Wertet einen Ausdruck mit + - * / ( ) aus. Wirft ValueError bei Fehlern."""
    s = ausdruck.replace(" ", "")
    if not s or any(c not in ERLAUBT for c in s) or "**" in s or "//" in s:
        raise ValueError
    try:
        return formatiere(eval(s))
    except (SyntaxError, ZeroDivisionError, NameError, TypeError, ArithmeticError):
        raise ValueError


class Rechner(App):
    name = "Rechner"
    icon = ui.IC_RECHNER
    takt = 150

    def __init__(self):
        self.ausdruck = ""
        self.ergebnis = ""
        self.z = 0
        self.fertig = False

    def start(self):
        self.__init__()

    def dreh(self, r):
        self.z = (self.z + r) % len(TASTEN)

    def klick(self):
        t = TASTEN[self.z]
        if t == "C":
            self.ausdruck, self.ergebnis, self.fertig = "", "", False
        elif t == "<":
            self.ausdruck = self.ausdruck[:-1]
            self.fertig = False
            self.ergebnis = ""
        elif t == "=":
            if self.ausdruck:
                try:
                    self.ergebnis = rechne(self.ausdruck)
                    self.fertig = True
                except ValueError:
                    self.ergebnis = "Fehler"
        else:
            if self.fertig:                      # nach "=": Zahl startet neu, Operator rechnet weiter
                self.ausdruck = self.ergebnis if t in "+-*/" and self.ergebnis != "Fehler" else ""
                self.fertig = False
                self.ergebnis = ""
            if len(self.ausdruck) < 40:
                self.ausdruck += t

    def bild(self, o, jetzt, frame):
        a = self.ausdruck[-16:]
        o.text(a, 128 - 8 * len(a), 0)
        e = self.ergebnis[:16]
        o.text("=" + e if e else "", 128 - 8 * (len(e) + 1) if e else 0, 11)
        for i, t in enumerate(TASTEN):
            x, y = (i % 10) * 12 + 4, 26 + (i // 10) * 15
            if i == self.z:
                o.fill_rect(x - 3, y - 2, 12, 12, 1)
            o.text(t, x - 2, y, 0 if i == self.z else 1)
        ui.zurueck(o, "Tippen")


APP = Rechner