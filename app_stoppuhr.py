# Stoppuhr mit Rundenzeiten. Klick = Start/Stopp, Drehen waehrend sie laeuft = Runde,
# im Stand: Drehen = Runden ansehen, lang druecken = zuruecksetzen. Sie laeuft weiter, wenn du die App verlaesst.
import time
import ui
import ziffern
from app_basis import App


def teile(ms):
    s = ms // 1000
    if s >= 3600:
        return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)
    return "%02d:%02d" % (s // 60, s % 60)


class Stoppuhr(App):
    name = "Stoppuhr"
    icon = ui.IC_STOP
    takt = 100

    def __init__(self):
        self.laeuft = False
        self.t0 = 0
        self.acc = 0
        self.runden = []        # [(Nummer, Rundenzeit ms, Gesamtzeit ms)]
        self.letzte = 0
        self.ansicht = 0

    def _zeit(self, jetzt=None):
        if not self.laeuft:
            return self.acc
        return self.acc + time.ticks_diff(time.ticks_ms() if jetzt is None else jetzt, self.t0)

    def klick(self):
        if self.laeuft:
            self.acc = self._zeit()
            self.laeuft = False
        else:
            self.t0, self.laeuft = time.ticks_ms(), True

    def dreh(self, r):
        if self.laeuft:
            t = self._zeit()
            self.runden.append((len(self.runden) + 1, t - self.letzte, t))
            self.letzte = t
            self.ansicht = 0
            if len(self.runden) > 30:
                self.runden.pop(0)
        elif self.runden:
            self.ansicht = max(0, min(len(self.runden) - 1, self.ansicht + r))

    def lang(self):
        if not self.laeuft and self.acc:
            self.__init__()
            return True
        return False

    def bild(self, o, jetzt, frame):
        t = self._zeit(jetzt)
        ui.titel(o, "Stoppuhr", "" if self.laeuft else ("Stopp" if t else ""))
        text = teile(t)
        ziffern.gross(o, text, 12, w=12, h=22, t=3)
        o.text(".%02d" % (t % 1000 // 10), 100 if len(text) <= 5 else 104, 34)
        if self.runden:
            n = len(self.runden) - 1 - (0 if self.laeuft else self.ansicht)
            for k in range(2):
                i = n - k
                if i >= 0:
                    nr, rz, gz = self.runden[i]
                    o.text("%2d %s %s" % (nr, teile(rz), teile(gz)), 0, 38 + k * 8)
        ui.zurueck(o, "Stopp" if self.laeuft else ("Weiter" if t else "Start"))


APP = Stoppuhr