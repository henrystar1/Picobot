# knxnet.py - KNXnet/IP fuer PicoBot: mit dem KNX-IP-Router/-Interface reden (UDP, ohne Blockieren).
# Modus "tunnel": Verbindung zum Router (Port 3671), Telegramme vom Bus kommen an und koennen gesendet werden.
# Modus "routing": Multicast 224.0.23.12 (experimentell, geht nur wenn der Pico Multicast empfaengt).
# Alle Aufrufe sind nicht-blockierend: tick() regelmaessig aufrufen, es gibt neue Telegramme zurueck.
import socket
import struct
import time

PORT = 3671
MCAST = "224.0.23.12"
LOKAL_PORT = 3672

SEARCH_REQ, SEARCH_RES = 0x0201, 0x0202
CONNECT_REQ, CONNECT_RES = 0x0205, 0x0206
STATE_REQ, STATE_RES = 0x0207, 0x0208
DISC_REQ, DISC_RES = 0x0209, 0x020A
TUNNEL_REQ, TUNNEL_ACK = 0x0420, 0x0421
ROUTING_IND = 0x0530

LESEN, ANTWORT, SCHREIBEN = 0, 1, 2          # APCI
FEHLER = {0x22: "Typ nicht unterstuetzt", 0x23: "Version nicht unterstuetzt", 0x24: "keine ID",
          0x25: "keine Verbindung", 0x26: "Daten-Verbindung", 0x27: "KNX-Verbindung", 0x29: "Tunnel belegt"}


def ga_text(ga):
    return "%d/%d/%d" % (ga >> 11, (ga >> 8) & 7, ga & 255)


def ga_lesen(text):
    """'1/2/3' -> 16-Bit-Zahl oder None."""
    try:
        t = [int(x) for x in text.strip().split("/")]
    except ValueError:
        return None
    if len(t) == 3 and 0 <= t[0] < 32 and 0 <= t[1] < 8 and 0 <= t[2] < 256:
        return (t[0] << 11) | (t[1] << 8) | t[2]
    return None


def _hpaI(ip, port):
    return b"\x08\x01" + bytes([int(x) for x in ip.split(".")]) + struct.pack(">H", port)


def kopf(typ, body):
    return struct.pack(">BBHH", 6, 0x10, typ, 6 + len(body)) + body


def emi_bauen(ga, apci, daten, code=0x11, quelle=0):
    """cEMI-Rahmen fuer ein Gruppentelegramm. daten: Zahl 0..63 (1-Bit-/6-Bit-Wert) oder bytes."""
    if isinstance(daten, int):
        laenge, tail = 1, bytes([0x00, (apci << 6) | (daten & 0x3F)])
    else:
        laenge, tail = len(daten) + 1, bytes([0x00, apci << 6]) + bytes(daten)
    return bytes([code, 0, 0xBC, 0xE0, quelle >> 8, quelle & 255, ga >> 8, ga & 255, laenge]) + tail


def emi_lesen(b):
    """cEMI -> (ga, apci, daten) fuer Gruppentelegramme vom Bus, sonst None. daten: int (<= 6 Bit) oder bytes."""
    try:
        if b[0] != 0x29:                 # nur L_Data.ind (kommt vom Bus)
            return None
        i = 2 + b[1]
        if not b[i + 1] & 0x80:          # keine Gruppenadresse
            return None
        ga = (b[i + 4] << 8) | b[i + 5]
        n = b[i + 6]
        t0, t1 = b[i + 7], b[i + 8]
        apci = ((t0 & 3) << 2) | (t1 >> 6)
        if apci > 2:
            return None
        if n == 1:
            return ga, apci, t1 & 0x3F
        return ga, apci, bytes(b[i + 9:i + 8 + n])
    except IndexError:
        return None


def eigene_ip():
    try:
        import network
        return network.WLAN(network.STA_IF).ifconfig()[0]
    except Exception:
        return "0.0.0.0"


def wert_text(daten):
    """Telegramminhalt als kurzer Text."""
    if isinstance(daten, int):
        return "An" if daten == 1 else "Aus" if daten == 0 else str(daten)
    if len(daten) == 1:
        return "%d%%" % ((daten[0] * 100 + 127) // 255)
    if len(daten) == 2:                  # 16-Bit-Gleitkomma (z. B. Temperatur)
        v = (daten[0] << 8) | daten[1]
        m = v & 0x7FF
        if v & 0x8000:
            m -= 2048
        return "%.1f" % (0.01 * m * (1 << ((v >> 11) & 15)))
    return "".join(["%02x" % x for x in daten])[:12]


class Knx:
    def __init__(self, ip, modus="tunnel", port=PORT, lport=LOKAL_PORT):
        self.ip, self.modus, self.port, self.lport = ip, modus, port, lport
        self.s = None
        self.status = "aus"          # aus | verbinde | ok | fehler
        self.text = ""
        self.kanal = 0
        self.seq_aus = 0
        self.seq_ein = 0
        self.warte = 0
        self.t = 0                   # Zeit der letzten Aktion
        self.t_hb = 0
        self.t_rx = 0
        self.hb_offen = 0
        self.neu_bis = 0
        self.queue = []
        self.pending = None
        self.eigene = "0.0.0.0"
        self.lp = lport
        self.versuch = 0
        self.sendfehler = ""         # Text fuer die App, wenn der Router ein Senden nicht quittiert

    # ---------- Socket ----------
    def _oeffnen(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except (OSError, AttributeError):
            pass
        port = PORT if self.modus == "routing" else self.lport
        s.bind(("0.0.0.0", port))
        try:
            self.lp = s.getsockname()[1]
        except (AttributeError, OSError):
            self.lp = port
        if self.modus == "routing":
            mem = getattr(socket, "IP_ADD_MEMBERSHIP", 3)
            s.setsockopt(socket.IPPROTO_IP, mem, bytes([224, 0, 23, 12]) + bytes([int(x) for x in self.eigene.split(".")]))
        s.setblocking(False)
        self.s = s

    def schliessen(self):
        if self.s:
            if self.status == "ok" and self.modus == "tunnel":
                try:
                    self._senden(kopf(DISC_REQ, bytes([self.kanal, 0]) + _hpaI(self.eigene, self.lp)))
                except OSError:
                    pass
            try:
                self.s.close()
            except OSError:
                pass
        self.s = None
        self.status = "aus"
        self.queue = []
        self.pending = None

    def _senden(self, daten, ziel=None):
        self.s.sendto(daten, ziel or (self.ip, self.port))

    def _fehler(self, text, jetzt, pause=12000):
        self.text = text
        try:
            if self.s:
                self.s.close()
        except OSError:
            pass
        self.s = None
        self.status = "fehler"
        self.pending = None
        self.neu_bis = time.ticks_add(jetzt, pause)

    # ---------- Telegramme senden ----------
    def senden(self, ga, apci, daten):
        """In die Warteschlange; True, wenn sie angenommen wurde."""
        if self.status != "ok" or len(self.queue) >= 8:
            return False
        self.queue.append(emi_bauen(ga, apci, daten, 0x11 if self.modus == "tunnel" else 0x29,
                                    0 if self.modus == "tunnel" else 0xFFFA))
        return True

    def _naechstes(self, jetzt):
        if self.pending or not self.queue:
            return
        emi = self.queue.pop(0)
        if self.modus == "routing":
            self._senden(kopf(ROUTING_IND, emi), (MCAST, PORT))
            return
        paket = kopf(TUNNEL_REQ, bytes([4, self.kanal, self.seq_aus, 0]) + emi)
        self.pending = [paket, jetzt, 0]
        self._senden(paket)

    # ---------- Hauptschleife ----------
    def tick(self, jetzt):
        """Gibt eine Liste neuer Telegramme (ga, apci, daten) zurueck."""
        neu = []
        if not self.ip and self.modus == "tunnel":
            self.status, self.text = "aus", "keine Router-IP"
            return neu
        try:
            if self.status in ("aus", "fehler"):
                if self.status == "fehler" and time.ticks_diff(jetzt, self.neu_bis) < 0:
                    return neu
                self.eigene = eigene_ip()
                if self.eigene == "0.0.0.0" and self.modus == "tunnel":
                    self.text = "kein WLAN"
                    self.status = "fehler"
                    self.neu_bis = time.ticks_add(jetzt, 3000)
                    return neu
                self._oeffnen()
                self.t = jetzt
                self.versuch = 0
                if self.modus == "routing":
                    self.status, self.text, self.t_rx = "ok", "Routing", jetzt
                else:
                    self.status, self.text = "verbinde", "verbinde ..."
                    h = _hpaI(self.eigene, self.lp)
                    self._senden(kopf(CONNECT_REQ, h + h + b"\x04\x04\x02\x00"))
                return neu
            for _ in range(8):
                try:
                    d, adr = self.s.recvfrom(600)
                except OSError:
                    break
                if d:
                    r = self._verarbeiten(d, jetzt)
                    if r:
                        neu.append(r)
                if self.s is None:
                    return neu
            if self.status == "verbinde":
                if time.ticks_diff(jetzt, self.t) > 1500 * (self.versuch + 1) and self.versuch < 3:
                    self.versuch += 1                                      # erstes Paket geht oft im ARP verloren
                    h = _hpaI(self.eigene, self.lp)
                    self._senden(kopf(CONNECT_REQ, h + h + b"\x04\x04\x02\x00"))
                if time.ticks_diff(jetzt, self.t) > 6500:
                    self._fehler("Router antwortet nicht", jetzt)
            elif self.status == "ok" and self.modus == "tunnel":
                if self.pending and time.ticks_diff(jetzt, self.pending[1]) > 1000:
                    if self.pending[2] < 1:
                        self.pending[1], self.pending[2] = jetzt, 1
                        self._senden(self.pending[0])                    # einmal wiederholen
                    else:
                        self.pending = None
                        self.text = "Senden: keine Quittung"
                        self.sendfehler = "Keine Quittung"
                if time.ticks_diff(jetzt, self.t_hb) > 55000:
                    self.t_hb = jetzt
                    self.hb_offen += 1
                    if self.hb_offen > 3:
                        self._fehler("Verbindung weg", jetzt, 3000)
                        return neu
                    self._senden(kopf(STATE_REQ, bytes([self.kanal, 0]) + _hpaI(self.eigene, self.lp)))
                self._naechstes(jetzt)
            elif self.status == "ok":
                self._naechstes(jetzt)
        except OSError as e:
            self._fehler("Netz: %s" % (e.args[0] if e.args else "?"), jetzt, 5000)
        return neu

    def _verarbeiten(self, d, jetzt):
        if len(d) < 6 or d[0] != 6:
            return None
        typ = (d[2] << 8) | d[3]
        body = d[6:]
        if typ == ROUTING_IND:
            return emi_lesen(body)
        if typ == CONNECT_RES and self.status == "verbinde":
            if len(body) >= 2 and body[1] == 0:
                self.kanal = body[0]
                self.status, self.text = "ok", "verbunden"
                self.seq_aus = self.seq_ein = 0
                self.t_hb = self.t_rx = jetzt
                self.hb_offen = 0
            else:
                code = body[1] if len(body) > 1 else 0
                self._fehler(FEHLER.get(code, "Fehler %02x" % code), jetzt, 15000)
        elif typ == TUNNEL_REQ and self.status == "ok":
            if len(body) < 5 or body[1] != self.kanal:
                return None
            seq = body[2]
            self._senden(kopf(TUNNEL_ACK, bytes([4, self.kanal, seq, 0])))
            if seq == self.seq_ein:
                self.seq_ein = (seq + 1) & 255
                return emi_lesen(body[4:])
        elif typ == TUNNEL_ACK and self.pending and len(body) >= 4 and body[2] == self.seq_aus:
            if body[3] != 0:
                self.text = "Router: Fehler %02x" % body[3]
                self.sendfehler = "Router-Fehler"
            self.seq_aus = (self.seq_aus + 1) & 255
            self.pending = None
        elif typ == STATE_RES and len(body) >= 2:
            if body[1] == 0:
                self.hb_offen = 0
            else:
                self._fehler("Verbindung weg", jetzt, 3000)
        elif typ == DISC_REQ and self.status == "ok":
            try:
                self._senden(kopf(DISC_RES, bytes([self.kanal, 0])))
            except OSError:
                pass
            self._fehler("Router trennte", jetzt, 3000)
        return None


class Suche:
    """Sucht KNX-IP-Router im Netz (Multicast-Anfrage, Antworten kommen direkt)."""

    def __init__(self):
        self.gefunden = []           # [(ip, name)]
        self.s = None
        self.seit = 0
        self.fertig = False
        self.ip = ""
        self.naechste = 1            # naechste Adresse fuer die Einzelabfrage (Unicast)
        self.runde = 0               # Durchlauf der Einzelabfrage (2 Durchlaeufe)
        self.t_burst = 0

    def start(self, jetzt):
        self.gefunden, self.fertig, self.seit = [], False, jetzt
        self.naechste, self.runde, self.t_burst = 1, 0, 0
        try:
            self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.s.bind(("0.0.0.0", 3673))
            self.s.setblocking(False)
            ip = self.ip = eigene_ip()
            try:
                self.s.sendto(kopf(SEARCH_REQ, _hpaI(ip, 3673)), (MCAST, PORT))
            except OSError:
                pass                                 # Multicast geht nicht: nur Einzelabfragen
        except OSError:
            self.stop()
            self.fertig = True

    def stop(self):
        if self.s:
            try:
                self.s.close()
            except OSError:
                pass
        self.s = None

    def tick(self, jetzt):
        if self.s is None:
            return
        for _ in range(6):
            try:
                d, adr = self.s.recvfrom(600)
            except OSError:
                break
            if len(d) > 14 and ((d[2] << 8) | d[3]) == SEARCH_RES:
                ip = ".".join(["%d" % x for x in d[8:12]])
                if ip == "0.0.0.0":
                    ip = adr[0]
                name = ""
                if len(d) >= 14 + 54 and d[14 + 1] == 1:
                    name = bytes(d[14 + 24:14 + 54]).split(b"\x00")[0].decode("ascii", "ignore")
                if ip not in [g[0] for g in self.gefunden]:
                    self.gefunden.append((ip, name))
        # Viele Router/WLAN-Chips verschlucken Multicast: jede Adresse im /24 einzeln fragen.
        # Nur kleine Bloecke mit Pause: der ARP-Speicher des Pico ist klein, bei grossen Schueben gehen Pakete verloren.
        if not self.gefunden and self.ip and time.ticks_diff(jetzt, self.seit) > 600 \
                and time.ticks_diff(jetzt, self.t_burst) >= 30 and self.runde < 2:
            self.t_burst = jetzt
            pre = self.ip.rsplit(".", 1)[0]
            paket = kopf(SEARCH_REQ, _hpaI(self.ip, 3673))
            for _ in range(6):
                if self.naechste > 254:
                    self.naechste, self.runde = 1, self.runde + 1
                    break
                if "%s.%d" % (pre, self.naechste) != self.ip:
                    try:
                        self.s.sendto(paket, ("%s.%d" % (pre, self.naechste), PORT))
                    except OSError:
                        pass
                self.naechste += 1
        if time.ticks_diff(jetzt, self.seit) > (14000 if not self.gefunden else 3500):
            self.stop()
            self.fertig = True


async def diagnose(ip, zeilen, port=PORT):
    """Prueft ein Geraet: offene Ports, Weboberflaeche (Server/Titel), KNXnet/IP-Antwort, Tunnel-Verbindung.
    Schreibt Ergebnis-Zeilen laufend in die Liste zeilen."""
    import asyncio
    import lansuche
    zeilen.append("Pruefe " + ip)
    offen = await lansuche.anklopfen([ip], (80, 443, 3671, 8080, 8443, 1900, 5900, 502), ms=900)
    ports = sorted(offen.get(ip, ()))
    zeilen.append("Erreichbar: " + ("ja" if ip in offen else "NEIN (aus/Firewall)"))
    zeilen.append("Offene Ports: " + (",".join(str(p) for p in ports) or "keine"))
    for p in (80, 8080):
        if p in ports:
            try:
                r, w = await asyncio.wait_for(asyncio.open_connection(ip, p), 3)
                w.write(b"GET / HTTP/1.0\r\nHost: x\r\n\r\n")
                await w.drain()
                d = await asyncio.wait_for(r.read(700), 3)
                w.close()
                t = d.decode("utf-8", "ignore")
                for z in t.split("\r\n"):
                    if z.lower().startswith("server:"):
                        zeilen.append("Web " + z[:40])
                i = t.lower().find("<title>")
                if i >= 0:
                    zeilen.append("Titel: " + t[i + 7:i + 40].split("<")[0])
            except Exception as e:
                zeilen.append("Web %d: %s" % (p, type(e).__name__))
            break
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("0.0.0.0", 3674))
        s.setblocking(False)
        eig = eigene_ip()
        s.sendto(kopf(SEARCH_REQ, _hpaI(eig, 3674)), (ip, port))
        antw = None
        for _ in range(30):
            await asyncio.sleep_ms(50)
            try:
                antw = s.recvfrom(512)[0]
                break
            except OSError:
                pass
        if antw and len(antw) > 60 and antw[2:4] == b"\x02\x02":
            name = antw[6 + 8 + 24:6 + 8 + 54].split(b"\x00")[0].decode("utf-8", "ignore")
            zeilen.append("KNXnet/IP: JA, Name " + name)
        elif antw:
            zeilen.append("UDP 3671: Antwort %s" % antw[:8].hex())
        else:
            zeilen.append("KNXnet/IP: keine Antwort")
        h = _hpaI(eig, 3674)
        s.sendto(kopf(CONNECT_REQ, h + h + b"\x04\x04\x02\x00"), (ip, port))
        antw = None
        for _ in range(30):
            await asyncio.sleep_ms(50)
            try:
                antw = s.recvfrom(512)[0]
                break
            except OSError:
                pass
        if antw and len(antw) >= 8 and antw[2:4] == b"\x02\x06":
            st = antw[7]
            zeilen.append({0: "Tunnel: OK", 0x24: "Tunnel: kein freier Platz", 0x22: "Tunnel: nicht unterstuetzt",
                           0x23: "Tunnel: Verbindungstyp nein"}.get(st, "Tunnel: Fehler %02x" % st))
            if st == 0:
                s.sendto(kopf(DISC_REQ, bytes([antw[6], 0]) + h), (ip, port))
        else:
            zeilen.append("Tunnel: keine Antwort")
    finally:
        s.close()
    zeilen.append("Fertig")
