# Bluetooth (BLE) - drei Dinge:
#   1. Geraete suchen (mit Hersteller-Hinweis), eines selbst waehlen, koppeln/verbinden
#   2. "Fernbedienung": PicoBot meldet sich als Bluetooth-Fernbedienung (HID) und
#      erscheint dadurch in den iPad-Einstellungen unter Bluetooth.
#      Drehen = Lautstaerke, Klick = Play/Pause. Gekoppelt wird nur, wenn DU am iPad
#      "Verbinden" waehlst.
#   3. Gespeicherte Kopplungen loeschen
import binascii
import math
import struct
import time
import ton
import ui
import speicher
from app_basis import App, Liste

try:
    import bluetooth
except ImportError:
    bluetooth = None

DATEI = "bt_bindungen.json"
NAME = b"PicoBot"
HERSTELLER = {0x004C: "Apple", 0x0006: "Microsoft", 0x0075: "Samsung", 0x00E0: "Google",
              0x0087: "Garmin", 0x02E5: "Espressif", 0x0059: "Nordic", 0x00D2: "Sony"}
MENUE = ("Geraete suchen", "Radar", "Fernbedienung", "Kopplung loeschen")
MAX_GERAETE = 60

# Fernbedienungs-Befehle (HID Consumer Control)
LAUTER, LEISER, PLAYPAUSE = 0xE9, 0xEA, 0xCD

# HID-Beschreibung: ein 16-Bit-Consumer-Control-Bericht (Report-ID 1)
REPORT_MAP = bytes((0x05, 0x0C, 0x09, 0x01, 0xA1, 0x01, 0x85, 0x01, 0x15, 0x00, 0x26, 0xFF, 0x03,
                    0x19, 0x00, 0x2A, 0xFF, 0x03, 0x75, 0x10, 0x95, 0x01, 0x81, 0x00, 0xC0))


def adv_info(daten):
    """Aus den Werbedaten: (Name, Hersteller-Text)."""
    name, herst = "", ""
    i = 0
    while i + 1 < len(daten):
        n = daten[i]
        if n == 0:
            break
        t = daten[i + 1]
        if t in (0x08, 0x09):
            try:
                name = bytes(daten[i + 2:i + 1 + n]).decode()
            except UnicodeError:
                pass
        elif t == 0xFF and n >= 3:
            herst = HERSTELLER.get(daten[i + 2] | (daten[i + 3] << 8), "")
        i += 1 + n
    return name, herst


def adr_text(a):
    return ":".join("%02X" % x for x in a)


def beschriftung(g):
    if g[2]:
        return g[2]
    if g[4]:
        return "%s ..%s" % (g[4], adr_text(g[1][-1:]))
    return "? ..%s" % adr_text(g[1][-2:]).replace(":", "")


def kurz(uuid):
    return str(uuid).replace("UUID(", "").replace(")", "").replace("'", "")


class Bluetooth(App):
    name = "Bluetooth"
    icon = ui.IC_BT

    def __init__(self):
        self.ble = None
        self.zustand = "menue"
        self.menue = Liste()
        self.liste = Liste()
        self.conn = None
        self.geraete = {}
        self.fest = []
        self.zeilen = []
        self.verschl = False
        self.reg = False
        self.sec = {}
        self.melde = ""
        self.loslassen = None
        self.merk = 0
        self.letzte = ""
        self.kopplung = False
        self.glatt = {}
        self.sel = 0
        self.ziel = None
        self.ton = False
        self.t_ton = 0
        self.verlauf = []
        self.t_verl = 0

    # ---------- Start / Stop ----------
    def start(self):
        self.__init__()
        if bluetooth is None:
            self.zustand = "fehlt"
            return
        try:
            self.ble = bluetooth.BLE()
            self.ble.active(True)
        except Exception:
            self.ble = None
            self.zustand = "fehlt"
            return
        self.ble.irq(self._irq)
        self._laden()
        try:
            self.ble.config(gap_name=NAME.decode())
        except Exception as e:
            print("BT-Name nicht moeglich:", e)
        fehlt = []
        for k, v in (("bond", True), ("le_secure", True), ("mitm", False), ("io", 3)):
            try:
                self.ble.config(**{k: v})
            except Exception:
                fehlt.append(k)
        if fehlt:
            print("BT-Firmware ohne:", fehlt)
        self.kopplung = "bond" not in fehlt

    def stop(self):
        ton.aus()
        if self.ble:
            self._ruhe()
            try:
                self.ble.irq(None)
                self.ble.active(False)
            except Exception:
                pass
            self.ble = None

    def _ruhe(self):
        """Alles anhalten: Suche, Werbung, Verbindung."""
        for f in (lambda: self.ble.gap_scan(None),
                  lambda: self.ble.gap_advertise(None),
                  lambda: self.ble.gap_connect(None),
                  lambda: self.conn is not None and self.ble.gap_disconnect(self.conn)):
            try:
                f()
            except Exception:
                pass
        self.conn = None
        self.verschl = False

    # ---------- Kopplungs-Speicher (damit das iPad sich spaeter wieder verbindet) ----------
    def _laden(self):
        try:
            d = speicher.lesen(DATEI) or []
            self.sec = {(t, binascii.unhexlify(k)): binascii.unhexlify(v) for t, k, v in d}
        except Exception:
            self.sec = {}

    def _sichern(self):
        speicher.schreiben(DATEI, [[t, binascii.hexlify(k).decode(), binascii.hexlify(v).decode()]
                                   for (t, k), v in self.sec.items()])

    def _hole(self, typ, index, key):
        if key is None:
            n = 0
            for (t, _), v in self.sec.items():
                if t == typ:
                    if n == index:
                        return v
                    n += 1
            return None
        return self.sec.get((typ, bytes(key)))

    def _setze(self, typ, key, value):
        k = (typ, bytes(key))
        if value is None:
            if k not in self.sec:
                return False
            del self.sec[k]
        else:
            self.sec[k] = bytes(value)
        self._sichern()
        return True

    # ---------- Suchen ----------
    def _suchen(self):
        self.geraete = {}
        self.liste.i = 0
        self.zustand = "suche"
        self.t_suche = time.ticks_ms()
        self.ble.gap_scan(8000, 30000, 30000, True)

    def _nah(self):
        """Radar: Dauer-Suche, gleitende Mittelwerte der Signalstaerke, Geraet auswaehlen und verfolgen."""
        self.geraete, self.glatt, self.sel, self.ziel = {}, {}, 0, None
        self.zustand = "nah"
        self.ble.gap_scan(0, 30000, 30000, True)

    def _radar_liste(self, jetzt):
        """Die staerksten Geraete der letzten 6 Sekunden (hoechstens 8), nach geglaettetem Signal."""
        l = [g for g in self.geraete.values() if time.ticks_diff(jetzt, g[5]) < 6000]
        l.sort(key=lambda g: -self.glatt.get(g[1], g[3]))
        return l[:8]

    def _sortiert(self):
        return sorted(self.geraete.values(), key=lambda g: (0 if g[2] else 1, -g[3]))

    # ---------- Fernbedienung ----------
    def _fern_start(self):
        ble = self.ble
        if not self.reg:
            U = bluetooth.UUID
            R, WNR, N, RE = 0x0002, 0x0004, 0x0010, 0x0200
            dis = (U(0x180A), ((U(0x2A29), R), (U(0x2A50), R)))
            bat = (U(0x180F), ((U(0x2A19), R | N),))
            hid = (U(0x1812), ((U(0x2A4A), R), (U(0x2A4B), R), (U(0x2A4C), WNR),
                               (U(0x2A4D), R | N | RE, ((U(0x2908), R),)),
                               (U(0x2A4E), R | WNR)))
            h = ble.gatts_register_services((dis, bat, hid))
            ble.gatts_write(h[0][0], b"PicoBot")
            ble.gatts_write(h[0][1], b"\x02\x8a\x2e\x01\x00\x00\x01")
            ble.gatts_write(h[1][0], b"\x64")
            hh = h[2]
            ble.gatts_write(hh[0], b"\x11\x01\x00\x02")
            ble.gatts_write(hh[1], REPORT_MAP)
            ble.gatts_write(hh[3], b"\x00\x00")
            ble.gatts_write(hh[4], b"\x01\x01")
            ble.gatts_write(hh[5], b"\x01")
            self.h_report = hh[3]
            self.reg = True
        self.zustand = "fern"
        self._werben()

    def _werben(self):
        adv = b"\x02\x01\x06" + b"\x03\x03\x12\x18" + b"\x03\x19\xc0\x03"
        resp = bytes((len(NAME) + 1, 0x09)) + NAME
        self.ble.gap_advertise(100000, adv_data=adv, resp_data=resp, connectable=True)

    def _taste(self, usage):
        if self.conn is None:
            self.melde = "nicht verbunden"
            return
        try:
            self.ble.gatts_notify(self.conn, self.h_report, struct.pack("<H", usage))
            self.loslassen = time.ticks_add(time.ticks_ms(), 60)
            self.melde = {LAUTER: "Lauter", LEISER: "Leiser", PLAYPAUSE: "Play/Pause"}[usage]
        except OSError:
            self.melde = "Senden ging nicht"

    # ---------- Ereignisse ----------
    def _irq(self, e, d):
        if e == 5:                                     # Scan-Ergebnis
            typ, adr, art, rssi, daten = d
            adr = bytes(adr)
            name, herst = adv_info(daten)
            alt = self.geraete.get(adr)
            self.glatt[adr] = rssi if adr not in self.glatt else self.glatt[adr] + 0.35 * (rssi - self.glatt[adr])
            if alt:
                name, herst = name or alt[2], herst or alt[4]
            elif len(self.geraete) >= MAX_GERAETE:
                schwach = min(self.geraete.values(), key=lambda g: g[3])
                if schwach[3] >= rssi:
                    return
                del self.geraete[schwach[1]]
                self.glatt.pop(schwach[1], None)
            self.geraete[adr] = (typ, adr, name, rssi, herst, time.ticks_ms())
        elif e == 6:
            if self.zustand == "suche":
                self.fest = self._sortiert()
                self.zustand = "liste"
        elif e == 7:                                   # wir haben uns verbunden
            self.conn = d[0]
            self.zeilen = []
            self.zustand = "lese"
            try:
                self.ble.gap_pair(self.conn)
            except Exception:
                pass
            self.ble.gattc_discover_services(self.conn)
        elif e == 8:
            self.conn = None
            if self.zustand in ("verbinde", "lese", "dienste"):
                self.zustand = "getrennt"
        elif e == 1:                                   # ein Geraet (iPad) verbindet sich mit uns
            self.conn = d[0]
            self.verschl = False
            self.zustand = "fern"
            self.melde = "iPad verbunden"
        elif e == 2:
            self.conn = None
            self.verschl = False
            self.melde = "getrennt"
            if self.zustand == "fern":
                self._werben()
        elif e == 28:                                  # Verschluesselung/Kopplung fertig
            self.verschl = bool(d[1])
            if self.zustand == "fern":
                self.melde = "gekoppelt" if d[1] else self.melde
        elif e == 29:
            return self._hole(*d)
        elif e == 30:
            return self._setze(*d)
        elif e == 9:
            self.zeilen.append("S " + kurz(d[3]))
        elif e == 10:
            self.ble.gattc_discover_characteristics(self.conn, 1, 0xffff)
        elif e == 11:
            eig = d[3]
            art = ("R" if eig & 2 else "") + ("W" if eig & 12 else "") + ("N" if eig & 16 else "")
            self.zeilen.append(" %s %s" % (art, kurz(d[4])))
        elif e == 12:
            self.zustand = "dienste"

    # ---------- Bedienung ----------
    def dreh(self, richtung):
        z = self.zustand
        if z == "menue":
            self.menue.dreh(richtung, len(MENUE))
        elif z == "liste":
            self.liste.dreh(richtung, len(self.fest))
        elif z == "nah":
            self.sel = max(0, self.sel + richtung)
        elif z == "dienste":
            self.liste.dreh(richtung, len(self.zeilen))
        elif z == "fern":
            self._taste(LAUTER if richtung > 0 else LEISER)

    def klick(self):
        z = self.zustand
        if z == "menue":
            if self.menue.i == 0:
                self._suchen()
            elif self.menue.i == 1:
                self._nah()
            elif self.menue.i == 2:
                self._fern_start()
            else:
                self.sec = {}
                self._sichern()
                self.letzte = "Kopplung weg"
        elif z == "liste" and self.fest:
            typ, adr = self.fest[self.liste.i][:2]
            self.merk = self.liste.i
            self.zustand = "verbinde"
            self.seit = time.ticks_ms()
            try:
                self.ble.gap_connect(typ, adr)
            except OSError:
                self.zustand = "getrennt"
        elif z == "nah":
            l = self._radar_liste(time.ticks_ms())
            if l:
                self.ziel, self.verlauf, self.ton = l[min(self.sel, len(l) - 1)][1], [], False
                self.zustand = "verfolg"
        elif z == "verfolg":
            self.ton = not self.ton
            if not self.ton:
                ton.aus()
        elif z in ("liste", "getrennt"):
            self._suchen()
        elif z == "fern":
            self._taste(PLAYPAUSE)

    def lang(self):
        z = self.zustand
        if z in ("menue", "fehlt"):
            return False
        if z == "verfolg":
            ton.aus()
            self.ton, self.zustand = False, "nah"
            return True
        verbindung = z in ("verbinde", "lese", "dienste", "getrennt")
        self._ruhe()
        if verbindung:
            self.zustand, self.liste.i = "liste", self.merk
        else:
            self.zustand = "menue"
        return True

    def tick(self, jetzt):
        if self.zustand == "verfolg":
            g = self.geraete.get(self.ziel)
            if g and time.ticks_diff(jetzt, g[5]) < 4000:
                if not self.verlauf or time.ticks_diff(jetzt, self.t_verl) > 500:
                    self.t_verl = jetzt
                    self.verlauf.append(self.glatt.get(self.ziel, g[3]))
                    self.verlauf = self.verlauf[-60:]
                # Geiger-Zaehler: je naeher, desto schneller piepst es
                if self.ton:
                    s = self.glatt.get(self.ziel, g[3])
                    pause = int(max(120, min(1500, (-40 - s) * 25)))
                    if time.ticks_diff(jetzt, self.t_ton) >= pause:
                        self.t_ton = jetzt
                        ton.an()
                    elif time.ticks_diff(jetzt, self.t_ton) > 30:
                        ton.aus()
            elif self.ton:
                ton.aus()
        if self.zustand == "verbinde" and time.ticks_diff(jetzt, self.seit) > 10000:
            self._ruhe()
            self.zustand = "getrennt"
        if self.loslassen is not None and time.ticks_diff(jetzt, self.loslassen) >= 0:
            self.loslassen = None
            try:
                self.ble.gatts_notify(self.conn, self.h_report, b"\x00\x00")
            except Exception:
                pass

    # ---------- Radar ----------
    def _radar_bild(self, oled, jetzt, frame):
        l = self._radar_liste(jetzt)
        self.sel = min(self.sel, max(0, len(l) - 1))
        cx, cy, r = 30, 33, 21
        oled.ellipse(cx, cy, r, r, 1)
        oled.ellipse(cx, cy, r * 2 // 3, r * 2 // 3, 1)
        oled.ellipse(cx, cy, r // 3, r // 3, 1)
        w = math.radians(frame * 15)
        oled.line(cx, cy, cx + int(math.sin(w) * r), cy - int(math.cos(w) * r), 1)       # Radarstrahl
        for i, g in enumerate(l):
            s = self.glatt.get(g[1], g[3])
            ent = 1 - max(0.0, min(1.0, (s + 95) / 55))                                  # -40 dBm = Mitte
            a = math.radians((g[1][-1] * 11 + g[1][-2] * 7) % 360)
            x, y = cx + int(math.sin(a) * ent * (r - 2)), cy - int(math.cos(a) * ent * (r - 2))
            if i == self.sel:
                oled.ellipse(x, y, 3, 3, 1, frame % 2 == 0)
            else:
                oled.fill_rect(x - 1, y - 1, 3, 3, 1)
        if not l:
            oled.text("suche", 56, 30)
            return
        for k in range(min(3, len(l))):
            i = max(0, min(self.sel - 1, len(l) - 3)) + k
            g = l[i]
            marke = ">" if i == self.sel else " "
            oled.text("%s%-7s%3d" % (marke, beschriftung(g)[:7], round(self.glatt.get(g[1], g[3]))), 54, 14 + k * 11)
        oled.text("%d Geraete" % len(l), 54, 46)

    def _verfolg_bild(self, oled, jetzt):
        g = self.geraete.get(self.ziel)
        if not g:
            ui.mitte(oled, "verloren", 28)
            return
        s = self.glatt.get(self.ziel, g[3])
        oled.text(beschriftung(g)[:16], 0, 12)
        text = "%d dBm" % round(s)
        oled.text(text, 0, 24)
        d = 10 ** ((-59 - s) / 22.0)
        oled.text("~%.1f m" % d if d < 10 else ">10 m", 72, 24)
        if time.ticks_diff(jetzt, g[5]) > 3000:
            oled.text("kein Signal", 0, 34)
        if time.ticks_diff(jetzt, g[5]) <= 3000:
            oled.rect(0, 34, 128, 6, 1)
            oled.fill_rect(1, 35, max(1, min(126, int((s + 100) * 126 / 60))), 4, 1)
        # Verlauf (Signal ueber die Zeit): hoeher = naeher
        v = self.verlauf
        for i in range(1, len(v)):
            y0 = 52 - int(max(0, min(1, (v[i - 1] + 100) / 60)) * 10)
            y1 = 52 - int(max(0, min(1, (v[i] + 100) / 60)) * 10)
            oled.line(i * 2 - 2, y0, i * 2, y1, 1)
        if len(v) > 4:
            t = v[-1] - v[-4]
            oled.text("naeher" if t > 2 else "weiter" if t < -2 else "", 80, 44)

    # ---------- Anzeige ----------
    def bild(self, oled, jetzt, frame):
        z = self.zustand
        aktion = ""
        ui.titel(oled, "Bluetooth", "*" if self.verschl else "")
        if z == "fehlt":
            ui.mitte(oled, "nicht", 18)
            ui.mitte(oled, "verfuegbar", 30)
        elif z == "menue":
            self.menue.zeichnen(oled, list(MENUE))
            oled.text(self.letzte, 0, 45)
            aktion = "OK"
        elif z == "suche":
            ui.mitte(oled, "Suche...", 18)
            ui.mitte(oled, "%d Geraete" % len(self.geraete), 32)
        elif z == "nah":
            self._radar_bild(oled, jetzt, frame)
            aktion = "Folgen"
        elif z == "verfolg":
            self._verfolg_bild(oled, jetzt)
            aktion = "Ton aus" if self.ton else "Ton an"
        elif z == "liste":
            g = self.fest
            if g:
                self.liste.zeichnen(oled, [beschriftung(x) for x in g])
                x = g[self.liste.i]
                oled.text("%ddBm %s" % (x[3], adr_text(x[1])[-8:]), 0, 45)
                aktion = "Verb."
            else:
                ui.mitte(oled, "Nichts gefunden", 28)
                aktion = "Neu"
        elif z in ("verbinde", "lese"):
            ui.mitte(oled, "Verbinde..." if z == "verbinde" else "Lese Dienste...", 28)
        elif z == "dienste":
            self.liste.zeichnen(oled, self.zeilen or ["(keine)"], zeilen=4)
        elif z == "fern":
            oled.text("Name: PicoBot", 0, 12)
            if not self.kopplung and self.conn is None:
                oled.text("Firmware kann", 0, 23)
                oled.text("nicht koppeln", 0, 33)
            elif self.conn is None:
                oled.text("iPad: Einstell.", 0, 23)
                oled.text("> Bluetooth", 0, 33)
            else:
                oled.text("Verbunden" + (" *" if self.verschl else ""), 0, 23)
                oled.text("Drehen: Lautst.", 0, 33)
            oled.text(self.melde[:16], 0, 44)
            aktion = "Play"
        else:
            ui.mitte(oled, "Nicht verbunden", 28)
            aktion = "Neu"
        ui.zurueck(oled, aktion)


APP = Bluetooth