# ton.py - aktiver Buzzer an GP18 (gemeinsam fuer alle Apps)
from machine import Pin

_p = None


def pin():
    global _p
    if _p is None:
        _p = Pin(18, Pin.OUT)
    return _p


def an(ein=True):
    pin().value(1 if ein else 0)


def aus():
    pin().value(0)