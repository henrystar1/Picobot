# lansuche.py - Geraete im eigenen Netz finden (ohne ARP/Ping, die der Pico nicht kann):
#  1. TCP-Anklopfen: jedes Geraet im Netz antwortet auf einen geschlossenen Port mit "abgelehnt" oder "offen"
#  2. mDNS/Bonjour und SSDP/UPnP: Geraete verraten dabei ihren Namen
import gc
import select
import socket
import struct
import time

DIENSTE = ((21, "ftp"), (22, "ssh"), (23, "telnet"), (53, "dns"), (80, "http"), (139, "smb"), (443, "https"),
           (445, "smb"), (554, "rtsp"), (631, "ipp"), (1883, "mqtt"), (3389, "rdp"), (5000, "web"), (7000, "airplay"),
           (7125, "klipper"), (8000, "web"), (8008, "cast"), (8080, "web"), (8123, "homeass."), (9100, "druck"),
           (62078, "iPhone"))
SWEEP_PORTS = (80, 443, 445)
MDNS_DIENSTE = ("_services._dns-sd._udp", "_http._tcp", "_airplay._tcp", "_googlecast._tcp", "_hap._tcp", "_ipp._tcp",
                "_smb._tcp", "_device-info._tcp", "_companion-link._tcp", "_raop._tcp", "_spotify-connect._tcp")
POLLIN, POLLOUT, POLLERR, POLLHUP = 1, 4, 8, 16


def alle_ips(ip, maske="255.255.255.0"):
    """Alle Adressen des Teilnetzes (nur /24 und kleiner, groessere werden auf /24 gekuerzt)."""
    a = [int(x) for x in ip.split(".")]
    m = [int(x) for x in maske.split(".")]
    if m[:3] != [255, 255, 255]:
        m = [255, 255, 255, 0]
    start = a[3] & m[3]
    ende = start | (255 - m[3])
    return ["%d.%d.%d.%d" % (a[0], a[1], a[2], i) for i in range(start + 1, ende) if i != a[3]]


class Schwung:
    """Eine Gruppe gleichzeitiger, nicht-blockierender TCP-Verbindungen zu (ip, port)."""

    def __init__(self, ziele):
        self.p = select.poll()
        self.offen = {}          # id -> (socket, ip, port)
        self.res = []            # (ip, port, 'offen'|'zu')
        self.rest = []           # Ziele, fuer die kein Socket mehr frei war (spaeter nochmal)
        for n, (ip, port) in enumerate(ziele):
            try:
                s = socket.socket()
            except OSError:                                      # ENOMEM: alle Sockets belegt
                self.rest = list(ziele[n:])
                break
            s.setblocking(False)
            try:
                s.connect((ip, port))
            except OSError as e:
                if e.args and e.args[0] == 111:                  # sofort abgelehnt: das Geraet lebt
                    self.res.append((ip, port, "zu"))
                s2 = e.args[0] if e.args else 0
                if s2 != 115 and s2 != 11 and s2 != 119:         # nicht "Verbindung laeuft": aufgeben
                    s.close()
                    continue
            self.p.register(s, POLLOUT | POLLERR | POLLHUP)
            self.offen[id(s)] = (s, ip, port)

    def abfragen(self):
        """Neue Ergebnisse einsammeln; True, solange noch Verbindungen laufen."""
        for s, ev in self.p.poll(0):
            ent = self.offen.pop(id(s), None)
            if ent:
                self.p.unregister(s)
                s.close()
                self.res.append((ent[1], ent[2], "offen" if ev & POLLOUT and not ev & (POLLERR | POLLHUP) else "zu"))
        return bool(self.offen)

    def schliessen(self):
        for s, ip, port in self.offen.values():
            try:
                self.p.unregister(s)
            except (OSError, KeyError):
                pass
            s.close()
        self.offen = {}


async def anklopfen(ips, ports, ms=500, parallel=10, fortschritt=None):
    """Prueft alle ips auf den ports. Gibt {ip: set(offene Ports)} fuer alle lebenden Geraete zurueck
    (auch 'zu' zaehlt als lebend, mit leerer Menge). fortschritt(erledigt, gesamt, gefunden_dict) wird gemeldet."""
    import asyncio
    lebt = {}
    ziele = [(ip, p) for p in ports for ip in ips]
    gesamt = len(ziele)
    i = 0
    while ziele:
        gc.collect()
        sw = Schwung(ziele[:parallel])
        ziele = sw.rest + ziele[parallel:]                      # nicht gestartete Ziele rutschen nach
        if sw.rest and not sw.offen and not sw.res:
            await asyncio.sleep_ms(200)                          # gar kein Socket frei: kurz warten
            continue
        ende = time.ticks_add(time.ticks_ms(), ms)
        while sw.abfragen() and time.ticks_diff(ende, time.ticks_ms()) > 0:
            await asyncio.sleep_ms(25)
        sw.schliessen()
        for ip, port, art in sw.res:
            m = lebt.setdefault(ip, set())
            if art == "offen":
                m.add(port)
        i += parallel
        if fortschritt:
            fortschritt(min(gesamt, i), gesamt, lebt)
        await asyncio.sleep_ms(1)
    return lebt


async def dienste(ip, ms=900):
    """Offene Dienste eines Geraets: sortierte Liste von (port, name)."""
    import asyncio
    gefunden = []
    for i in range(0, len(DIENSTE), 11):
        teil = DIENSTE[i:i + 11]
        sw = Schwung([(ip, p) for p, n in teil])
        ende = time.ticks_add(time.ticks_ms(), ms)
        while sw.abfragen() and time.ticks_diff(ende, time.ticks_ms()) > 0:
            await asyncio.sleep_ms(25)
        sw.schliessen()
        for _, port, art in sw.res:
            if art == "offen":
                gefunden.append(port)
    namen = dict(DIENSTE)
    return [(p, namen[p]) for p in sorted(gefunden)]


# ---------- Namen: mDNS und SSDP ----------
def mdns_anfrage(name):
    teile = name.split(".") + ["local"]
    q = b"".join([bytes([len(t)]) + t.encode() for t in teile]) + b"\x00"
    return b"\x00\x00\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00" + q + b"\x00\x0c\x80\x01"     # PTR, "bitte direkt antworten"


def _dns_name(d, i):
    teile, sprung, ende = [], 0, None
    while i < len(d) and sprung < 12:
        n = d[i]
        if n == 0:
            i += 1
            break
        if n & 0xC0 == 0xC0:
            if ende is None:
                ende = i + 2
            i = ((n & 0x3F) << 8) | d[i + 1]
            sprung += 1
            continue
        teile.append(bytes(d[i + 1:i + 1 + n]).decode("utf-8", "ignore"))
        i += 1 + n
    return ".".join(teile), (ende if ende is not None else i)


def mdns_lesen(d):
    """Antwortpaket -> (hostname_mit_A_Eintrag oder None, ip oder None, instanzname oder None)."""
    try:
        an, au, zu = struct.unpack(">HHH", d[6:12])
        i = 12
        for _ in range(struct.unpack(">H", d[4:6])[0]):
            _, i = _dns_name(d, i)
            i += 4
        host = ip = inst = None
        for _ in range(an + au + zu):
            n, i = _dns_name(d, i)
            typ, _, _, ln = struct.unpack(">HHIH", d[i:i + 10])
            i += 10
            if typ == 1 and ln == 4:
                ip, host = "%d.%d.%d.%d" % tuple(d[i:i + 4]), n
            elif typ == 12:
                r, _ = _dns_name(d, i)
                if "._" in r:
                    inst = r.split("._")[0]
            i += ln
        return host, ip, inst
    except (IndexError, struct.error, ValueError):
        return None, None, None


SSDP = (b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n")


class Namen:
    """Schickt mDNS- und SSDP-Anfragen und sammelt die Antworten: ip -> {'n': Name, 'i': Info}."""

    def __init__(self):
        self.s = None
        self.liste = {}

    def start(self):
        try:
            self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.s.bind(("0.0.0.0", 5354))
            self.s.setblocking(False)
            for n in MDNS_DIENSTE:
                self.s.sendto(mdns_anfrage(n), ("224.0.0.251", 5353))
            self.s.sendto(SSDP, ("239.255.255.250", 1900))
        except OSError:
            self.stop()

    def stop(self):
        if self.s:
            try:
                self.s.close()
            except OSError:
                pass
        self.s = None

    def tick(self):
        if self.s is None:
            return
        for _ in range(10):
            try:
                d, adr = self.s.recvfrom(1200)
            except OSError:
                return
            ip = adr[0]
            e = self.liste.setdefault(ip, {"n": "", "i": ""})
            if d[:5] == b"HTTP/" or d[:8] == b"NOTIFY *":
                srv = None
                for z in d.split(b"\r\n"):
                    if z[:7].lower() == b"server:":
                        srv = z[7:].decode("ascii", "ignore").strip().split(" ")[0][:20]
                if srv and e["i"] in ("", "UPnP"):
                    e["i"] = srv
                elif not e["i"]:
                    e["i"] = "UPnP"
            else:
                host, hip, inst = mdns_lesen(d)
                if host and hip == ip and not e["n"]:
                    e["n"] = host.replace(".local", "")[:20]
                elif inst and not e["n"]:
                    e["n"] = inst[:20]