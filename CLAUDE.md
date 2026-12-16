# PicoBot – Arbeitsanweisungen für Claude

## Projekt
MicroPython-Firmware für einen Raspberry Pi Pico 2 W (Display + Drehencoder, Web-Steuerung per Hotspot).
Kein Build, keine Tests am PC: Dateien werden per Thonny auf den Pico kopiert. Nur `qr_erzeugen.py` läuft am PC.
Ausführliche Doku: `ANLEITUNG.md` (Bedienung, Apps, Versionen) – bei Bedarf gezielt lesen, nicht komplett.

## Arbeitsregeln (wichtig)
- **So wenig Dateien wie nötig ändern**, wenn sinnvoll. Keine unnötigen Umbauten, Umbenennungen oder Formatierungen.
- **Alle Dateien dürfen bearbeitet werden, auch `main.py`** – aber immer klar sagen, welche geändert wurden, damit sie auf den Pico geladen werden.
- **Am Ende immer auflisten, welche Dateien geändert/neu erstellt wurden** (und kurz, was darin).
- Antworten auf Deutsch, kurz und verständlich.
- Zuerst nur die betroffenen Dateien lesen (Grep nutzen), nicht das ganze Repo.
- Nicht auf dem Pico testbar: ehrlich sagen, was ungetestet ist. Syntax mit `python -m py_compile <datei>` prüfen.
- `.github/workflows/` kann Claude nicht ändern (fehlende Rechte).

## Aufbau
- `main.py`: Kern (Menü, Encoder, App-Wechsel, `VERSION`, `REIHENFOLGE` der Menüeinträge). Findet `app_*.py` automatisch.
- **Neue App = nur eine neue Datei** `app_xyz.py` (Kopie von `app_vorlage.py`, am Ende `APP = Klasse`). `main.py` nur anfassen,
  wenn nötig (z. B. `REIHENFOLGE`).
- `app_basis.py`: Basisklasse/`Liste`. `ui.py`: Zeichenhilfen. `speicher.py`/`einst.py`: Speichern (JSON auf SD/Flash).
- Hardware/Treiber: `encoder.py`, `tft.py`, `sensor.py`, `imu.py`, `ir.py`, `ton.py`, `kopflos.py` (virtuelles Display).
- Netz: `netz.py`, `httpc.py`, `lansuche.py`, `wlanhilfe.py`, `knxnet.py`. Web: `web.html`, `index.html` (`app_web.py`).
- Spiele werden erst beim Start geladen (`spiel_*.py`, Speicher sparen).

## Konventionen
- Code und Kommentare auf Deutsch, Umlaute im Code als ae/oe/ue (Display-Zeichensatz).
- App-Methoden: `start/stop/dreh/klick/lang/tick/bild` (Details in `ANLEITUNG.md`). `tick` nie blockieren.
  In `stop()` alles abschalten (IRQ, WLAN, BT). Display-Bereich y 0–53, unten `ui.zurueck(...)`.
- Speicher/RAM beim Pico knapp: keine großen Listen/Strings, wenig Importe, kein asyncio-Blockieren.
- Neue Funktion für Nutzer → kurzer Absatz in `ANLEITUNG.md` (nur wenn nötig, dann zählt sie als geänderte Datei).
