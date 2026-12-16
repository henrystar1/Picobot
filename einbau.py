# einbau.py - Einbaulage des Sensors selbst einlernen (statt sensor.py von Hand zu aendern)
# Ablauf: 1. flach hinlegen  2. Vorderkante nach unten kippen  3. rechte Seite nach unten kippen
#         4. 15 s drehen und in alle Richtungen kippen (Kompass-Achsen + Magnet-Kalibrierung)
# Ergebnis steht in einbau.json und ueberschreibt beim Start sensor.OBEN / sensor.VORNE / sensor.MAG_ACHSEN.
import math
import time
import sensor
import speicher

DATEI = "einbau.json"
STANDARD = (sensor.OBEN, sensor.VORNE, sensor.MAG_ACHSEN)
FENSTER = 40          # so viele Messwerte (ca. 1 s) muessen ruhig sein
RUHE = 0.05           # so viel darf die Beschleunigung (g) dabei schwanken
MAG_MS = 15000
PROBEN_MAX = 150
SCHRITTE = 4
PERMS = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))


def skal(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def kreuz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def laenge(a):
    return math.sqrt(skal(a, a))


def einheit(a):
    n = laenge(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-9 else (0.0, 0.0, 0.0)


def einrasten(v, tol=0.94):
    """Liegt der Vektor fast auf einer Sensorachse (bis ca. 20 Grad), exakt auf diese Achse legen."""
    for i in range(3):
        if abs(v[i]) >= tol:
            r = [0.0, 0.0, 0.0]
            r[i] = 1.0 if v[i] > 0 else -1.0
            return tuple(r)
    return v


def anwenden(d):
    sensor.OBEN = tuple(d["o"])
    sensor.VORNE = tuple(d["v"])
    sensor.MAG_ACHSEN = tuple((int(a), int(v)) for a, v in d["m"])


def laden():
    d = speicher.lesen(DATEI)
    try:
        if d and len(d["o"]) == 3 and len(d["v"]) == 3 and len(d["m"]) == 3:
            anwenden(d)
            return True
    except (KeyError, TypeError, ValueError):
        pass
    return False


def zuruecksetzen():
    sensor.OBEN, sensor.VORNE, sensor.MAG_ACHSEN = STANDARD
    speicher.schreiben(DATEI, {})
    speicher.schreiben(sensor.KALIB_DATEI, {"off": [0.0, 0.0, 0.0], "sk": [1.0, 1.0, 1.0]})


def _loesen(A, b):
    """Kleines lineares Gleichungssystem (Gauss). None, wenn nicht loesbar."""
    n = len(b)
    M = [A[i][:] + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-9:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                for k in range(c, n + 1):
                    M[r][k] -= f * M[c][k]
    return [M[i][n] / M[i][i] for i in range(n)]


def kugel_mitte(punkte):
    """Mittelpunkt der Kugel, auf der die Magnetwerte liegen (= Eigenmagnetismus des Aufbaus).
    Gleichung 2 r.o + k = |r|^2, Methode der kleinsten Quadrate. Gibt (mitte, radius, abweichung) oder None."""
    A = [[0.0] * 4 for _ in range(4)]
    b = [0.0] * 4
    for r in punkte:
        z = (2 * r[0], 2 * r[1], 2 * r[2], 1.0)
        y = skal(r, r)
        for i in range(4):
            b[i] += z[i] * y
            for k in range(4):
                A[i][k] += z[i] * z[k]
    x = _loesen(A, b)
    if x is None:
        return None
    o = (x[0], x[1], x[2])
    r2 = x[3] + skal(o, o)
    if r2 <= 0:
        return None
    rad = math.sqrt(r2)
    ab = [abs(laenge((r[0] - o[0], r[1] - o[1], r[2] - o[2])) - rad) for r in punkte]
    return o, rad, sum(ab) / len(ab)


def _gerade(perm, vz):
    inv = sum(1 for i in range(3) for j in range(i + 1, 3) if perm[i] > perm[j]) % 2
    return (-1 if inv else 1) * vz[0] * vz[1] * vz[2] == 1


def mag_achsen_suchen(proben):
    """proben: Liste von (acc, mag_roh). Sucht, welche Magnet-Achsen (Reihenfolge + Vorzeichen) zum
    Beschleunigungssensor passen: das Erdfeld zeigt immer im gleichen Winkel nach unten, egal wie man
    den Sensor dreht. Es kommen nur Drehungen in Frage (beide Sensoren sind rechtshaendig).
    Gibt (achsen, mittel, streuung, abstand_zum_zweiten, mitte_roh, radius) oder None zurueck."""
    k = kugel_mitte([m for acc, m in proben]) if len(proben) >= 20 else None
    if k is None:
        return None
    mitte, rad, ab = k
    if not 15 < rad < 90 or ab > 0.12 * rad:            # Feldstaerke unplausibel oder Werte nicht kugelfoermig
        return None
    ups = [einheit(acc) for acc, m in proben]
    ms = [(m[0] - mitte[0], m[1] - mitte[1], m[2] - mitte[2]) for acc, m in proben]
    n = len(proben)
    ergebnisse = []
    for perm in PERMS:
        for sv in range(8):
            vz = (1 if sv & 1 else -1, 1 if sv & 2 else -1, 1 if sv & 4 else -1)
            if not _gerade(perm, vz):
                continue
            s1 = s2 = 0.0
            for j in range(n):
                m, u = ms[j], ups[j]
                d = (vz[0] * m[perm[0]] * u[0] + vz[1] * m[perm[1]] * u[1] + vz[2] * m[perm[2]] * u[2]) / rad
                s1 += d
                s2 += d * d
            mit = s1 / n
            var = s2 / n - mit * mit
            ergebnisse.append((math.sqrt(var) if var > 0 else 0.0, mit, perm, vz))
    ergebnisse.sort(key=lambda e: e[0])
    b, z = ergebnisse[0], ergebnisse[1]
    achsen = tuple((b[2][i], b[3][i]) for i in range(3))
    return achsen, b[1], b[0], (b[0] / z[0] if z[0] > 1e-9 else 1.0), mitte, rad


def kipp_streuung(proben):
    """Wie stark wurde gekippt? Zweitgroesster Ausschlag der Hochrichtung (0 .. 2)."""
    kmin = [9.0] * 3
    kmax = [-9.0] * 3
    for acc, m in proben:
        up = einheit(acc)
        for i in range(3):
            kmin[i] = min(kmin[i], up[i])
            kmax[i] = max(kmax[i], up[i])
    r = sorted([kmax[i] - kmin[i] for i in range(3)])
    return r[1]


class Einlernen:
    def __init__(self):
        self.schritt = 0
        self.oben = None
        self.vorne = None
        self.mapping = None
        self.fest = False                 # OBEN rastete auf einer Achse ein
        self.ref = None
        self.ruhe = 0
        self.summe = [0.0, 0.0, 0.0]
        self.bereit = True
        self.winkel = 0
        self.meldung = ""
        self.meld_bis = 0
        self.proben = []
        self.t0 = 0
        self.t_probe = 0
        self.fertig = False
        self.gut = False
        self.ergebnis = ""

    def _neu_messen(self, pause_ms, text, jetzt):
        self.ruhe = 0
        self.ref = None
        self.summe = [0.0, 0.0, 0.0]
        self.meldung = text
        self.meld_bis = time.ticks_add(jetzt, pause_ms)

    def _weiter(self, jetzt):
        self.schritt += 1
        self.bereit = self.schritt == 1                 # nach dem Flachlegen sofort Kippen erlaubt
        self._neu_messen(900, "OK!", jetzt)
        self.t0 = time.ticks_add(jetzt, 900)
        self.t_probe = self.t0

    def fortschritt(self, jetzt):
        """0..100 fuer den Balken."""
        if self.schritt == 3:
            return max(0, min(100, 100 * time.ticks_diff(jetzt, self.t0) // MAG_MS))
        return min(100, 100 * self.ruhe // FENSTER)

    def update(self, jetzt, acc, mag):
        if self.fertig:
            return
        if self.meldung:
            if time.ticks_diff(self.meld_bis, jetzt) > 0:
                return
            self.meldung = ""
        if self.schritt == 3:
            self._mag(jetzt, acc, mag)
            return
        g = laenge(acc)
        if g < 0.6:
            return
        if self.ref is not None and max(abs(acc[i] - self.ref[i]) for i in range(3)) < RUHE:
            self.ruhe += 1
            for i in range(3):
                self.summe[i] += acc[i]
        else:
            self.ref = acc
            self.ruhe = 1
            self.summe = [acc[0], acc[1], acc[2]]
        if self.oben is not None:
            self.winkel = int(math.degrees(math.acos(max(-1.0, min(1.0, skal(einheit(acc), self.oben))))))
            if self.winkel < 12:
                self.bereit = True
        if self.ruhe < FENSTER:
            return
        mittel = einheit(self.summe)
        gm = laenge(self.summe) / self.ruhe
        if self.schritt == 0:
            if not 0.85 < gm < 1.15:
                self._neu_messen(1500, "Nicht schuetteln", jetzt)
                return
            o = einrasten(mittel)
            self.fest = o != mittel
            self.oben = o
            self._weiter(jetzt)
            return
        # Schritt 1/2: gekippt und ruhig?
        ang = math.degrees(math.acos(max(-1.0, min(1.0, skal(mittel, self.oben)))))
        if not self.bereit:
            self._neu_messen(0, "", jetzt)
            return
        if ang < 25 or ang > 110:
            self._neu_messen(0, "", jetzt)
            self.ruhe = 0
            return
        p = tuple(mittel[i] - skal(mittel, self.oben) * self.oben[i] for i in range(3))
        p = einheit(p)
        if self.schritt == 1:
            v = (-p[0], -p[1], -p[2])
            self.vorne = einrasten(v) if self.fest else v
            self._weiter(jetzt)
        else:
            rechts = kreuz(self.vorne, self.oben)
            d = skal(p, rechts)
            if d < -0.7:
                self._weiter(jetzt)
            else:
                self.bereit = False
                self._neu_messen(2000, "Das war links!" if d > 0.7 else "Nur nach rechts", jetzt)

    def _mag(self, jetzt, acc, mag):
        if time.ticks_diff(jetzt, self.t_probe) >= 100 and len(self.proben) < PROBEN_MAX:
            self.t_probe = jetzt
            self.proben.append((tuple(acc), tuple(mag)))
        if time.ticks_diff(jetzt, self.t0) < MAG_MS:
            return
        self.fertig = True
        s = kipp_streuung(self.proben)
        if s < 0.5:
            self.ergebnis = "Zu wenig gekippt"
            return
        r = mag_achsen_suchen(self.proben)
        if r is None:
            self.ergebnis = "Zu wenig gedreht"
            return
        self.mapping, mit, streu, abstand, self.mitte, rad = r
        if streu < 0.10 and abstand < 0.75:
            self.ergebnis, self.gut = "Sehr gut", True
        elif streu < 0.18 and abstand < 0.85:
            self.ergebnis, self.gut = "Gut", True
        else:
            self.ergebnis = "Unsicher"
            self.mapping = None

    def speichern(self, sens):
        """Ergebnis dauerhaft sichern und sofort verwenden. Gibt True zurueck, wenn der Kompass kalibriert wurde."""
        d = {"o": list(self.oben), "v": list(self.vorne), "m": [list(x) for x in self.mapping]}
        speicher.schreiben(DATEI, d)
        anwenden(d)
        off = [self.mitte[a] * v for a, v in self.mapping]       # Eigenmagnetismus in den Kompass-Achsen
        sens.off = off
        sens.sk = [1.0, 1.0, 1.0]
        speicher.schreiben(sensor.KALIB_DATEI, {"off": off, "sk": [1.0, 1.0, 1.0]})
        sens.kalib = False
        sens._fa = None
        sens._fm = None
        return True