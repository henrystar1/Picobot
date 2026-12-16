# PicoBot

Ein kleines Taschengeraet im Stil des **Flipper Zero** – selbstgebaut mit einem **Raspberry Pi Pico 2 W**, einem Display und einem Drehencoder. Geschrieben in MicroPython.

Ein Geraet fuer viele Aufgaben: WLAN und Bluetooth untersuchen, Infrarot-Fernbedienungen lernen und senden, Smart Home (KNX) steuern, Sensoren auslesen, Spiele spielen – und alles zusaetzlich per Handy/iPad ueber eine eigene Website bedienen.

![PicoBot Vorschau](picobot_v60_vorschau.png)

> Aktuelle Version: **V7.5** (siehe `VERSION` in `main.py`).
> Hinweis: PicoBot ist ein Hobbyprojekt, keine Flipper-Zero-Kopie im Sinne der Funktionen (kein Sub-GHz, NFC, RFID). Nur in eigenen Netzen und mit Geraeten nutzen, die dir gehoeren oder bei denen du die Erlaubnis hast.

## Bedienung

Nur ein Drehencoder mit Taster:

| Eingabe | Wirkung |
|---|---|
| Drehen | scrollen / Wert aendern |
| Kurzer Druck | Auswahl / Aktion |
| Langer Druck | zurueck (Notausstieg: 2,5 s druecken fuehrt immer ins Menue) |

Im Hauptmenue fuehrt langer Druck zum Sperrbildschirm (Delfin-Animation).

## Funktionen (Apps)

| Bereich | Apps |
|---|---|
| **Start** | Home (Uhrzeit, Wetter, Druckerstatus), Uhr, Wetter |
| **Netzwerk** | WLAN-Scan, Netz-Info, Mein WLAN (gespeicherte Netze, Auto-Connect), Hotspot, WLAN-QR, WLAN-Router (Proxy), Portal-Login (Hotel-/Schul-WLAN), Ping/Port, LAN-Geraete |
| **Bluetooth** | Geraete suchen, Bluetooth-Radar (Signalstaerke, Geiger-Piepser), Fernbedienung (Lautstaerke / Play-Pause) |
| **Infrarot** | Signale lernen und senden, Fernbedienungen mit Lern-Assistent (TV, Beamer, Klima, LED) |
| **Smart Home** | KNX ueber IP-Router: lesen, lernen, schalten, dimmen |
| **Sensoren** | Kompass, Wasserwaage, Schrittzaehler (ICM-20948), Einbau selbst einlernen |
| **Werkzeuge** | Timer, Stoppuhr, Rechner, 3D-Drucker-Anzeige (Klipper/Moonraker) |
| **Spiele** | Snake, Pong, Ausbrechen, Tetris, Flappy, Doom |
| **System** | Einstellungen (Helligkeit, Drehung, Display-Aus, Selbsttest), Web-Steuerung |

### Web-Steuerung
Der Pico startet immer das WLAN **PicoBot** (Passwort `picobot123`). Mit dem Handy verbinden und `http://192.168.4.1` oeffnen: Dort gibt es ein **virtuelles Display** mit Tasten, Fernbedienungen, Smart-Home-Kacheln und mehr. Der Pico laeuft damit auch **ganz ohne Display** (`KOPFLOS` in `main.py`). Alternativ im Heimnetz (Menue *Web-Steuerung* → *Heimnetz*).

## Hardware

- Raspberry Pi Pico 2 W
- Display: 1,3" Farb-Display ST7789 (240x240, SPI); OLED 128x64 ebenfalls moeglich
- Drehencoder ALPS EC12 mit Taster
- Bewegungssensor ICM-20948 (z. B. WCMCU-20948) mit Kompass
- IR-Empfaenger (VS1838B o. ae.) und IR-Sendediode
- Aktiver Buzzer
- optional: SD-Karten-Modul

### Pinbelegung

| Bauteil | Pins |
|---|---|
| Drehencoder | A = GP14, B = GP15, Taster = GP21 (gegen GND) |
| Display ST7789 (SPI0) | SCL = GP6, SDA = GP7, DC = GP8, RES = GP9, BLK = GP16 |
| Sensor ICM-20948 (I2C1) | SDA = GP2, SCL = GP3 |
| IR-Empfaenger | GP4 |
| IR-Sender | GP5 (am besten ueber Transistor) |
| Buzzer | GP18 |
| SD-Karte (SPI1, optional) | SCK = GP10, MOSI = GP11, MISO = GP12, CS = GP13 |

## Installation

1. MicroPython-Firmware `RPI_PICO2_W ... v1.29.0.uf2` (mit BLE) auf den Pico flashen: BOOTSEL halten, USB einstecken, Datei auf das Laufwerk ziehen.
2. Alle Dateien dieses Repos (ausser `qr_erzeugen.py`, `test_imu.py` und den Dokus) mit **Thonny** auf den Pico kopieren – alle zusammen, immer eine Version. Mit OLED zusaetzlich `ssd1306.py`, mit SD-Karte `sdcard.py` (micropython-lib).
3. Neu starten. Das Menue erscheint, der Hotspot **PicoBot** ist an.

## Aufbau des Projekts

| Datei | Inhalt |
|---|---|
| `main.py` | Kern: Menue, Encoder, App-Wechsel, `VERSION`, Reihenfolge |
| `app_*.py` | Eine Datei pro App, wird von `main.py` automatisch gefunden |
| `app_basis.py`, `ui.py` | Basisklasse, Listen, Zeichenhilfen |
| `encoder.py`, `tft.py`, `sensor.py`, `imu.py`, `ir.py`, `ton.py`, `kopflos.py` | Hardware-Treiber (kopflos = virtuelles Display) |
| `netz.py`, `httpc.py`, `lansuche.py`, `wlanhilfe.py`, `knxnet.py` | Netzwerk |
| `speicher.py`, `einst.py`, `einbau.py` | Speichern (SD/Flash), Einstellungen, Sensor-Einbau |
| `spiel_*.py` | Spiele (werden erst beim Start geladen, spart RAM) |
| `web.html`, `index.html` | Weboberflaeche |
| `qr_erzeugen.py` | **Nur am PC**: erzeugt `qr_daten.py` fuer den WLAN-QR-Code (`pip install segno`) |

## Eigene App schreiben

1. `app_vorlage.py` kopieren, z. B. als `app_wuerfel.py`.
2. Klasse und `name` aendern, ganz unten `APP = DeineKlasse` anpassen.
3. Auf den Pico laden, neu starten – fertig. `main.py` bleibt unveraendert.

Ist eine App kaputt, erscheint nur eine Fehlermeldung, die anderen laufen weiter.

## Dokumentation

Alle Details zu Bedienung, jeder App und allen Versionen: **[ANLEITUNG.md](ANLEITUNG.md)**.

## Status

Nicht alles ist an echter Hardware getestet (z. B. KNX-Smart-Home, Wetter). Rueckmeldungen und Issues sind willkommen.
