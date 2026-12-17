# PicoBot V6.0 - Kern: Display, Encoder, Menue, App-Wechsel.
# Neue Apps brauchen hier KEINE Aenderung: jede Datei app_*.py wird beim Start
# automatisch gefunden (siehe app_vorlage.py und ANLEITUNG.md).
import asyncio
import os
import sys
import time
from machine import Pin, I2C

import ssd1306
import einst
import netz
import speicher
import sperre
import ui
import kopflos
from encoder import Encoder

VERSION = "V7.7"
TFT_AN = True                  # Farb-Display ST7789 (tft.py) zeigt das Bild, wenn angeschlossen
TFT_FARBE = "gruen"            # gruen, bernstein, weiss, blau, cyan
TFT_DREHUNG = 0                # 0..3, falls das Bild gedreht ist
KOPFLOS = True                 # True: kein OLED noetig, Bedienung nur ueber die Website (Hotspot "PicoBot")
REIHENFOLGE = ("app_home", "app_wlan", "app_netinfo", "app_hotspot", "app_qr", "app_router", "app_bluetooth",
               "app_web", "app_ir", "app_kompass", "app_wasserwaage", "app_schritte", "app_wetter", "app_timer",
               "app_stoppuhr", "app_rechner", "app_ping", "app_knx", "app_geraete", "app_spiele", "app_pico", "app_portal", "app_drucker",
               "app_uhr", "app_einst")
KEINE_APPS = ("app_basis", "app_vorlage")
NOTAUSSTIEG_MS = 2500          # so lange druecken fuehrt IMMER ins Menue


def virtuell():
    """Virtuelles Display, optional mit Farb-Display (TFT) als Anzeige."""
    v = kopflos.VirtOled()
    if TFT_AN:
        try:
            import tft
            v.tft = tft.TFT(TFT_FARBE, TFT_DREHUNG)
        except Exception as e:
            print("TFT:", e)
    return v


def oled_starten():
    bus = I2C(0, scl=Pin(1), sda=Pin(0), freq=400000)
    if KOPFLOS:
        return bus, virtuell()
    adressen = bus.scan()
    if not adressen:                                   # kein Display gefunden: virtuell weitermachen
        return bus, virtuell()
    adr = 0x3D if 0x3D in adressen else 0x3C
    return bus, ssd1306.SSD1306_I2C(128, 64, bus, adr)


def apps_laden():
    namen = [d[:-3] for d in os.listdir() if d.startswith("app_") and d.endswith(".py")]
    namen = [n for n in REIHENFOLGE if n in namen] + sorted(
        n for n in namen if n not in REIHENFOLGE and n not in KEINE_APPS)
    apps, fehler = [], []
    for n in namen:
        try:                       # eine kaputte App bremst die anderen nicht
            apps.append(__import__(n).APP())
        except Exception as e:
            sys.print_exception(e)
            fehler.append((n, str(e)))
    return apps, fehler


class Kern:
    def __init__(self, oled, enc, apps):
        self.oled = oled
        self.enc = enc
        self.apps = apps
        self.auswahl = 0
        self.app = None
        self.meldung = None
        self.t_bild = 0
        self.frame = 0
        self.unten_seit = None
        self.einst = einst.laden()
        netz.N.auto = bool(self.einst["n"])
        self.gesperrt = False
        self.schlaf = False
        self.t_aktiv = time.ticks_ms()
        self.name = einst.pico_laden()["name"]
        self.alarm = None             # App, die gerade klingelt (Timer ...)
        self.portal = None            # gefundene Anmelde-App, wird im Hauptmenue geoeffnet
        self.virt = kopflos.Eingabe() # Tasten von der Website
        self.kopflos = isinstance(oled, kopflos.VirtOled)
        self.dauer = None             # Web-App, die ohne Display dauerhaft laeuft
        self.gross = None             # 128x128-Leinwand fuers Farb-Display (Apps mit gross = True)

    def sperren(self):
        """Sperrbildschirm mit Delfin: Klick geht zurueck ins Menue."""
        self.schliessen()
        self.name = einst.pico_laden()["name"]
        self.gesperrt = True

    async def portal_waechter(self):
        """Nach jeder neuen WLAN-Verbindung einmal pruefen, ob eine Anmeldeseite (Captive Portal) davor ist."""
        gesehen, fehl = None, 0
        while True:
            await asyncio.sleep_ms(2000)
            try:
                if not netz.N.verbunden():
                    gesehen, fehl = None, 0
                    continue
                if gesehen is not None or not self.einst.get("p", 1):
                    continue
                app = [a for a in self.apps if a.name == "Portal-Login"]
                if not app:
                    gesehen = True
                    continue
                online = await asyncio.wait_for(app[0]._online(), 8)
                gesehen = True
                if not online:
                    self.portal = app[0]
            except Exception:
                fehl += 1
                if fehl >= 3:
                    gesehen = True

    def hintergrund(self, jetzt):
        """Apps mit hintergrund(jetzt) laufen auch, wenn sie nicht offen sind (Timer, Schrittzaehler).
        Gibt die App True zurueck, klingelt sie: Hinweis ueber dem Bild, Klick = quittieren."""
        self.alarm = None
        for a in self.apps:
            h = getattr(a, "hintergrund", None)
            if h:
                try:
                    if h(jetzt):
                        self.alarm = a
                except Exception as e:
                    sys.print_exception(e)
                    a.hintergrund = None

    def portal_oeffnen(self):
        app, self.portal = self.portal, None
        if app and netz.N.verbunden():
            self.auswahl = self.apps.index(app)
            self.oeffnen()
            if self.app is app:
                app._los(app._suchen())

    def fehler(self, e):
        sys.print_exception(e)
        self.meldung = (type(e).__name__, str(e))
        self.schliessen()

    def oeffnen(self):
        self.app = self.apps[self.auswahl]
        try:
            self.app.start()
        except Exception as e:
            self.fehler(e)

    def wechsle(self, name):
        """Zu einer anderen App springen (z. B. vom Home-Screen zum Drucker)."""
        for i, a in enumerate(self.apps):
            if a.name == name:
                self.schliessen()
                self.auswahl = i
                self.oeffnen()
                return

    def schliessen(self):
        app, self.app = self.app, None
        if app:
            try:
                app.stop()
            except Exception as e:
                sys.print_exception(e)

    def eingabe(self, dreh, klick, lang):
        if self.meldung:
            if klick or lang:
                self.meldung = None
        elif self.app is None:
            if lang:
                self.sperren()
                return
            if dreh and self.apps:
                self.auswahl = (self.auswahl + dreh) % len(self.apps)
            if klick and self.apps:
                self.oeffnen()
        else:
            try:
                for _ in range(abs(dreh)):
                    if self.app:
                        self.app.dreh(1 if dreh > 0 else -1)
                if klick:
                    self.app.klick()
                if lang and self.app and not self.app.lang():
                    self.schliessen()
            except Exception as e:
                self.fehler(e)

    def zeichnen(self, jetzt):
        o = self.oled
        g = None
        t0 = getattr(o, "tft", None)
        if t0 and self.app and getattr(self.app, "gross", False) and not self.meldung:
            if self.gross is None:
                self.gross = kopflos.VirtOled(128, 128)
                self.gross.tft = t0
            g = o = self.gross
        o.fill(0)
        o.band = "app"
        if self.gesperrt:
            sperre.zeichnen(o, self.frame, self.name)
        elif self.meldung:
            ui.titel(o, "Fehler in App")
            o.text(self.meldung[0][:16], 0, 16)
            o.text(self.meldung[1][:16], 0, 28)
            o.text(self.meldung[1][16:32], 0, 38)
            ui.zurueck(o, "OK")
        elif self.app:
            self.app.bild(o, jetzt, self.frame)
        else:
            ui.menue(o, [(a.name, a.icon) for a in self.apps], self.auswahl)
        if not self.gesperrt and not self.meldung and getattr(self.app, "zeige_netz", True):
            netz.balken_zeichnen(o, netz.N.balken())          # WLAN-Staerke oben rechts
        if self.alarm:
            o.fill_rect(8, 18, 112, 28, 0)
            o.rect(8, 18, 112, 28, 1)
            o.rect(10, 20, 108, 24, 1)
            ui.mitte(o, self.alarm.alarm_text[:16], 26)
            ui.mitte(o, "Klick = Stopp", 36)
        t = getattr(o, "tft", None)             # Farb-Display: Menue und Sperre in voller Aufloesung
        o.eigen = False
        if t and not self.alarm:
            if self.gesperrt:
                o.eigen = True
                t.sperre(self.frame, self.name)
            elif self.app is None and not self.meldung:
                o.eigen = True
                t.menue([(a.name, a.icon) for a in self.apps], self.auswahl, VERSION)
            elif self.app and o.liste and not self.meldung:      # Listen der Apps im Stil des Startmenues
                o.eigen = True
                kopf = o.kopf or ("", "")
                t.liste(kopf[0], kopf[1], o.liste[0], o.liste[1], o.fuss, o.liste[2])
        o.show()
        if g is not None:                       # Website bekommt das Bild auf 128x64 verkleinert
            kopflos.halbieren(g.buf, self.oled.buf)
        self.frame += 1

    def notausstieg(self, jetzt):
        if self.enc.t.value() != 0:
            self.unten_seit = None
        elif self.unten_seit is None:
            self.unten_seit = jetzt
        elif self.app and time.ticks_diff(jetzt, self.unten_seit) > NOTAUSSTIEG_MS:
            self.schliessen()

    def schlafen(self, jetzt, aktiv):
        """Display nach eingestellter Zeit ausschalten; die naechste Eingabe weckt es nur auf."""
        if self.kopflos:
            return False
        sek = einst.SCHLAF[self.einst["s"] % len(einst.SCHLAF)]
        if aktiv:
            self.t_aktiv = jetzt
            if self.schlaf:
                self.schlaf = False
                self.oled.poweron()
                return True
        elif sek and not self.schlaf and time.ticks_diff(jetzt, self.t_aktiv) > sek * 1000:
            self.schlaf = True
            self.oled.poweroff()
        return False

    def schritt(self, jetzt):
        if self.portal and self.app is None and not self.gesperrt and not self.meldung and not self.schlaf:
            self.portal_oeffnen()
        dreh, klick, lang = self.enc.lesen()
        vd, vk, vl = self.virt.nehmen()                         # Tasten von der Website dazu
        dreh += vd
        klick = klick or vk
        lang = lang or vl
        self.hintergrund(jetzt)
        if self.alarm:
            self.schlafen(jetzt, True)
            if klick or lang:
                try:
                    self.alarm.quittieren()
                except Exception as e:
                    sys.print_exception(e)
                self.alarm = None
            dreh = klick = lang = False
        if self.schlafen(jetzt, bool(dreh or klick or lang)):
            dreh = klick = lang = False                   # erste Eingabe weckt nur
        if self.gesperrt:
            if klick or lang:
                self.gesperrt = False
        else:
            self.eingabe(dreh, klick, lang)
        self.notausstieg(jetzt)
        if self.app:
            try:
                self.app.tick(jetzt)
            except Exception as e:
                self.fehler(e)
        if self.dauer and self.app is not self.dauer:
            try:
                self.dauer.tick(jetzt)
            except Exception as e:
                sys.print_exception(e)
        try:
            netz.N.tick(jetzt, self.app is None)               # Auto-Connect nur im Hauptmenue
        except OSError:
            pass
        takt = self.app.takt if self.app else 80 if self.gesperrt else 60
        if self.schlaf:
            return
        if time.ticks_diff(jetzt, self.t_bild) >= takt:
            self.t_bild = jetzt
            try:
                self.zeichnen(jetzt)
            except OSError:            # Wackelkontakt am Display
                pass
            except Exception as e:
                self.fehler(e)


async def main():
    bus, oled = oled_starten()
    oled.fill(0)
    ui.boot(oled, VERSION)
    t = getattr(oled, "tft", None)
    if t:
        oled.eigen = True
        t.boot(VERSION)                      # Boot-Bild in Farbe
    oled.show()
    oled.eigen = False
    speicher.sd_einbinden()
    einst.anwenden(oled, einst.laden())      # gespeicherte Einstellungen (Helligkeit, Drehung ...)
    einst.hostname_setzen()                  # Pico-Name fuers WLAN
    apps, kaputt = apps_laden()
    kern = Kern(oled, Encoder(), apps)
    asyncio.create_task(kern.portal_waechter())
    for a in apps:
        a.kern = kern
        a.oled_bus = bus
    if kern.kopflos:
        web = [a for a in apps if a.name == "Web-Steuerung"]
        if web:
            kern.dauer = web[0]
            web[0].dauer_starten()
    if kaputt:
        kern.meldung = (kaputt[0][0], kaputt[0][1])
    await asyncio.sleep_ms(1500)
    while True:
        kern.schritt(time.ticks_ms())
        await asyncio.sleep_ms(10)


if __name__ == "__main__":
    asyncio.run(main())