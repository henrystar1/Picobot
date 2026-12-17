# PicoBot V6.0 – Anleitung

## Auf den Pico laden
1. Firmware `RPI_PICO2_W ... v1.29.0.uf2` (mit BLE) flashen: BOOTSEL halten, USB einstecken, Datei aufs Laufwerk ziehen.
2. Alle Dateien dieses Pakets in Thonny auf den Pico speichern (alle zusammen, eine Version):
   `main.py ui.py encoder.py app_basis.py app_*.py web.html`
   plus deine bisherigen `ssd1306.py speicher.py ir.py sensor.py` (unverändert, V5.6).
   Alte Dateien `anzeige.py` und `index.html` werden nicht mehr gebraucht.
3. Bedienung: **Drehen** = scrollen/ändern, **kurzer Druck** = Auswahl/Aktion,
   **langer Druck** = zurück (Notausstieg: 2,5 s drücken geht immer zurück ins Menü).

## Eigene App hinzufügen (ohne etwas anderes anzufassen)
1. `app_vorlage.py` kopieren, z. B. als `app_wuerfel.py`.
2. Klasse und `name` ändern, ganz unten `APP = DeineKlasse` anpassen.
3. Auf den Pico laden und neu starten. Fertig – `main.py` findet jede Datei `app_*.py` selbst
   und hängt sie unten ins Menü. Ist deine App kaputt, erscheint nur eine Fehlermeldung,
   die anderen Apps laufen weiter.

| Methode | Wann |
|---|---|
| `start()` / `stop()` | App öffnet / schließt. In `stop()` alles abschalten (IRQ, WLAN, BT) |
| `dreh(richtung)` | Encoder gedreht, +1 oder -1 |
| `klick()` | kurzer Druck |
| `lang()` | langer Druck; `False` = zurück ins Menü, `True` = App hat es selbst behandelt |
| `tick(jetzt)` | läuft ständig, nie lange warten |
| `bild(oled, jetzt, frame)` | zeichnen (Bereich y 0–53), unten `ui.zurueck(oled, "Aktion")` |
| `web_status()` / `web_befehl(c, a)` | nur mit `im_web = True`: erscheint in der Web-Steuerung |

Hilfen: `self.speichern(daten)` / `self.laden(standard)` (eigene Datei je App, über `speicher.py`),
`ui.titel`, `ui.mitte`, `ui.icon8`, `Liste` (scrollbare Auswahl) aus `app_basis`, eigene Funktionen frei erlaubt.
Reihenfolge im Menü: Standard-Apps zuerst, deine danach alphabetisch.
Icon: 8 Bytes, je eine Zeile 8×8 Pixel (1 = Punkt).

## WLAN-Router (Proxy)
Die normale MicroPython-Firmware kann kein NAT. Deshalb arbeitet der Pico als **Proxy**:
1. App „WLAN-Router“: Netz suchen, auswählen, Passwort mit dem Encoder eingeben (oder über die Web-Steuerung am Handy). Wird gespeichert.
2. Verbinden sich Geräte mit dem WLAN **PicoBot-Netz** (Passwort `picobot123`), dort den Proxy **192.168.4.1, Port 8080** einstellen (iPad/iPhone: WLAN-Einstellungen → Proxy → Manuell).
3. Im Internet erscheint nur der Pico, andere Geräte sehen sich nicht. Maximal 4 Verbindungen gleichzeitig, kein Streaming. Nur in Netzen nutzen, in denen du das darfst.
Funktioniert für Browser/Apps mit Proxy-Unterstützung (HTTP und HTTPS), nicht für alles.

## Bluetooth (V6.1)
- **Geräte suchen:** zeigt Name, sonst Hersteller (z. B. „Apple ..66“). iPads/iPhones senden ihren Namen oft gar nicht und wechseln ihre Adresse alle paar Minuten.
- **Fernbedienung:** PicoBot meldet sich als Bluetooth-Fernbedienung „PicoBot“. Am iPad: Einstellungen → Bluetooth → PicoBot antippen. Drehen = Lautstärke, Klick = Play/Pause.
- **Kopplung löschen:** nötig, wenn du PicoBot am iPad „Dieses Gerät ignorieren“ gesetzt hast.

## Router-Diagnose (V6.1)
Im laufenden Router wechselt die Anzeige alle 3 s zwischen Zugangsdaten und Diagnose
(Internet-Test, Anzahl Anfragen, offene Verbindungen, letzter Fehler).

## Neu in V6.2
- **Netz-Info:** verbindet mit dem im Router gespeicherten WLAN. Drehen = Seiten (Verbindung, IP, DNS/Maske, MAC, Internet-Test, System mit RAM/Flash/Temperatur).
- **WLAN-QR:** Hotspot-Namen wählen, QR-Code mit der Handy-Kamera scannen = verbinden. Ändert man Namen/Passwort in `app_hotspot.py`, am PC `python qr_erzeugen.py` ausführen (braucht `pip install segno`) und die neue `qr_daten.py` auf den Pico laden.
- **Spiele:** Snake, Pong, Ausbrechen. Drehen = steuern, Klick = Pause/Neustart, langer Druck = zurück. Bestwerte werden gespeichert.
- **Bluetooth „Naechstes Geraet“:** zeigt live die Geräte mit dem stärksten Signal. iPad direkt neben den Pico legen, dann ist es meist der oberste Eintrag.
- **Router:** höchstens 2 Verbindungen gleichzeitig (der Pico hat nur wenig Netzwerkspeicher, sonst ENOMEM). Seiten laden dadurch langsamer, aber stabiler.

Neue Dateien auf den Pico: `app_netinfo.py app_qr.py app_spiele.py qr_daten.py`.
Ersetzt: `main.py ui.py app_router.py app_bluetooth.py`.

## Infrarot: Signale und Fernbedienungen (ab V6.3)

- **Lernen**: Taste der Original-Fernbedienung auf den Empfänger richten → "Empfangen" → Klick → **Name eingeben (Pflicht)**.
- **Namen eingeben**: Drehen wählt ein Zeichen, Klick fügt es an. Ganz links stehen `OK` (fertig), `<-` (löschen) und `abc>` (Gruppe wechseln: klein, GROSS, Zahlen, Sonderzeichen). Ohne Text lässt sich `OK` nicht bestätigen. Umlaute werden zu ae/oe/ue.
- **Fernbedienung**: Menü *Fernbedienung* → `+ Neue Fernb.` → Name (Pflicht). Darin `+ Taste` → Signal aus der Bibliothek wählen → Tastenname. Klick auf eine Taste sendet sie.
- **Bearbeiten** (in der Fernbedienung): Taste wählen → Umbenennen, Nach oben, Löschen. Lang drücken verlässt den Bearbeiten-Modus. Dazu *Umbenennen* und *Fernb. loeschen* (mit Rückfrage).
- Grenzen: 8 Fernbedienungen, 12 Tasten je Fernbedienung. Jede Taste trägt eine Kopie ihres Signals, auch wenn das Signal später umbenannt wird.
- **Web**: siehe Abschnitt *Neu in V7.1* unten.

## Sperrbildschirm, Einstellungen, Pico-Name (ab V6.4)

- **Sperrbildschirm**: Im Hauptmenü die Taste lang halten → kleiner Delfin mit Mond, Sternen, Wellen und Blasen (macht ab und zu den Mund auf). Ein Klick bringt dich zurück ins Menü (Drehen allein entsperrt nicht). Der Name oben links ist der Pico-Name. Die Animation steht in `sperre.py` und lässt sich dort ändern.
- **Einstellungen** (gespeichert in `einst.json`, gelten ab dem nächsten Start automatisch): Helligkeit (4 Stufen), Display 180° drehen, Encoder-Richtung umkehren, Display aus nach 30 s / 60 s / 5 min (die erste Eingabe weckt es nur auf), Sperren, Selbsttest (SD, Sensor, Flash, IR-Empfänger-Pegel, Encoder-Pins live, Buzzer-Piep).
- **Pico-Name**: *Name aendern* setzt den Namen (im Router erscheint er als Hostname, Leerzeichen werden zu `-`). *Netz hinzufuegen* sucht Netze, fragt das Passwort ab (Zeichengruppe `abc>` hat für Passwörter eine zusätzliche Sonderzeichen-Gruppe) und verbindet sofort. *Verbinden* nimmt das stärkste gespeicherte Netz in Reichweite. Bis zu 6 Netze, jedes lässt sich unter *Gespeichert* verbinden oder löschen. Die Verbindung bleibt auch nach dem Verlassen der App bestehen, bis eine andere WLAN-App sie übernimmt.
- Passwörter liegen im Klartext in `pico.json` (auf SD oder Flash).

## Drucker (Klipper) und Uhr (ab V6.5)

- **Drucker**: zeigt den Druckfortschritt deines Klipper-Druckers über die Moonraker-Schnittstelle. Adresse eingeben als `192.168.x.x:81` (die Adresse deiner Mainsail/Fluidd-Seite; ohne Port nimmt er 81, Moonraker direkt wäre `:7125`). Dann *Anzeigen*: ist der Pico nicht im WLAN, verbindet er sich mit dem stärksten gespeicherten Netz. Neue Netze mit Passwort wählst du unter *WLAN waehlen* oder auf der Website (Bereich Drucker: Adresse, WLAN-Name, WLAN-Passwort). In der Anzeige wechselt Drehen zwischen **Balken** und **Kreis**; sichtbar sind Status, Datei, Prozent, Restzeit sowie Düse und Bett (ist/soll). Klick während des Druckens: Pause/Fortsetzen oder Abbrechen (mit Rückfrage).
- Erweiterbar: neue Aktionen sind nur ein Eintrag in `_aktionen()` plus ein Aufruf von `self._senden("/printer/...", "Text")` in `app_drucker.py`.
- **Uhr**: holt die Zeit beim Öffnen per Internet (NTP, deutsche Zeit mit automatischer Sommerzeit) und trennt danach das WLAN. Drehen wechselt zwischen Digital und Analog, Klick holt die Zeit neu. Ohne Strom verliert der Pico die Zeit, beim nächsten Öffnen holt er sie wieder.

## Drucker: Dateien drucken und Temperatur (ab V6.6)

- **Menü**: Anzeigen · Datei drucken · Temperatur · WLAN waehlen · Adresse aendern. Aus der Anzeige kommst du per Klick in ein Aktionsmenü (beim Drucken: Pause/Fortsetzen, Abbrechen, Temperatur; im Leerlauf: Datei drucken, Temperatur).
- **Datei drucken**: zeigt den G-Code-Ordner deines Druckers, Unterordner als `/Name`, Dateien nach Datum (neueste zuerst, max. 50). Klick auf eine Datei → *Druck starten*. Lang drücken geht eine Ebene hoch.
- **Temperatur**: *Duese einstellen* und *Bett einstellen* (Drehen in 5-Grad-Schritten, Klick setzt), dazu Vorgaben PLA 205/60, PETG 235/80, ABS 250/100 und *Alles aus*. Die Vorgaben stehen oben in `app_drucker.py` in `TEMPS`.

## Portal-Login (ab V6.7)

Für WLANs ohne Passwort, bei denen man im Browser einen Code eingeben muss (Hotel, Schule, Camping ...):
1. App *Portal-Login* → *Anmelden*. Der Pico verbindet sich mit dem stärksten gespeicherten WLAN (neues offenes WLAN vorher unter *WLAN waehlen* hinzufügen, Passwort leer lassen).
2. Er sucht die Anmeldeseite, liest das Formular und fragt dich den Code ab (Zeichenrad wie bei Passwörtern). Hat die Seite zwei Felder (Benutzer und Passwort), fragt er beide nacheinander. Gibt es nur eine Zustimmen-Seite, genügt ein Klick.
3. Danach prüft er, ob das Internet frei ist ("Internet frei"). Sonst zeigt er die Antwort der Seite (z. B. "Code ungueltig").

Grenzen: Seiten, die JavaScript brauchen (Passwort-Hashing, Pflicht-Buttons), und manche Anbieter-Portale funktionieren so nicht.

## Zentrales WLAN (ab V6.8)

- **Mein WLAN** (früher Pico-Name) ist die eine Stelle für WLAN: Netze hinzufügen/löschen, verbinden, Pico-Namen setzen, *Auto-Connect* an/aus. Auto-Connect gibt es auch in den *Einstellungen* (Auto-WLAN).
- Mit Auto-Connect verbindet sich der Pico im Hauptmenü selbst mit den gespeicherten Netzen (nacheinander, bei Misserfolg 45 s Pause). Läuft eine App, die das Funkmodul selbst braucht (Hotspot, Router, Web ...), wartet er, bis du im Menü bist.
- **Oben rechts** zeigt ein Symbol mit 3 Balken die Signalstärke, solange du verbunden bist (nicht in Spielen und im Sperrbildschirm).
- Drucker, Uhr, Portal-Login und WLAN-Router nutzen dieselbe Netz-Liste und bleiben mit der bestehenden Verbindung verbunden. Gewechselt wird nur in *Mein WLAN*. Wer trennt (*Trennen*), wird 2 Minuten nicht automatisch wieder verbunden.
- **Uhrzeit ohne WLAN-Passwort**: Verbinde dein Handy mit dem Pico-Hotspot und öffne die Website (App *Web-Steuerung*). Das Handy schickt dabei die aktuelle Uhrzeit an die App *Uhr*. Mit Internet (auch offenes WLAN) holt die Uhr sie per NTP.

## Anmeldeseite automatisch erkennen (ab V6.9)

Nach jeder neuen WLAN-Verbindung prüft der Pico einmal im Hintergrund, ob eine Anmeldeseite davor liegt. Wenn ja und du im Hauptmenü bist, öffnet er die App *Portal-Login* von selbst, liest das Formular und fragt nach dem Code (ist gerade eine andere App offen, wartet er, bis du im Menü bist). Abschalten: Einstellungen → *Portal-Auto*.

## Neu in V7.0

**Hintergrund-Alarm**: Apps können im Hintergrund weiterlaufen (Timer, Schritte). Klingelt etwas, erscheint ein Kasten über allem, der Piepser (GP18) läuft, und der Bildschirm geht an. *Klick* oder *lang drücken* beendet den Alarm, Drehen wird ignoriert. Eigene Apps: Methode `hintergrund(jetzt)` (True = Alarm), dazu `alarm_text` und `quittieren()` (siehe `app_timer.py`).

- **Home** (erste App): Uhrzeit, Datum, WLAN-Name, Wetter und Druckerstatus. Drehen wählt das Ziel (Drucker/Wetter/Uhr/Mein WLAN), Klick öffnet es. Die Zeit kommt einmal per NTP, wenn WLAN da ist.
- **Wasserwaage**: Libelle und Röhren-Ansicht (Drehen wechselt), Klick = aktuelle Lage als Null setzen. Benutzt den Lagesensor (Orientierung in `sensor.py`: `OBEN`, `VORNE`).
- **Schritte**: zählt im Hintergrund, auch wenn die App zu ist. Erst eine Serie von 3 Schritten zählt als Gehen. Empfindlichkeit hoch/mittel/niedrig im Menü, Wert wird alle 30 s gespeichert. Genauigkeit hängt vom Einbau ab; wenn er zu viel/wenig zählt, die Stufe ändern (`STUFEN` oben in `app_schritte.py`).
- **Wetter**: Open-Meteo (kein Schlüssel nötig), Seiten Aktuell / Vorhersage / Aktionen. Stadt per Zeichenrad, braucht WLAN mit Internet (HTTPS). Noch nicht am echten Netz getestet.
- **Timer**: 1/3/5/10/15/30 min oder *Eigene Zeit* (MM:SS). Läuft im Hintergrund, Klick = Pause, danach lang drücken = Abbrechen.
- **Stoppuhr**: Klick Start/Stopp, Drehen während des Laufs = Runde, lang drücken im Stand = zurücksetzen.
- **Rechner**: Zeichenrad mit `1234567890+-*/.()=C<`; `=` rechnet, `C` löscht, `<` löscht ein Zeichen. Kein Potenzieren, Division durch 0 zeigt "Fehler".
- **Ping/Port**: kein ICMP (MicroPython kann das nicht), stattdessen TCP-Verbindungsaufbau auf Port 80/443 (auch "Verbindung abgelehnt" gilt als erreichbar). Dazu Port-Check einer Liste (`PORTS` in `app_ping.py`), einzelner Port, DNS-Test. Ziel standardmäßig der Router.
- **Bluetooth-Radar** (ersetzt "Naechstes Geraet"): Kreisdiagramm mit Radarstrahl, Punkte nach Signalstärke. Drehen wählt ein Gerät, Klick = *Verfolgen*: dBm, grobe Entfernung, Verlaufsgraph und Geiger-Piepser (Klick schaltet Ton an/aus). Entfernung ist nur eine Schätzung.
- **Neue Spiele**: *Tetris* (Drehen = bewegen, Klick = drehen, zweimal schnell klicken = fallen lassen), *Flappy* (Drehen oder Klick = flattern), *Doom* (Drehen = umschauen, Klick = losgehen/stehen, geschossen wird automatisch, wenn ein Monster im Fadenkreuz ist). Die Spiele werden erst beim Start geladen (Speicher). Lang drücken beendet.
- Wenn Doom ruckelt: `STRAHLEN` in `spiel_doom.py` auf 16 senken.

## Neu in V7.1: Fernbedienungen wie echte Fernbedienungen

**Website** (App *Web-Steuerung*, Bereich Infrarot):
- Oben Reiter pro Fernbedienung, dazu `＋ Neu`. Jede Fernbedienung sieht aus wie eine echte: runde Power-/An-/Aus-Tasten oben, Lautstärke/Programm als Wippen (`+` / `−`), Steuerkreuz mit OK, Zifferblock, darunter alle übrigen Tasten. Die Anordnung entsteht automatisch aus den Tastennamen (`Power`, `Vol+`/`Vol-`, `Ch+`/`Ch-`, `Hoch`/`Runter`/`Links`/`Rechts`/`OK`, `0`–`9`). Tasten mit den Namen `Rot`, `Gruen`, `Blau`, `Gelb`, `Weiss` werden farbig.
- **Draufdrücken sendet sofort.** Bei Wippen und Steuerkreuz sendet gedrückt halten wiederholt (z. B. Lautstärke).
- **✎ Bearbeiten** an der Fernbedienung: Tasten antippen → *Neu lernen*, *Umbenennen*, *nach vorn/hinten*, *Löschen*. Darunter *Taste hinzufügen* (Name eintippen oder aus der Liste wählen → *Lernen*), *Fehlende Tasten lernen* (aus einer Vorlage), *Aus Bibliothek*, Fernbedienung umbenennen/löschen.
- Die Signal-Bibliothek (einzelne Signale) steht eingeklappt darunter.

**Lern-Assistent** (am Gerät und auf der Website):
- Neue Fernbedienung → Name → **Vorlage**: *Leer*, *TV* (26 Tasten), *Beamer* (15), *Klima* (8), *Licht/LED* (10). Der Pico fragt dann Taste für Taste ab: Name groß anzeigen, du drückst die Taste auf der Original-Fernbedienung, er speichert sie und geht zur nächsten (kurze Pause, damit eine noch gedrückte Taste nicht doppelt zählt). Am Gerät: Klick = überspringen, Drehen = vor/zurück, lang drücken = fertig. Auf der Website gibt es dafür Knöpfe in einem grünen Kasten.
- `+ Taste` in einer Fernbedienung: *Direkt lernen* (Taste drücken, dann benennen), *Vorlagenname* (Namen aus einer Liste, z. B. `Vol+`) oder *Aus Signalliste*. Im Bearbeiten-Modus: Taste → *Neu lernen*.
- Tasten tragen ihr Signal selbst: die Grenze von 20 Signalen in der Bibliothek gilt für Fernbedienungen nicht. Bis zu 40 Tasten pro Fernbedienung, 8 Fernbedienungen.
- Eigene Vorlagen: `VORLAGEN` oben in `app_ir.py` (Name + Tastenliste, Namen max. 14 Zeichen).

## Neu in V7.2: Sensor-Einbau selbst einlernen

Der Kompass läuft falsch herum oder Wasserwaage/Kompass kippen in die falsche Richtung? Dann nicht mehr `sensor.py` von Hand ändern:
- App *Kompass* → Klick → **Einbau einlernen**. Der Pico führt dich durch vier Schritte (Display zeigt Fortschrittsbalken):
  1. **Flach hinlegen**, Display nach oben, ruhig halten → er merkt sich, wo „oben" ist.
  2. **Oberkante (Display-Oberseite) nach unten kippen**, etwa 45°, ruhig halten → er merkt sich, wo „vorne" ist.
  3. Wieder flach legen, dann die **rechte Seite nach unten kippen** (Kontrolle; bei falscher Richtung meldet er „Das war links!" und du wiederholst).
  4. 15 Sekunden **drehen und in alle Richtungen kippen** (wie eine Acht, auch schräg). Daraus erkennt er die Kompass-Achsen und den Eigenmagnetismus des Aufbaus und kalibriert den Kompass gleich mit.
- Ergebnis „Sehr gut"/„Gut" wird in `einbau.json` gespeichert und gilt für Kompass, Wasserwaage, Schritte und Kopfüber-Erkennung. „Unsicher" wird nicht gespeichert: nochmal, mit mehr Kippen und weg von Metall/Magneten/Kabeln.
- **Einbau zuruecks.** setzt alles auf die Werte aus `sensor.py` zurück. **Kompass drehen** ist die bisherige reine Magnet-Kalibrierung.
- Hinweis: Die Erkennung nimmt an, dass das Erdfeld nach unten zeigt (Nordhalbkugel, z. B. Deutschland).

## Neu in V7.3: Smart Home (KNX), LAN-Geraete, Web im Heimnetz

**Alle Dateien zusammen hochladen:** `knxnet.py, lansuche.py, app_knx.py, app_geraete.py, app_web.py, web.html, ui.py, main.py`

### Smart Home (KNX-Router)
1. Pico ins Heim-WLAN bringen (Menue WLAN). Dann *Smart Home > Einstellungen > Router suchen* (oder *IP eingeben*).
2. **Lesen/Lernen:** *+ Lesen/Lernen* waehlen, dann am Lichtschalter etwas schalten. Das Telegramm erscheint in der Liste (Gruppenadresse + Wert, z. B. `1/1/3 ein`). Draufklicken, Namen vergeben, fertig. Der Typ wird aus den Daten geraten:
   `sw` = Schalter, `pct` = Dimmer/Prozent, `wert` = nur anzeigen.
3. Schalter: Klick = umschalten. Der Pico merkt sich den letzten Stand aus dem Bus.
4. **iPad/Browser:** *Web-Steuerung* oeffnen, per Klick auf **Heimnetz** schalten (zweiter Klick wieder Hotspot). Im iPad dann `http://<IP vom OLED>` im selben WLAN oeffnen. Dort gleiche Funktionen: Kacheln, Slider, Lesen/Lernen, Umbenennen/Loeschen, Router-Einstellungen.
- Modus **Tunnel** (Standard): der Router braucht einen freien Tunnel-Slot. **Routing** (Multicast) ist experimentell.
- Gesendete Telegramme haben die Quelladresse 0.0.0 (vom Router vergeben). Bei Tunnel ist das normal.
- Wichtig: noch nicht an echter Hardware getestet, bitte Rueckmeldung (Router-IP, verbindet Tunnel?, Telegramm-Ausgabe).

### LAN-Geraete
Sucht alle Geraete im Heimnetz (TCP-Sweep ueber das /24-Netz + mDNS/SSDP fuer Namen). Liste zeigt `.23  Name`. Klick = Detailseite mit grosser IP, Name und offenen Diensten. Letzte Zeile *~ neu suchen*. Auch im Browser sichtbar.
- Geraete mit strenger Firewall (keine offenen/abgelehnten Ports) koennen fehlen. Keine MAC/Hersteller (Pico kann kein ARP).

### Web-Steuerung
Klick wechselt Hotspot (eigenes WLAN "PicoBot") <-> Heimnetz. Die Wahl wird gespeichert; bricht man die WLAN-Auswahl ab, geht es zurueck zum Hotspot.

### V7.3a Fehlerkorrekturen
- LAN-Geraete: Absturz in der Liste (`ljust`) und Speicherfehler beim Scan behoben (weniger/adaptive parallele Verbindungen).
- Doom: `math.hypot` gibt es nicht in MicroPython, ersetzt.
- KNX-Routersuche: probiert zusaetzlich jede Adresse im Netz einzeln an (Multicast kommt oft nicht durch), dauert bis ca. 7 s. Wenn nichts gefunden wird: IP von Hand eingeben (Router-IP siehst du in *LAN-Geraete*, meist mit Port 80/443 und Name).
- Ohne Router-IP zeigt *Lesen* jetzt den Hinweis "Erst Router-IP einstellen", sonst den Verbindungsstatus.

## Neu in V7.4: Betrieb ohne Display (alles ueber die Website)

**Alle Dateien zusammen hochladen:** `kopflos.py` (neu), `main.py`, `app_web.py`, `app_basis.py`, `app_knx.py`, `knxnet.py`, `web.html`

1. Pico einstecken. Er startet **immer** den Hotspot **PicoBot** (Passwort `picobot123`). Mit iPad/Handy verbinden, im Browser `http://192.168.4.1` oeffnen (falls die Anmeldeseite von selbst aufgeht, lieber Safari/Chrome nehmen).
2. Oben auf der Seite ist das **virtuelle Display** (genau das OLED-Bild, live) mit den Tasten: `◀ ▶` = Encoder drehen (gedrueckt halten wiederholt), `●` = Klick (lange halten = lang), `Zurueck / lang` = langer Druck. Auch per Wischen ueber das Display, Mausrad oder Tastatur (Pfeile, Enter, Esc).
3. Darunter die normalen Web-Bereiche (Infrarot, Smart Home, LAN-Geraete ...).
4. Der Hotspot bleibt immer an: Apps wie WLAN-Scan/Router verbinden den Pico zusaetzlich mit dem Heimnetz, schalten den Hotspot aber nicht mehr ab. Ist er doch mal weg (z. B. App "Hotspot" aendert den Namen), holt ihn der Pico nach ca. 6-9 s zurueck. Die Web-App im Menue zeigt nur noch die Daten an.
5. Wieder mit Display: in `main.py` oben `KOPFLOS = False` setzen. Wird gar kein OLED gefunden, laeuft der Pico automatisch ohne.
- Das Display schlaeft im Kopflos-Betrieb nie ein; der Encoder (Hardware) funktioniert weiter parallel.

### KNX-Diagnose
Smart Home > Router & Verbindung > IP eintragen > **Diagnose**: zeigt, ob das Geraet erreichbar ist, welche Ports offen sind, Web-Server/Titel, ob es KNXnet/IP antwortet (mit Namen) und ob ein Tunnel-Platz frei ist.

## Neu in V7.6: Comic-Oberfläche in Farbe (Farb-Display)
- Mit dem ST7789-Display (`TFT_AN = True`) sind **Boot-Bild, Hauptmenü und Sperrbildschirm** jetzt in voller Auflösung (240x240) und bunt im Comic-Stil gezeichnet (gelbe Auswahl, bunte Icon-Blasen, schwarze Umrisse, Wal mit Fontäne).
- Die Apps selbst werden weiter aus dem 128x64-Bild hochskaliert (Farbe aus `TFT_FARBE`). Die Website zeigt weiter das 128x64-Bild.
- Geänderte Dateien: `tft.py`, `main.py`, `kopflos.py` (alle drei auf den Pico kopieren).

## Neu in V7.7: Farbe in den Apps, grosse Spiele, KNX-Sende-Adresse
**Alle Dateien zusammen hochladen:** `main.py, tft.py, kopflos.py, ui.py, app_basis.py, encoder.py, knxnet.py, app_knx.py, app_home.py, app_drucker.py, app_spiele.py, app_bluetooth.py, spiel_tetris.py, spiel_flappy.py, spiel_doom.py`
- **Listen/Menüs in allen Apps** (Smart Home, Drucker, IR, Einstellungen, Bluetooth ...) sehen auf dem Farb-Display aus wie das Startmenü (Comic-Zeilen, gelbe Auswahl, Fusszeile mit `lang` und Klick-Aktion).
- **Home, Drucker (Live), alle Spiele** nutzen die ganze Display-Fläche (128x128 statt 128x64) und sind farbig: Monster in eigenen Farben, farbige Wände/Decke/Boden, Tetris-Steine je Form eine Farbe. Die Website zeigt dafür das auf 128x64 verkleinerte Bild.
- Eigene Farben in einer App: `ui.farbe(o, 1..15)` vor dem Zeichnen (1 rot, 2 orange, 3 gelb, 4 grün, 5 cyan, 6 blau, 7 lila, 8 rosa, 9 weiss, 10 ziegel, 11 grau, 12 dunkelgrün, 13 hellgrau, 14 dunkelblau, 15 braun, 0 = Standard).
- **KNX "Sende-Adresse":** Dimmer/Licht haben meist eine *Status*-Adresse (die PicoBot beim Lesen lernt) und eine andere *Steuer*-Adresse. Smart Home > Gerät wählen > **Sende-Adresse** > Adresse der Steuerung eintragen (z. B. `1/1/5`). PicoBot sendet dann dorthin und fragt den Stand an der Status-Adresse ab. Bleibt die Quittung des Routers aus, erscheint "Keine Quittung".
- **Encoder:** liest A/B jetzt regelmässig neu ein, damit ein verlorener Impuls (Wackelkontakt) den Encoder nicht mehr "festhängen" lässt.
