# =====================================================
#  PicoBot – Sensoren
#  WCMCU-20948 (ICM-20948 + Magnetometer AK09916) am I2C-Bus
#  Kompass, Schütteln, Fallen, Kopfüber, Drehen
#
#  Anschluss (gleicher Bus wie das OLED):
#     VCC -> 3V3(OUT)   GND -> GND   SDA -> GP2   SCL -> GP3   (eigener Bus I2C1)
#     AD0 -> GND  (Adresse 0x68)   oder 3V3 (Adresse 0x69)   NCS -> 3V3
# =====================================================

import time
import math
import struct
import speicher

VERSION = "V5.6"

IMU_ADRESSE = 0x68
MAG_ADRESSE = 0x0C

# --- Einbau-Einstellungen: nur ändern, wenn etwas falsch herum reagiert ---
# Sensor-Achse, die zum Himmel zeigt, wenn PicoBot richtig herum steht
# (liegt die Platine flach, Bauteile nach oben: Z).
OBEN = (0.0, 0.0, -1.0)
# Sensor-Achse, die zur Oberkante des Displays zeigt (dorthin zeigt der Kompass).
# Stimmt Norden um 90° / 180° nicht: (1,0,0), (-1,0,0) oder (0,-1,0) probieren.
VORNE = (0.0, -1.0, 0.0)      # WCMCU 180° gedreht eingebaut (Pfostenleiste unten, Display oben)
# Magnetometer-Achsen passend zum Beschleunigungssensor: (Achse, Vorzeichen) für X, Y, Z.
# Zeigt die Gradzahl beim Drehen im Uhrzeigersinn nach unten, hier ein Vorzeichen ändern.
MAG_ACHSEN = ((0, 1), (1, 1), (2, 1))

# --- Bewegungs-Erkennung ---
SCHUETTEL_SCHWELLE = 0.9     # so weit weicht die Beschleunigung von 1 g ab (ein Stoß)
SCHUETTEL_STOESSE = 4        # so viele Stöße ...
SCHUETTEL_FENSTER = 900      # ... in so vielen ms sind "Schütteln"
FALL_SCHWELLE = 0.35         # unter 0,35 g ...
FALL_DAUER = 150             # ... länger als 150 ms = freier Fall
DREH_SCHWELLE = 250          # Grad pro Sekunde
DREH_DAUER = 800             # so lange gedreht = schwindelig
KOPF_SCHWELLE = -0.7         # unterhalb = auf dem Kopf
KOPF_DAUER = 500

KALIB_DATEI = "kompass.json"


def _kreuz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _skal(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    n = math.sqrt(_skal(a, a))
    if n < 1e-6:
        return None
    return (a[0] / n, a[1] / n, a[2] / n)


def berechne_grad(acc, mag):
    """Neigungs-ausgeglichener Kompasswinkel in Grad (0 = Norden, 90 = Osten).
    acc zeigt (im Stillstand) nach oben, mag ist das Magnetfeld im selben Achsensystem."""
    hoch = _norm(acc)
    if hoch is None:
        return None
    ost = _norm(_kreuz(mag, hoch))
    if ost is None:
        return None
    nord = _kreuz(hoch, ost)
    return math.degrees(math.atan2(_skal(VORNE, ost), _skal(VORNE, nord))) % 360


class ICM20948:
    def __init__(self, i2c, addr=IMU_ADRESSE):
        self.i2c = i2c
        self.addr = addr
        self._bank = -1
        self.ax = self.ay = self.az = 0.0      # in g
        self.gx = self.gy = self.gz = 0.0      # in Grad/s
        self.mx = self.my = self.mz = 0.0      # in µT
        self.mag_ok = False
        if self._r(0, 0x00)[0] != 0xEA:
            raise OSError("kein ICM-20948 (WHO_AM_I stimmt nicht)")
        self._start()

    def _bank_waehlen(self, b):
        if b != self._bank:
            self.i2c.writeto_mem(self.addr, 0x7F, bytes([b << 4]))
            self._bank = b

    def _w(self, bank, reg, wert):
        self._bank_waehlen(bank)
        self.i2c.writeto_mem(self.addr, reg, bytes([wert]))

    def _r(self, bank, reg, n=1):
        self._bank_waehlen(bank)
        return self.i2c.readfrom_mem(self.addr, reg, n)

    def _start(self):
        self._w(0, 0x06, 0x80)            # Reset
        time.sleep_ms(100)
        self._bank = 0                    # nach dem Reset ist Bank 0 aktiv
        self._w(0, 0x06, 0x01)            # aufwachen, Takt automatisch
        time.sleep_ms(30)
        self._w(0, 0x07, 0x00)            # alle Achsen an
        self._w(2, 0x00, 0x00)            # Gyro-Abtastrate
        self._w(2, 0x01, 0x03)            # Gyro ±500 °/s, Filter an
        self._w(2, 0x10, 0x00)            # Beschleunigung Abtastrate
        self._w(2, 0x11, 0x00)
        self._w(2, 0x14, 0x03)            # Beschleunigung ±4 g, Filter an
        self._w(0, 0x0F, 0x02)            # Bypass: Magnetometer direkt am I2C-Bus
        time.sleep_ms(20)
        self._mag_start()

    def _mag_start(self):
        try:
            self.i2c.writeto_mem(MAG_ADRESSE, 0x32, b"\x01")      # Soft-Reset
            time.sleep_ms(100)
            if self.i2c.readfrom_mem(MAG_ADRESSE, 0x01, 1)[0] != 0x09:
                raise OSError("AK09916 meldet sich nicht")
            self.i2c.writeto_mem(MAG_ADRESSE, 0x31, b"\x08")      # 100 Hz Dauermessung
            self.mag_ok = True
        except OSError as e:
            print("Magnetometer nicht erreichbar:", e)
            self.mag_ok = False

    def lesen(self):
        self._bank_waehlen(0)
        d = self.i2c.readfrom_mem(self.addr, 0x2D, 12)
        ax, ay, az, gx, gy, gz = struct.unpack(">hhhhhh", d)
        self.ax, self.ay, self.az = ax / 8192, ay / 8192, az / 8192
        self.gx, self.gy, self.gz = gx / 65.5, gy / 65.5, gz / 65.5

    def mag_lesen(self):
        """True, wenn ein neuer Messwert da war."""
        if not self.mag_ok:
            return False
        d = self.i2c.readfrom_mem(MAG_ADRESSE, 0x10, 9)      # ST1 .. ST2
        if not (d[0] & 0x01):
            return False
        if d[8] & 0x08:                                      # Überlauf
            return False
        x, y, z = struct.unpack("<hhh", d[1:7])
        self.mx, self.my, self.mz = x * 0.15, y * 0.15, z * 0.15
        return True


class Sensoren:
    def __init__(self, i2c):
        self.imu = None
        self.ok = False
        self.mag_ok = False
        self.grad = None
        self.fehler = 0
        # Kompass
        self.off = [0.0, 0.0, 0.0]
        self.sk = [1.0, 1.0, 1.0]
        self.kalib = False
        self.kmin = [1e9] * 3
        self.kmax = [-1e9] * 3
        self._fa = None
        self._fm = None
        self._sx = 1.0
        self._sy = 0.0
        # Bewegung
        self.stoesse = []
        self.stoss_t = 0
        self.sperre = 0
        self.fall_start = None
        self.fall_gemeldet = False
        self.kopf_stand = False
        self.kopf_seit = None
        self.dreh_start = None
        self.dreh_sperre = 0
        self.n_start = None
        self.n_sperre = 0
        self.i2c = i2c
        self.naechster_versuch = 0
        self._verbinden(True)
        self._kalib_laden()

    def _verbinden(self, erstes_mal=False):
        """Sensor (neu) starten. Klappt auch nach einem Wackelkontakt."""
        try:
            self.imu = ICM20948(self.i2c)
            self.ok = True
            self.fehler = 0
            self.mag_ok = self.imu.mag_ok
            self._fa = None
            self._fm = None
            print("Bewegungssensor ICM-20948 ok –" if erstes_mal else "Bewegungssensor wieder verbunden –",
                  "Kompass ok" if self.mag_ok else "Kompass fehlt!")
            return True
        except Exception as e:
            self.ok = False
            if erstes_mal:
                print("Kein ICM-20948 gefunden:", e)
            return False

    # ---------- Kalibrierung ----------
    def _kalib_laden(self):
        d = speicher.lesen(KALIB_DATEI)
        if d and len(d.get("off", [])) == 3 and len(d.get("sk", [])) == 3:
            self.off = [float(x) for x in d["off"]]
            self.sk = [float(x) for x in d["sk"]]
            print("Kompass-Kalibrierung geladen.")

    def kalib_start(self):
        self.kalib = True
        self.kmin = [1e9] * 3
        self.kmax = [-1e9] * 3

    def kalib_ende(self):
        self.kalib = False
        spanne = [self.kmax[i] - self.kmin[i] for i in range(3)]
        if spanne[0] < 20 or spanne[1] < 20:
            return False
        gut = [i for i in range(3) if spanne[i] >= 20]
        radius = [s / 2 for s in spanne]
        mittel = sum([radius[i] for i in gut]) / len(gut)
        off = [(self.kmax[i] + self.kmin[i]) / 2 if i in gut else 0.0 for i in range(3)]
        sk = [mittel / radius[i] if i in gut else 1.0 for i in range(3)]
        self.off, self.sk = off, sk
        speicher.schreiben(KALIB_DATEI, {"off": off, "sk": sk})
        return True

    # ---------- Kompass ----------
    def _kompass(self, neu_mag):
        imu = self.imu
        a = (imu.ax, imu.ay, imu.az)
        roh = (imu.mx, imu.my, imu.mz)
        m = [roh[ach] * vz for ach, vz in MAG_ACHSEN]
        if self.kalib and neu_mag:
            for i in range(3):
                if m[i] < self.kmin[i]:
                    self.kmin[i] = m[i]
                if m[i] > self.kmax[i]:
                    self.kmax[i] = m[i]
        m = [(m[i] - self.off[i]) * self.sk[i] for i in range(3)]
        if self._fa is None:
            self._fa = list(a)
            self._fm = list(m)
        else:
            for i in range(3):
                self._fa[i] += (a[i] - self._fa[i]) * 0.3
                if neu_mag:
                    self._fm[i] += (m[i] - self._fm[i]) * 0.3
        if not neu_mag:
            return
        h = berechne_grad(self._fa, self._fm)
        if h is None:
            return
        r = math.radians(h)
        self._sx += (math.cos(r) - self._sx) * 0.35
        self._sy += (math.sin(r) - self._sy) * 0.35
        self.grad = int(math.degrees(math.atan2(self._sy, self._sx)) % 360 + 0.5) % 360

    # ---------- wird alle ~25 ms aufgerufen ----------
    def update(self, jetzt, kompass_aktiv=False):
        """Gibt eine Liste von Ereignissen zurück:
        schuetteln, fall, kopfueber, aufrecht, drehen, norden"""
        if not self.ok:
            # Sensor weg (Wackelkontakt?): alle 2 Sekunden neu verbinden
            if time.ticks_diff(jetzt, self.naechster_versuch) >= 0:
                self.naechster_versuch = time.ticks_add(jetzt, 2000)
                self._verbinden()
            return ()
        imu = self.imu
        try:
            imu.lesen()
            neu = imu.mag_lesen()
        except OSError:
            self.fehler += 1
            imu._bank = -1                 # Bank-Merker ungültig machen
            if self.fehler > 8:
                print("Sensor antwortet nicht mehr – versuche neu zu verbinden …")
                self.ok = False
                self.grad = None
                self.naechster_versuch = time.ticks_add(jetzt, 1000)
            return ()
        self.fehler = 0
        if self.mag_ok:
            self._kompass(neu)
        if self.kalib:
            return ()                      # beim Kalibrieren wird wild gedreht

        ev = []
        ax, ay, az = imu.ax, imu.ay, imu.az
        g = math.sqrt(ax * ax + ay * ay + az * az)

        # Schütteln: mehrere kräftige Stöße kurz hintereinander
        if abs(g - 1.0) > SCHUETTEL_SCHWELLE and time.ticks_diff(jetzt, self.stoss_t) > 70:
            self.stoss_t = jetzt
            self.stoesse.append(jetzt)
        while self.stoesse and time.ticks_diff(jetzt, self.stoesse[0]) > SCHUETTEL_FENSTER:
            self.stoesse.pop(0)
        schuettel_pause = time.ticks_diff(jetzt, self.sperre) < 0
        if len(self.stoesse) >= SCHUETTEL_STOESSE and not schuettel_pause:
            ev.append("schuetteln")
            self.stoesse = []
            self.sperre = time.ticks_add(jetzt, 2500)
            self.fall_start = None

        # Freier Fall: fast schwerelos, eine Weile am Stück
        if g < FALL_SCHWELLE and not schuettel_pause:
            if self.fall_start is None:
                self.fall_start = jetzt
            elif time.ticks_diff(jetzt, self.fall_start) > FALL_DAUER and not self.fall_gemeldet:
                self.fall_gemeldet = True
                ev.append("fall")
        else:
            self.fall_start = None
            if g > 0.6:
                self.fall_gemeldet = False

        # Auf dem Kopf
        oben = OBEN[0] * ax + OBEN[1] * ay + OBEN[2] * az
        kopf = oben < KOPF_SCHWELLE
        if kopf != self.kopf_stand:
            if self.kopf_seit is None:
                self.kopf_seit = jetzt
            elif time.ticks_diff(jetzt, self.kopf_seit) > KOPF_DAUER:
                self.kopf_stand = kopf
                self.kopf_seit = None
                ev.append("kopfueber" if kopf else "aufrecht")
        else:
            self.kopf_seit = None

        # Schnell im Kreis gedreht
        dreh = math.sqrt(imu.gx * imu.gx + imu.gy * imu.gy + imu.gz * imu.gz)
        if dreh > DREH_SCHWELLE and not kompass_aktiv:
            if self.dreh_start is None:
                self.dreh_start = jetzt
            elif time.ticks_diff(jetzt, self.dreh_start) > DREH_DAUER and time.ticks_diff(jetzt, self.dreh_sperre) >= 0:
                self.dreh_sperre = time.ticks_add(jetzt, 6000)
                self.dreh_start = None
                ev.append("drehen")
        else:
            self.dreh_start = None

        # Kompass zeigt längere Zeit genau nach Norden
        if kompass_aktiv and self.grad is not None and (self.grad < 8 or self.grad > 352):
            if self.n_start is None:
                self.n_start = jetzt
            elif time.ticks_diff(jetzt, self.n_start) > 2000 and time.ticks_diff(jetzt, self.n_sperre) >= 0:
                self.n_sperre = time.ticks_add(jetzt, 60000)
                self.n_start = None
                ev.append("norden")
        else:
            self.n_start = None
        return ev