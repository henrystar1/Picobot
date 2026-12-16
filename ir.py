# =====================================================
#  PicoBot – Infrarot (Empfänger + Sendediode)
#  Empfangen, speichern und wieder senden von Fernbedienungs-Signalen
#
#  Anschluss (Pins unten anpassen):
#     IR-Empfänger (z. B. VS1838B / HX1838):  OUT/S -> IR_RX_PIN,  VCC -> 3V3,  GND -> GND
#     IR-Sendediode:  IR_TX_PIN -> Widerstand -> Diode (lange Beinchen = Plus) -> GND
#                     (stärker mit Transistor, siehe Anleitung)
# =====================================================

import time
import array
import micropython
from machine import Pin, PWM, disable_irq, enable_irq
import speicher

VERSION = "V5.6"

IR_RX_PIN = 4          # GP4 = Pin 6   (Empfänger)
IR_TX_PIN = 5          # GP5 = Pin 7   (Sendediode)

TRAEGER = 38000        # fast alle Fernbedienungen senden mit 38 kHz
DUTY = 21845           # 1/3 an, 2/3 aus (Standard für IR)
MAX_KANTEN = 800       # so viele Flanken passen in einen Empfang
LUECKE_US = 30000      # 30 ms Ruhe = Signal zu Ende
MAX_CODES = 20         # so viele Signale kann PicoBot speichern
MAX_ROH = 600          # längere Signale werden abgeschnitten
KORREKTUR_US = 40      # Empfänger macht Pausen kürzer / Pulse länger -> beim Senden ausgleichen
DATEI = "ir_codes.json"
SAMMEL_US = 350000     # so lange hört PicoBot nach dem ersten Rahmen noch auf Wiederholungen
MAX_WDH = 9            # so viele Wiederholungen werden höchstens gesendet (= 10× senden)
LERN_WDH = 3           # so viele Wiederholungen merkt sich PicoBot beim Lernen höchstens
WDH_STUFEN = (0, 1, 2, 3, 5, 9)   # Reihenfolge beim Antippen von 🔁 (1×, 2×, 3×, 4×, 6×, 10×)
NEC_REP = [9000, 2250, 560]   # NEC-Wiederholungscode (Taste gehalten)
DEBUG = True           # schreibt jedes empfangene Signal (Zeiten) in die Konsole

micropython.alloc_emergency_exception_buf(100)


def _nahe(x, soll, tol):
    return abs(x - soll) <= soll * tol


def _bereinigen(t):
    """Störspitzen entfernen: ein winziger Abstand (< 120 µs) wird mit seinen Nachbarn verschmolzen."""
    out = []
    i = 0
    n = len(t)
    while i < n:
        x = t[i]
        if x < 120 and out and i + 1 < n:
            out[-1] += x + t[i + 1]
            i += 2
        else:
            out.append(x)
            i += 1
    return out


def _passt(a, b):
    """Sind zwei Signale (Listen von Abständen in µs) praktisch gleich?"""
    if len(a) != len(b):
        return False
    for i in range(len(a)):
        if abs(a[i] - b[i]) > 150 + a[i] // 5:
            return False
    return True


def nec_dekodieren(t):
    """t = Abstände zwischen den Flanken (µs), beginnend mit einem Puls. Gibt 32-Bit-Wert oder None."""
    if len(t) < 66:
        return None
    if not (_nahe(t[0], 9000, 0.25) and _nahe(t[1], 4500, 0.25)):
        return None
    v = 0
    for i in range(32):
        m = t[2 + 2 * i]
        s = t[3 + 2 * i]
        if not _nahe(m, 560, 0.5):
            return None
        if _nahe(s, 1690, 0.3):
            v |= 1 << i
        elif not _nahe(s, 560, 0.5):
            return None
    return v


def nec_zeiten(v):
    t = [9000, 4500]
    for i in range(32):
        t.append(560)
        t.append(1690 if (v >> i) & 1 else 560)
    t.append(560)
    return t


def nec_text(v):
    a = v & 0xFF
    c = (v >> 16) & 0xFF
    if ((v >> 8) & 0xFF) == (~a & 0xFF) and ((v >> 24) & 0xFF) == (~c & 0xFF):
        return "NEC A%02X C%02X" % (a, c)
    return "NEC %08X" % v


class Infrarot:
    def __init__(self, rx=IR_RX_PIN, tx=IR_TX_PIN):
        self.tx_nr = tx
        self.ok = False
        self.an = False
        self.n = 0
        self.zuletzt = 0
        self.letztes = None          # zuletzt empfangenes Signal
        self.zaehler = 0             # zählt empfangene Signale (die Website merkt so, dass etwas Neues da ist)
        self.codes = []
        self.sammel = None           # läuft gerade ein Empfang mit Wiederholungs-Erkennung?
        self.pool = []               # zuletzt empfangene Rohsignale (gleiche Taste wird gemittelt)
        self.kz = 0
        try:
            self.pin = Pin(rx, Pin.IN, Pin.PULL_UP)
            self.zeit = array.array("I", [0] * MAX_KANTEN)
            self.pegel = bytearray(MAX_KANTEN)
            self._cb = self._irq
            Pin(tx, Pin.OUT, value=0)
            self.ok = True
        except Exception as e:
            print("Infrarot nicht verfügbar:", e)
        self.laden()

    # ---------- Interrupt: nur Zeit und Pegel merken ----------
    def _irq(self, pin):
        i = self.n
        t = time.ticks_us()
        if i < MAX_KANTEN:
            self.zeit[i] = t
            self.pegel[i] = pin.value()
            self.n = i + 1
        self.zuletzt = t

    def _irq_an(self):
        # hard=True: der Interrupt wird sofort ausgeführt -> genaue Zeiten (sonst schwankt jedes Signal)
        try:
            self.pin.irq(trigger=Pin.IRQ_FALLING | Pin.IRQ_RISING, handler=self._cb, hard=True)
        except TypeError:
            self.pin.irq(trigger=Pin.IRQ_FALLING | Pin.IRQ_RISING, handler=self._cb)

    def start(self):
        if not self.ok:
            return False
        self.n = 0
        self.sammel = None
        self._irq_an()
        self.an = True
        return True

    def stop(self):
        if self.ok:
            self.pin.irq(handler=None)
        self.an = False
        self.n = 0
        self.sammel = None

    # ---------- Empfangen ----------
    def _rahmen(self):
        """Holt den nächsten fertigen Rahmen aus dem Puffer: (Abstände in µs, Startzeit) oder None."""
        if self.n == 0:
            return None
        if time.ticks_diff(time.ticks_us(), self.zuletzt) < LUECKE_US:
            return None
        st = disable_irq()
        n = self.n
        self.n = 0
        zeiten = [self.zeit[i] for i in range(n)]
        pegel = bytes(self.pegel[:n])
        enable_irq(st)
        k = 0
        while k < n and pegel[k] != 0:       # ein Signal beginnt mit fallender Flanke (Puls)
            k += 1
        zeiten = zeiten[k:]
        if len(zeiten) < 4:
            return None
        start = zeiten[0]
        t = [time.ticks_diff(zeiten[i + 1], zeiten[i]) for i in range(len(zeiten) - 1)]
        t = _bereinigen(t)
        while t and (t[-1] > 20000 or t[-1] < 120):   # Rauschen am Ende abschneiden
            t.pop()
        return t, start

    def _auswerten(self, t):
        """Aus den Abständen ein Signal machen: NEC erkennen, sonst Rohsignal (gleiche Taste wird gemittelt)."""
        v = nec_dekodieren(t)
        if v is not None:
            sig = {"p": "nec", "c": "%08X" % v, "r": None, "info": nec_text(v), "treffer": None}
            for c in self.codes:
                if c["p"] == "nec" and c["c"] == sig["c"]:
                    sig["treffer"] = c["n"]
                    break
            return sig
        t = t[:MAX_ROH]
        anz = 1
        kennung = None
        for p in self.pool:
            if _passt(p["t"], t):
                m = p["n"]
                p["t"] = [(p["t"][i] * m + t[i]) // (m + 1) for i in range(len(t))]
                p["n"] = m + 1
                anz = m + 1
                kennung = p["k"]
                t = p["t"]
                break
        if kennung is None:
            kennung = chr(65 + self.kz % 26)
            self.kz += 1
            self.pool.append({"t": t, "n": 1, "k": kennung})
            if len(self.pool) > 8:
                self.pool.pop(0)
        info = "RAW %d #%s" % (len(t) // 2 + 1, kennung)
        if anz > 1:
            info += " x%d" % anz
        sig = {"p": "raw", "c": None, "r": [x // 10 for x in t], "info": info, "treffer": None}
        for c in self.codes:
            if c["p"] == "raw" and _passt([x * 10 for x in c["r"]], t):
                sig["treffer"] = c["n"]
                break
        return sig

    def _fertig(self, sig):
        self.zaehler += 1
        sig["id"] = self.zaehler
        self.letztes = sig
        return sig

    def poll(self, sammeln=True):
        """Gibt ein neues Signal zurück (und merkt es sich in self.letztes) oder None.
        Nach dem ersten Rahmen hört PicoBot noch 0,35 s zu: Sendet die Fernbedienung den Rahmen
        mehrmals (oder NEC-Wiederholungen), merkt er sich das und sendet später genauso."""
        if not self.an:
            return None
        r = self._rahmen()
        s = self.sammel
        if r is not None:
            t, start = r
            if DEBUG:
                print("IR", len(t), "Abstände:", t[:30])
            if s is None:
                if len(t) < 7:               # zu kurz: Störung
                    return None
                sig = self._auswerten(t)
                if not sammeln:
                    return self._fertig(sig)
                self.sammel = {"sig": sig, "t": t, "start": start, "ende": time.ticks_us(), "extra": []}
                return None
            if len(t) == 3 and _nahe(t[0], 9000, 0.25) and _nahe(t[1], 2250, 0.3):
                s["extra"].append(("rep", start))                      # NEC-Wiederholungscode
            elif len(t) >= 7 and _passt(s["t"], t):
                s["extra"].append(("voll", start))                     # derselbe Rahmen noch einmal
        s = self.sammel
        if s is not None and time.ticks_diff(time.ticks_us(), s["ende"]) >= SAMMEL_US:
            self.sammel = None
            sig = s["sig"]
            ex = s["extra"][:LERN_WDH]
            if ex:
                sig["w"] = len(ex)
                sig["wt"] = ex[0][0]
                sig["wg"] = max(40, time.ticks_diff(ex[0][1], s["start"]) // 1000)
                sig["info"] += " +%dW" % len(ex)
            return self._fertig(sig)
        return None

    # ---------- Senden ----------
    def _frame(self, pwm, t, korrektur):
        """Einen Rahmen ausgeben. Die Zeiten laufen auf absolute Zeitpunkte, Verzögerungen summieren sich nicht."""
        nxt = time.ticks_us()
        for i in range(len(t)):
            d = t[i]
            mark = (i % 2 == 0)
            if korrektur:
                d = max(20, d - KORREKTUR_US) if mark else d + KORREKTUR_US
            pwm.duty_u16(DUTY if mark else 0)
            nxt = time.ticks_add(nxt, d)
            while time.ticks_diff(nxt, time.ticks_us()) > 0:
                pass
        pwm.duty_u16(0)

    def _senden(self, frames, gap_us, empfang_lassen=False):
        """frames: Liste von (Abstände, Korrektur). Die Rahmen beginnen im Abstand gap_us."""
        if not self.ok:
            return False
        war_an = self.an and not empfang_lassen
        if war_an:
            self.pin.irq(handler=None)
        pwm = PWM(Pin(self.tx_nr))
        pwm.freq(TRAEGER)
        pwm.duty_u16(0)
        try:
            t0 = time.ticks_us()
            for k in range(len(frames)):
                t, korr = frames[k]
                if k:
                    ziel = time.ticks_add(t0, gap_us * k)
                    while time.ticks_diff(ziel, time.ticks_us()) > 2000:
                        time.sleep_ms(1)
                    while time.ticks_diff(ziel, time.ticks_us()) > 0:
                        pass
                if (not empfang_lassen) and sum(t) < 150000:
                    st = disable_irq()       # kurz alles andere anhalten -> saubere Zeiten
                    try:
                        self._frame(pwm, t, korr)
                    finally:
                        enable_irq(st)
                else:
                    self._frame(pwm, t, korr)
        finally:
            pwm.duty_u16(0)
            pwm.deinit()
            Pin(self.tx_nr, Pin.OUT, value=0)
            if war_an:
                time.sleep_ms(30)
                self.n = 0
                self._irq_an()
        return True

    def _zeiten(self, code):
        if code["p"] == "nec":
            return nec_zeiten(int(code["c"], 16)), False
        return [x * 10 for x in code["r"]], True

    def senden(self, code):
        t, korr = self._zeiten(code)
        frames = [(t, korr)]
        w = min(code.get("w", 0), MAX_WDH)
        typ = code.get("wt") or ("rep" if code["p"] == "nec" else "voll")
        for _ in range(w):
            frames.append((NEC_REP, False) if typ == "rep" else (t, korr))
        return self._senden(frames, (code.get("wg") or 108) * 1000)

    def selbsttest(self, code):
        """Sendet das Signal und hört mit dem eigenen Empfänger mit.
        Rückgabe: 'ok' (kam richtig an), 'anders' (kam an, aber anders) oder 'nichts'."""
        if not self.ok:
            return "nichts"
        war_an = self.an
        alt, alt_zaehler, alt_sammel = self.letztes, self.zaehler, self.sammel
        self.sammel = None
        if war_an:
            self.n = 0
        else:
            self.start()
        t, korr = self._zeiten(code)
        self._senden([(t, korr)], 0, True)
        sig = None
        t0 = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t0) < 250 and sig is None:
            sig = self.poll(False)
            time.sleep_ms(5)
        if not war_an:
            self.stop()
        self.n = 0
        self.sammel = alt_sammel
        self.letztes, self.zaehler = alt, alt_zaehler     # der Test soll das zuletzt empfangene Signal nicht überschreiben
        if sig is None:
            return "nichts"
        if code["p"] == "nec":
            return "ok" if sig["p"] == "nec" and sig["c"] == code["c"] else "anders"
        if sig["p"] == "raw" and _passt([x * 10 for x in code["r"]], [x * 10 for x in sig["r"]]):
            return "ok"
        return "anders"

    # ---------- Speichern ----------
    def laden(self):
        d = speicher.lesen(DATEI)
        self.codes = d.get("codes", []) if d else []

    def sichern(self):
        speicher.schreiben(DATEI, {"codes": self.codes})

    def speichern(self, name):
        """Das zuletzt empfangene Signal unter einem Namen merken. Gibt 'ok', 'kein' oder 'voll' zurück."""
        s = self.letztes
        if not s:
            return "kein"
        if len(self.codes) >= MAX_CODES:
            return "voll"
        self.codes.append({"n": name, "p": s["p"], "c": s["c"], "r": s["r"], "info": s["info"],
                           "w": s.get("w", 0), "wt": s.get("wt"), "wg": s.get("wg")})
        self.sichern()
        return "ok"

    def wdh_wechseln(self, i):
        """Anzahl der Wiederholungen eines gespeicherten Signals reihum ändern (0 -> 1 -> 2 -> 3 -> 0)."""
        if not (0 <= i < len(self.codes)):
            return None
        c = self.codes[i]
        alt = c.get("w", 0)
        c["w"] = WDH_STUFEN[(WDH_STUFEN.index(alt) + 1) % len(WDH_STUFEN)] if alt in WDH_STUFEN else 0
        if not c.get("wt"):
            c["wt"] = "rep" if c["p"] == "nec" else "voll"
        if not c.get("wg"):
            c["wg"] = 108
        self.sichern()
        return c["w"]

    def loeschen(self, i):
        if 0 <= i < len(self.codes):
            del self.codes[i]
            self.sichern()
            return True
        return False