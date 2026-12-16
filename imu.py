# imu.py - der Bewegungssensor (ICM-20948) als gemeinsames Objekt fuer Kompass, Wasserwaage, Schrittzaehler ...
from machine import Pin, I2C
from sensor import Sensoren
import einbau

_s = None


def holen(ersatz_bus=None):
    global _s
    if _s is None:
        einbau.laden()                      # eingelernte Einbaulage vor dem Start uebernehmen
        bus = I2C(1, scl=Pin(3), sda=Pin(2), freq=400000)
        try:
            da = bus.scan()
        except OSError:
            da = []
        _s = Sensoren(bus if 0x68 in da or 0x69 in da else ersatz_bus)
    return _s