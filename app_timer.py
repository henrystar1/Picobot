# Timer: Zeit waehlen, laeuft auch weiter, wenn du die App verlaesst. Am Ende klingelt der Buzzer,
# egal in welcher App du bist (Klick = Stopp). Pause: Klick. Abbrechen: pausieren, dann lang druecken.
import time
import ton
import ui
import ziffern
from app_basis import App, Liste

VORGABEN = (60, 180, 300, 600, 900, 1800)
MENUE = ["1 min", "3 min", "5 min", "10 min", "15 min", "30 min", "Eigene Zeit"]


class Timer(App):
    name = "Timer"
    icon = ui.IC_TIMER
    takt = 200
    alarm_text = "Timer fertig!"

    def __init__(self):
        self.zustand = "menue"          # menue | eingabe | lauf
        self.liste = Liste()
        self.laeuft = False
        self.pause_rest = 0             # ms, wenn pausiert
        self.ende = 0
        self.gesamt = 1000
        self.klingelt = False
        self.k_start = 0
        self.min, self.sek, self.feld = 5, 0, 0

    # ---------- Hintergrund ----------
    def hintergrund(self, jetzt):
        if self.laeuft and time.ticks_diff(jetzt, self.ende) >= 0:
            self.laeuft, self.klingelt, self.k_start = False, True, jetzt
        if self.klingelt:
            d = time.ticks_diff(jetzt, self.k_start)
            if d > 60000:
                self.quittieren()
                return False
            ton.an((d // 150) % 8 in (0, 2))        # piep piep ... Pause
            return True
        return False

    def quittieren(self):
        self.klingelt = False
        ton.aus()
        self.zustand = "menue"

    # ---------- Bedienung ----------
    def start(self):
        if self.laeuft or self.pause_rest:
            self.zustand = "lauf"
        else:
            self.zustand = "menue"

    def _los(self, sek):
        self.gesamt = max(1000, sek * 1000)
        self.ende = time.ticks_add(time.ticks_ms(), self.gesamt)
        self.laeuft, self.pause_rest, self.zustand = True, 0, "lauf"

    def dreh(self, r):
        if self.zustand == "menue":
            self.liste.dreh(r, len(MENUE))
        elif self.zustand == "eingabe":
            if self.feld == 0:
                self.min = (self.min + r) % 100
            else:
                self.sek = (self.sek + 5 * r) % 60

    def klick(self):
        z = self.zustand
        if z == "menue":
            if self.liste.i < len(VORGABEN):
                self._los(VORGABEN[self.liste.i])
            else:
                self.zustand, self.feld = "eingabe", 0
        elif z == "eingabe":
            if self.feld == 0:
                self.feld = 1
            elif self.min or self.sek:
                self._los(self.min * 60 + self.sek)
        elif z == "lauf":
            if self.laeuft:
                self.pause_rest = max(1, time.ticks_diff(self.ende, time.ticks_ms()))
                self.laeuft = False
            elif self.pause_rest:
                self.ende = time.ticks_add(time.ticks_ms(), self.pause_rest)
                self.laeuft, self.pause_rest = True, 0

    def lang(self):
        z = self.zustand
        if z == "eingabe":
            self.zustand = "menue"
            return True
        if z == "lauf" and self.pause_rest and not self.laeuft:      # pausiert: abbrechen
            self.pause_rest, self.zustand = 0, "menue"
            return True
        return False

    def _rest_ms(self, jetzt):
        return max(0, time.ticks_diff(self.ende, jetzt)) if self.laeuft else self.pause_rest

    # ---------- Anzeige ----------
    def bild(self, o, jetzt, frame):
        z = self.zustand
        a = "OK"
        if z == "menue":
            ui.titel(o, "Timer")
            self.liste.zeichnen(o, MENUE, zeilen=4)
            a = "Start"
        elif z == "eingabe":
            ui.titel(o, "Zeit einstellen")
            blink = (frame // 3) % 2 == 0
            ziffern.gross(o, "%02d:%02d" % (self.min, self.sek), 16)
            # Unterstreichung zeigt das aktive Feld
            x0 = 20 if self.feld == 0 else 70
            if blink:
                o.hline(x0, 44, 36, 1)
            a = "Weiter" if self.feld == 0 else "Start"
        else:
            rest = self._rest_ms(jetzt)
            s = (rest + 999) // 1000
            ui.titel(o, "Timer", "" if self.laeuft else "Pause")
            ziffern.gross(o, "%02d:%02d" % (s // 60, s % 60), 15)
            o.rect(2, 46, 124, 6, 1)
            o.fill_rect(3, 47, int(122 * rest / self.gesamt), 4, 1)
            a = "Pause" if self.laeuft else "Weiter"
        ui.zurueck(o, a)


APP = Timer