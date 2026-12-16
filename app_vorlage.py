# app_vorlage.py - So sieht eine eigene App aus (Beispiel: Zaehler).
#
# Kopieren, z. B. als app_zaehler.py, auf den Pico laden - fertig.
# main.py findet jede Datei app_*.py selbst. Wichtig ist die Zeile APP = ... unten.
# Nicht benoetigte Methoden kann man einfach loeschen.
import ui
from app_basis import App


class Zaehler(App):
    name = "Zaehler"
    icon = b"\x18\x18\x18\xff\xff\x18\x18\x18"   # Plus-Zeichen
    im_web = True                                # auch auf der Website zeigen

    def start(self):
        self.hinweis = ""

    def stop(self):
        pass                      # hier Hardware wieder abschalten

    def dreh(self, richtung):
        self._aendern(richtung)

    def klick(self):
        self._aendern(-self._wert())
        self.hinweis = "auf 0 gesetzt"

    def lang(self):
        return False              # False = zurueck ins Menue

    def tick(self, jetzt):
        pass                      # z. B. Sensor abfragen, nie lange warten

    def bild(self, oled, jetzt, frame):
        ui.titel(oled, self.name)
        ui.mitte(oled, str(self._wert()), 24)
        ui.mitte(oled, self.hinweis, 42)
        ui.zurueck(oled, "Null")

    # --- eigene Funktionen darfst du frei dazuschreiben ---
    def _wert(self):
        return self.laden({"wert": 0})["wert"]

    def _aendern(self, um):
        self.speichern({"wert": self._wert() + um})
        self.hinweis = "gespeichert"

    # --- nur fuer die Website (muss auch ohne start() funktionieren) ---
    def web_status(self):
        return {"info": "Stand: %d" % self._wert(),
                "knoepfe": [("+1", "um", "1"), ("-1", "um", "-1")]}

    def web_befehl(self, c, a):
        if c == "um":
            self.speichern({"wert": self._wert() + int(a)})


APP = Zaehler
