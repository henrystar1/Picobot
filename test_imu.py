# Diagnose fuer den WCMCU-20948 (ICM-20948 + AK09916). Auf den Pico kopieren und in Thonny mit F5 starten.
# Vorher PicoBot beenden (Reset), damit der I2C-Bus frei ist. Verkabelung laut PicoBot: SDA = GP2, SCL = GP3.
from machine import Pin, I2C
import time

SDA, SCL = 2, 3


def pegel():
    """Ruhepegel der Leitungen: beide muessen 1 sein (Pull-ups auf dem Modul). 0 = Kurzschluss/lose/Masse."""
    s, c = Pin(SDA, Pin.IN), Pin(SCL, Pin.IN)
    time.sleep_ms(5)
    print("Ruhepegel  SDA(GP%d)=%d  SCL(GP%d)=%d" % (SDA, s.value(), SCL, c.value()))
    if s.value() == 0 or c.value() == 0:
        print("  -> Leitung hängt auf 0: Kabel lose/vertauscht, Lötstelle gerissen, Kurzschluss oder Modul ohne Strom (3V3/GND pruefen).")
    if s.value() == 1 and c.value() == 1:
        print("  -> Pegel ok (Pull-ups sind da, also hat das Modul wohl Strom).")


def scan(sda, scl, freq):
    try:
        bus = I2C(1, sda=Pin(sda), scl=Pin(scl), freq=freq)
        return bus, bus.scan()
    except Exception as e:
        print("  Fehler:", e)
        return None, []


def lesen(bus, adr, reg, n=1):
    try:
        return bus.readfrom_mem(adr, reg, n)
    except OSError:
        return None


print("=== WCMCU-20948 Test ===")
pegel()

gefunden = None
for (sda, scl, name) in ((SDA, SCL, "normal"), (SCL, SDA, "VERTAUSCHT (SDA<->SCL)")):
    for f in (100000, 400000):
        bus, l = scan(sda, scl, f)
        print("Scan %-24s %6d Hz: %s" % (name, f, [hex(a) for a in l] or "nichts"))
        if l and gefunden is None:
            gefunden = (bus, l, name)
    if gefunden:
        break

if not gefunden:
    print("\nNICHTS auf dem Bus. Wahrscheinliche Ursachen (nach Haeufigkeit):")
    print(" 1. Stromversorgung: VCC an 3V3 (Pin 36), GND an GND. Mit Multimeter 3,3 V am Modul messen.")
    print(" 2. SDA/SCL Kabel: nach dem Sturz Steckverbindung/Loetstelle pruefen (SDA = GP2 = Pin 4, SCL = GP3 = Pin 5).")
    print(" 3. Kalte Loetstelle an den Pins des Moduls (Stiftleiste nachloeten).")
    print(" 4. Modul defekt (Sturz): Chip getroffen oder Kondensator abgebrochen.")
else:
    bus, l, name = gefunden
    print("\nBus-Modus:", name)
    if name != "normal":
        print("!! SDA und SCL sind vertauscht angeschlossen. Kabel tauschen.")
    imu = [a for a in l if a in (0x68, 0x69)]
    if not imu:
        print("Es antwortet etwas, aber nicht der ICM-20948 (erwartet 0x68 oder 0x69). Gefunden:", [hex(a) for a in l])
    for a in imu:
        who = lesen(bus, a, 0x00)
        print("ICM-20948 bei %s: WHO_AM_I = %s (soll 0xEA)" % (hex(a), hex(who[0]) if who else "kein Lesen"))
        if who and who[0] == 0xEA:
            print("  -> Sensor OK.")
            try:                                   # Aufwecken + Bypass, damit der Kompass AK09916 (0x0C) sichtbar wird
                bus.writeto_mem(a, 0x7F, b"\x00")  # Bank 0
                bus.writeto_mem(a, 0x06, b"\x01")  # aus dem Schlaf, Takt automatisch
                time.sleep_ms(50)
                bus.writeto_mem(a, 0x0F, b"\x02")  # BYPASS_EN
                time.sleep_ms(20)
                l2 = bus.scan()
                print("  Nach Aufwecken + Bypass:", [hex(x) for x in l2])
                if 0x0C in l2:
                    w = lesen(bus, 0x0C, 0x01)
                    print("  AK09916 (Kompass) WIA2 = %s (soll 0x9)" % (hex(w[0]) if w else "kein Lesen"))
                else:
                    print("  Kompass-Chip 0x0C meldet sich nicht (Beschleunigung/Gyro gehen trotzdem).")
                d = lesen(bus, a, 0x2D, 6)         # ACCEL_XOUT_H..ZOUT_L
                if d:
                    def v(i):
                        x = (d[i] << 8) | d[i + 1]
                        return (x - 65536 if x > 32767 else x) / 16384
                    print("  Beschleunigung (g): x=%.2f y=%.2f z=%.2f  (flach liegend ca. z=+-1)" % (v(0), v(2), v(4)))
            except OSError as e:
                print("  Fehler beim Zugriff:", e)
print("=== Ende ===")