# WLAN-Scan: Netze in der Naehe, Signalstaerke, verschluesselt (*) oder offen
import network
import ui
from app_basis import App, Liste, funk_aus


def scannen():
    """Liste von (name, rssi, gesichert), staerkstes zuerst, jeder Name einmal."""
    sta = network.WLAN(network.STA_IF)
    sta.active(True)
    beste = {}
    for e in sta.scan():
        try:
            name = e[0].decode()
        except UnicodeError:
            continue
        if name and (name not in beste or e[3] > beste[name][1]):
            beste[name] = (name, e[3], e[4] != 0)
    return sorted(beste.values(), key=lambda n: -n[1])


class WlanScan(App):
    name = "WLAN-Scan"
    icon = ui.IC_WLAN

    def start(self):
        self.liste = Liste()
        self._neu()

    def _neu(self):
        self.netze = None
        self.gezeigt = False
        self.fehlertext = ""

    def stop(self):
        funk_aus()

    def dreh(self, richtung):
        self.liste.dreh(richtung, len(self.netze or ()))

    def klick(self):
        self._neu()

    def tick(self, jetzt):
        # erst "Suche..." anzeigen, dann scannen (dauert ein paar Sekunden)
        if self.netze is None and self.gezeigt:
            try:
                self.netze = scannen()
            except OSError as e:
                self.netze = []
                self.fehlertext = str(e)

    def bild(self, oled, jetzt, frame):
        n = self.netze
        ui.titel(oled, "WLAN", "%d/%d" % (self.liste.i + 1, len(n)) if n else "")
        if n is None:
            ui.mitte(oled, "Suche...", 28)
            self.gezeigt = True
        elif not n:
            ui.mitte(oled, "Nichts gefunden", 22)
            ui.mitte(oled, self.fehlertext[:16], 36)
        else:
            self.liste.zeichnen(oled, [("*" if g else " ") + s for s, r, g in n])
            s, r, g = n[self.liste.i]
            oled.text("%ddBm %s" % (r, "gesich." if g else "offen"), 0, 45)
        ui.zurueck(oled, "Neu")


APP = WlanScan
