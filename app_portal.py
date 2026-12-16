# Portal-Login: fuer WLANs ohne Passwort, bei denen man auf einer Webseite einen Code eingeben muss
# (Hotel, Schule, Campingplatz ...). Der Pico verbindet sich, sucht die Anmeldeseite, liest das
# Formular, fragt dich den Code ab und schickt ihn ab. Funktioniert bei einfachen Formularen;
# Seiten, die zwingend JavaScript brauchen, gehen so nicht.
import time
import asyncio
import network
import ui
from app_basis import App, Liste, Texteingabe
from app_pico import PicoName

PRUEFUNG = ("connectivitycheck.gstatic.com", 80, "/generate_204")   # liefert im freien Netz "204"
MENUE = ("Anmelden", "WLAN waehlen")
TEXTFELDER = ("text", "password", "tel", "number", "email", "")
ZUSTIMMEN = ("agree", "accept", "terms", "tos", "agb", "condition", "zustimm", "legal")


# ---------- kleine Helfer (ohne Netzwerk, einzeln testbar) ----------
def url_teilen(url):
    """'http://host:81/pfad?x=1' -> (https?, host, port, '/pfad?x=1')"""
    ssl = url.startswith("https://")
    rest = url.split("://", 1)[1] if "://" in url else url
    host, _, pfad = rest.partition("/")
    host, _, port = host.partition(":")
    return ssl, host, int(port) if port else (443 if ssl else 80), "/" + pfad


def url_zu(basis, ref):
    ref = ref.strip()
    if ref.startswith("http://") or ref.startswith("https://"):
        return ref
    ssl, host, port, pfad = url_teilen(basis)
    start = ("https://" if ssl else "http://") + host + ("" if port in (80, 443) else ":%d" % port)
    if ref.startswith("//"):
        return ("https:" if ssl else "http:") + ref
    if ref.startswith("/"):
        return start + ref
    return start + pfad.rpartition("/")[0] + "/" + ref


def attr(tag, name):
    low = tag.lower()
    i = 0
    while True:
        i = low.find(name + "=", i)
        if i < 0:
            return ""
        if low[i - 1] in " \t\r\n\"'":
            break
        i += 1
    i += len(name) + 1
    if i >= len(tag):
        return ""
    if tag[i] in "\"'":
        j = tag.find(tag[i], i + 1)
        return tag[i + 1:j if j > 0 else len(tag)]
    j = i
    while j < len(tag) and tag[j] not in " \t\r\n>":
        j += 1
    return tag[i:j]


def tags(text, name):
    """Alle oeffnenden Tags <name ...> als Text."""
    low, out, i = text.lower(), [], 0
    while True:
        i = low.find("<" + name, i)
        if i < 0:
            return out
        j = low.find(">", i)
        if j < 0:
            return out
        out.append(text[i:j + 1])
        i = j + 1


def formular(html):
    """-> None oder {'aktion', 'methode', 'felder': [(name, wert)], 'eingaben': [name, ...], 'titel'}"""
    low = html.lower()
    i = low.find("<form")
    if i < 0:
        return None
    j = low.find(">", i)
    kopf = html[i:j + 1]
    ende = low.find("</form", j)
    inner = html[j + 1:ende if ende > 0 else len(html)]
    felder, eingaben, gesendet = [], [], False
    for t in tags(inner, "input"):
        n, typ, w = attr(t, "name"), attr(t, "type").lower(), attr(t, "value")
        if typ in ("submit", "button", "image"):
            if n and not gesendet:
                felder.append((n, w))
                gesendet = True
        elif typ == "checkbox" or typ == "radio":
            if n:
                felder.append((n, w or "on"))
        elif n and typ in ("hidden",):
            felder.append((n, w))
        elif n and typ in TEXTFELDER:
            eingaben.append(n)
            felder.append((n, w))
    for t in tags(inner, "button"):
        n = attr(t, "name")
        if n and not gesendet:
            felder.append((n, attr(t, "value")))
            gesendet = True
    return {"aktion": attr(kopf, "action"), "methode": (attr(kopf, "method") or "get").lower(),
            "felder": felder, "eingaben": eingaben[:2], "titel": titel(html)}


def titel(html):
    low = html.lower()
    i = low.find("<title")
    if i < 0:
        return ""
    j, k = low.find(">", i), low.find("</title", i)
    return " ".join(html[j + 1:k].split())[:40] if 0 < j < k else ""


def meta_weiter(html):
    """URL aus <meta http-equiv=refresh content='0;url=...'> oder ''"""
    for t in tags(html, "meta"):
        if attr(t, "http-equiv").lower() == "refresh":
            c = attr(t, "content")
            k = c.lower().find("url=")
            if k >= 0:
                return c[k + 4:].strip("'\" ")
    return ""


def kodieren(s):
    return "".join([chr(b) if (48 <= b <= 57 or 65 <= b <= 90 or 97 <= b <= 122 or b in b"-_.~") else
                    "+" if b == 32 else "%%%02X" % b for b in s.encode()])


def text_aus(html, n=60):
    """Sichtbarer Text der Seite (grob), zur Fehleranzeige."""
    low, out, i = html.lower(), "", 0
    for blk in ("script", "style"):
        while True:
            a = low.find("<" + blk)
            b = low.find("</" + blk, a)
            if a < 0 or b < 0:
                break
            html, low = html[:a] + html[b + len(blk) + 3:], low[:a] + low[b + len(blk) + 3:]
    ein = True
    for c in html:
        if c == "<":
            ein = False
        elif c == ">":
            ein, out = True, out + " "
        elif ein:
            out += c
        if len(out) > 400:
            break
    return " ".join(out.split())[:n]


class Portal(App):
    name = "Portal-Login"
    icon = ui.IC_PORTAL
    takt = 200

    def __init__(self):
        self.zustand = "menue"
        self.menue = Liste()
        self.w = None
        self.text = None
        self.form = None
        self.url = ""
        self.werte = []
        self.cookies = {}
        self.ergebnis = ""
        self.task = None
        self.seit = 0

    def start(self):
        self.__init__()

    def stop(self):
        if self.task:
            self.task.cancel()
            self.task = None

    # ---------- Netzwerk ----------
    def _verbunden(self):
        try:
            sta = network.WLAN(network.STA_IF)
            return sta.active() and sta.isconnected()
        except OSError:
            return False

    async def _http(self, methode, url, body=""):
        ssl, host, port, pfad = url_teilen(url)
        r, w = await asyncio.open_connection(host, port, ssl=ssl) if ssl else await asyncio.open_connection(host, port)
        try:
            kopf = ("%s %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: Mozilla/5.0 (Linux; Android 13)\r\n"
                    "Accept: */*\r\n") % (methode, pfad, host)
            if self.cookies:
                kopf += "Cookie: " + "; ".join([k + "=" + v for k, v in self.cookies.items()]) + "\r\n"
            if methode == "POST":
                kopf += "Content-Type: application/x-www-form-urlencoded\r\nContent-Length: %d\r\n" % len(body)
            w.write((kopf + "\r\n" + (body if methode == "POST" else "")).encode())
            await w.drain()
            roh = b""
            while len(roh) < 12000:
                blk = await r.read(512)
                if not blk:
                    break
                roh += blk
        finally:
            w.close()
        kopfb, _, koerper = roh.partition(b"\r\n\r\n")
        zeilen = _dec(kopfb).split("\r\n")
        status = int(zeilen[0].split(" ")[1])
        loc = ""
        for z in zeilen[1:]:
            low = z.lower()
            if low.startswith("location:"):
                loc = z[9:].strip()
            elif low.startswith("set-cookie:"):
                k, _, v = z[11:].strip().partition(";")[0].partition("=")
                self.cookies[k.strip()] = v
        if b"chunked" in kopfb.lower():
            frei, rest = b"", koerper
            while rest:
                zl, _, rest = rest.partition(b"\r\n")
                try:
                    n = int(zl.split(b";")[0] or b"0", 16)
                except ValueError:
                    break
                if not n:
                    break
                frei, rest = frei + rest[:n], rest[n + 2:]
            koerper = frei
        return status, loc, _dec(koerper)

    async def _laden(self, methode, url, body=""):
        """Folgt Weiterleitungen. -> (status, endgueltige URL, HTML)"""
        for _ in range(6):
            status, loc, html = await asyncio.wait_for(self._http(methode, url, body), 10)
            ziel = loc if status in (301, 302, 303, 307, 308) else (meta_weiter(html) if status == 200 else "")
            if not ziel:
                return status, url, html
            url = url_zu(url, ziel)
            if status in (301, 302, 303) or ziel == meta_weiter(html):
                methode, body = "GET", ""
        return status, url, html

    async def _online(self):
        s, _, _ = await asyncio.wait_for(self._http("GET", "http://%s:%d%s" % PRUEFUNG), 8)
        return s == 204

    async def _suchen(self):
        try:
            if await self._online():
                self.zustand = "online"
                return
            status, url, html = await self._laden("GET", "http://%s:%d%s" % PRUEFUNG)
            self.url, self.form = url, formular(html)
            if not self.form:
                self.ergebnis = ("Kein Formular: " + (titel(html) or text_aus(html, 30)))[:60]
                self.zustand = "fehler"
            elif self.form["eingaben"]:
                self.werte = []
                self._frage()
            else:
                self.zustand = "akzept"
        except Exception:
            self.ergebnis = "Keine Antwort"
            self.zustand = "fehler"

    def _frage(self):
        n = len(self.werte)
        self.text = Texteingabe("Code" if n == 0 else "Passwort", "", 30, True)
        self.zustand = "code"

    async def _senden(self):
        try:
            felder = []
            eing = dict(zip(self.form["eingaben"], self.werte))
            for n, w in self.form["felder"]:
                felder.append((n, eing.get(n, w)))
            daten = "&".join([kodieren(n) + "=" + kodieren(w) for n, w in felder])
            ziel = url_zu(self.url, self.form["aktion"]) if self.form["aktion"] else self.url
            if self.form["methode"] == "post":
                status, url, html = await self._laden("POST", ziel, daten)
            else:
                status, url, html = await self._laden("GET", ziel + ("&" if "?" in ziel else "?") + daten)
            if await self._online():
                self.zustand = "online"
            else:
                self.ergebnis = (titel(html) + " " + text_aus(html, 40)).strip()[:60] or "Nicht angenommen"
                self.zustand = "fehler"
        except Exception:
            self.ergebnis = "Keine Antwort"
            self.zustand = "fehler"

    def _los(self, coro):
        self.zustand, self.seit = "arbeit", time.ticks_ms()
        self.task = asyncio.create_task(coro)

    def _wlan(self, auto):
        self.w = PicoName()
        self.w.start()
        if auto and self.w.cfg["wlan"] and self.w.zustand != "status":
            self.w._suchen("auto")
        self.zustand = "wlan"

    # ---------- Bedienung ----------
    def dreh(self, r):
        z = self.zustand
        if z == "menue":
            self.menue.dreh(r, len(MENUE))
        elif z == "wlan":
            self.w.dreh(r)
        elif z == "code":
            self.text.dreh(r)

    def klick(self):
        z = self.zustand
        if z == "menue":
            if self.menue.i == 0:
                if self._verbunden():
                    self._los(self._suchen())
                else:
                    self._wlan(True)
            else:
                self._wlan(False)
        elif z == "wlan":
            self.w.klick()
        elif z == "code":
            if self.text.klick():
                self.werte.append(self.text.text.strip())
                if len(self.werte) < len(self.form["eingaben"]):
                    self._frage()
                else:
                    self._los(self._senden())
        elif z == "akzept":
            self.werte = []
            self._los(self._senden())
        elif z in ("fehler", "online"):
            self.zustand = "menue"

    def lang(self):
        z = self.zustand
        if z == "menue":
            return False
        if z == "wlan":
            if not self.w.lang():
                self.zustand = "menue"
        elif z == "arbeit":
            self.stop()
            self.zustand = "menue"
        else:
            self.zustand = "menue"
        return True

    def tick(self, jetzt):
        if self.zustand == "wlan":
            self.w.tick(jetzt)
            if self.w.zustand == "status":
                self._los(self._suchen())

    # ---------- Anzeige ----------
    def bild(self, o, jetzt, frame):
        z = self.zustand
        if z == "wlan":
            self.w.bild(o, jetzt, frame)
            return
        if z == "code":
            self.text.bild(o)
            ui.zurueck(o, "Wahl")
            return
        a = "OK"
        if z == "menue":
            ui.titel(o, "Portal-Login")
            self.menue.zeichnen(o, list(MENUE))
        elif z == "arbeit":
            ui.titel(o, "Portal-Login")
            ui.mitte(o, "Bitte warten" + "." * ((frame // 3) % 4), 28)
            a = ""
        elif z == "online":
            ui.titel(o, "Online")
            ui.mitte(o, "Internet frei", 24)
        elif z == "akzept":
            ui.titel(o, "Portal")
            ui.mitte(o, (self.form["titel"] or "Nutzung bestaetigen")[:16], 20)
            ui.mitte(o, "Klick = zustimmen", 36)
        else:
            ui.titel(o, "Fehler")
            t = self.ergebnis
            for k in range(3):
                o.text(t[k * 16:(k + 1) * 16], 0, 14 + k * 10)
        ui.zurueck(o, a)


def _dec(b):
    try:
        return b.decode()
    except UnicodeError:
        return "".join([chr(c) if c < 128 else "?" for c in b])


APP = Portal