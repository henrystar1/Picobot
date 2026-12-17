# Smart Home (KNX): schaltet Lampen & Co. ueber einen KNX-IP-Router, wie die Fernbedienungen bei Infrarot.
# "Lesen": zeigt die Telegramme vom Bus. Schalte z. B. das Licht an der Wand, tippe das Telegramm an und gib ihm
# einen Namen - schon kann PicoBot (und das iPad ueber die Web-Steuerung) das Licht schalten.
import asyncio
import time
import netz
import ui
from app_basis import App, Liste, Texteingabe, sauber
from wlanhilfe import WlanTor

MAX_GERAETE = 24
MAX_MON = 12
MODI = ("tunnel", "routing")
AKT_SW = ("Umschalten", "An", "Aus", "Status lesen", "Sende-Adresse", "Umbenennen", "Loeschen")
AKT_PCT = ("0%", "25%", "50%", "75%", "100%", "Status lesen", "Sende-Adresse", "Umbenennen", "Loeschen")
AKT_WERT = ("Status lesen", "Sende-Adresse", "Umbenennen", "Loeschen")
EINST = ("Router", "Router suchen", "IP eingeben", "Modus", "Geraete", "Neu verbinden")


class SmartHome(App):
    name = "Smart Home"
    icon = ui.IC_HAUS
    im_web = True

    def __init__(self):
        self.cfg = None
        self.kx = None
        self.suche = None
        self.diag = []
        self.diag_task = None
        self.stand = {}
        self.mon = []
        self.offen = False
        self.web_aktiv = False
        self.zustand = "liste"
        self.liste = Liste()
        self.unter = Liste()
        self.text = None
        self.tor = WlanTor()
        self.gi = 0                   # gewaehltes Geraet
        self.merke = None             # Telegramm, das gerade benannt wird
        self.meld = ""
        self.meld_bis = 0

    # ---------- Daten ----------
    def _cfg(self):
        if self.cfg is None:
            self.cfg = self.laden({"ip": "", "modus": "tunnel", "g": []})
        return self.cfg

    def _speichern(self):
        self.speichern(self.cfg)

    def _melde(self, t):
        self.meld, self.meld_bis = t, time.ticks_add(time.ticks_ms(), 1800)

    def _geraet(self, ga):
        for i, g in enumerate(self._cfg()["g"]):
            if g["a"] == ga:
                return i
        return None

    def _stand_text(self, g):
        import knxnet
        raw = self.stand.get(knxnet.ga_lesen(g["a"]))
        if raw is None:
            return "?"
        if g["t"] == "sw":
            on = raw == 1 if isinstance(raw, int) else raw[0] != 0
            return "AN" if on else "AUS"
        if g["t"] == "pct" and not isinstance(raw, int):
            return "%d%%" % ((raw[0] * 100 + 127) // 255)
        return knxnet.wert_text(raw)

    def _ein(self, g):
        """True/False fuer Schalter, None wenn unbekannt."""
        import knxnet
        raw = self.stand.get(knxnet.ga_lesen(g["a"]))
        if raw is None:
            return None
        return raw == 1 if isinstance(raw, int) else raw[0] != 0

    # ---------- Verbindung ----------
    def _wlan_da(self):
        return netz.N.verbunden()

    def _kx_pruefen(self):
        import knxnet
        c = self._cfg()
        if self.kx is None or self.kx.ip != c["ip"] or self.kx.modus != c["modus"]:
            if self.kx:
                self.kx.schliessen()
            self.kx = knxnet.Knx(c["ip"], c["modus"])
        return self.kx

    def _dienst(self, jetzt):
        if self.suche:
            self.suche.tick(jetzt)
        if not self._wlan_da():
            return
        for t in self._kx_pruefen().tick(jetzt):
            self._telegramm(t, jetzt)

    def _telegramm(self, t, jetzt):
        ga, apci, daten = t
        if apci in (1, 2):
            self.stand[ga] = daten
        if apci == 0:
            return
        for e in self.mon:
            if e[0] == ga:
                self.mon.remove(e)
                break
        self.mon.insert(0, [ga, apci, daten, jetzt])
        del self.mon[MAX_MON:]

    def _senden(self, g, wert):
        """wert: 'umschalten', 'an', 'aus' oder Prozent als Zahl."""
        import knxnet
        ga = knxnet.ga_lesen(g["a"])
        sga = knxnet.ga_lesen(g.get("s") or "") or ga      # Sende-Adresse, sonst dieselbe wie zum Lesen
        if ga is None or not self.kx or self.kx.status != "ok":
            return False
        if g["t"] == "sw":
            if wert == "umschalten":
                wert = "aus" if self._ein(g) else "an"
            daten = 1 if wert == "an" else 0
        elif g["t"] == "pct" and isinstance(wert, int):
            daten = bytes([max(0, min(255, (wert * 255 + 50) // 100))])
        else:
            return False
        if not self.kx.senden(sga, knxnet.SCHREIBEN, daten):
            return False
        if sga == ga:                      # nur bei gleicher Adresse den Stand sofort merken
            self.stand[ga] = daten
        else:                              # sonst beim Status nachfragen (kommt vom Aktor zurueck)
            self.kx.senden(ga, knxnet.LESEN, 0)
        return True

    def _lesen_anfrage(self, g):
        import knxnet
        ga = knxnet.ga_lesen(g["a"])
        return bool(self.kx and ga is not None and self.kx.senden(ga, knxnet.LESEN, 0))

    def _neu_speichern(self, ga, name, typ):
        c = self._cfg()
        if len(c["g"]) >= MAX_GERAETE:
            return False
        c["g"].append({"n": sauber(name) or ga, "a": ga, "t": typ})
        self._speichern()
        return True

    def _typ_raten(self, daten):
        return "sw" if isinstance(daten, int) else "pct" if len(daten) == 1 else "wert"

    # ---------- App ----------
    def start(self):
        self._cfg()
        self.offen = True
        self.zustand = "liste"
        self.liste.i = 0
        if not self._wlan_da():
            self.tor.starten()
            self.zustand = "wlan"

    def stop(self):
        self.offen = False
        self.web_aktiv = False
        if self.kx:
            self.kx.schliessen()
            self.kx = None
        if self.suche:
            self.suche.stop()
            self.suche = None
        self.tor.w = None

    def tick(self, jetzt):
        if self.zustand == "wlan" and self.tor.tick(jetzt):
            self.zustand = "liste"
        if self.offen or self.web_aktiv:
            self._dienst(jetzt)
            if self.kx and self.kx.sendfehler:
                self._melde(self.kx.sendfehler)
                self.kx.sendfehler = ""
            if self.zustand == "suche" and self.suche and self.suche.fertig and not self.suche.gefunden:
                self.suche = None
                self.zustand = "einst"
                self._melde("Nichts gefunden")

    # ---------- Bedienung ----------
    def _eintraege(self):
        return [("g", i) for i in range(len(self._cfg()["g"]))] + [("lesen", 0), ("einst", 0)]

    def _akt(self, g):
        return AKT_SW if g["t"] == "sw" else AKT_PCT if g["t"] == "pct" else AKT_WERT

    def dreh(self, r):
        z = self.zustand
        if z == "liste":
            self.liste.dreh(r, len(self._eintraege()))
        elif z == "geraet":
            self.unter.dreh(r, len(self._akt(self._cfg()["g"][self.gi])))
        elif z == "monitor":
            self.liste.dreh(r, max(1, len(self.mon)))
        elif z == "einst":
            self.liste.dreh(r, len(EINST))
        elif z == "verwalten":
            self.liste.dreh(r, max(1, len(self._cfg()["g"])))
        elif z == "suche":
            self.liste.dreh(r, max(1, len(self.suche.gefunden) if self.suche else 1))
        elif z == "wlan":
            self.tor.dreh(r)
        elif z in ("name", "ip", "umbenennen", "sendega"):
            self.text.dreh(r)

    def klick(self):
        z = self.zustand
        c = self._cfg()
        if z == "liste":
            art, i = self._eintraege()[self.liste.i]
            if art == "g":
                self.gi = i
                g = c["g"][i]
                if g["t"] == "sw":
                    self._melde("Gesendet" if self._senden(g, "umschalten") else "Nicht verbunden")
                else:
                    self.zustand, self.unter.i = "geraet", 0
            elif art == "lesen":
                self.zustand, self.liste.i = "monitor", 0
            else:
                self.zustand, self.liste.i = "einst", 0
        elif z == "geraet":
            self._aktion(c["g"][self.gi], self._akt(c["g"][self.gi])[self.unter.i])
        elif z == "monitor":
            if self.mon:
                ga, apci, daten, _ = self.mon[min(self.liste.i, len(self.mon) - 1)]
                import knxnet
                gt = knxnet.ga_text(ga)
                k = self._geraet(gt)
                if k is not None:
                    self.gi, self.zustand, self.unter.i = k, "geraet", 0
                else:
                    self.merke = (gt, self._typ_raten(daten))
                    self.text, self.zustand = Texteingabe("Name (z.B. Licht)", "", 14), "name"
        elif z == "name":
            if self.text.klick():
                ok = self._neu_speichern(self.merke[0], self.text.text, self.merke[1])
                self._melde("Gespeichert" if ok else "Liste voll")
                self.zustand = "monitor"
        elif z == "umbenennen":
            if self.text.klick():
                c["g"][self.gi]["n"] = sauber(self.text.text) or c["g"][self.gi]["n"]
                self._speichern()
                self.zustand = "geraet"
        elif z == "einst":
            i = self.liste.i
            if i == 1:
                self._suche_starten()
            elif i == 2:
                self.text, self.zustand = Texteingabe("Router-IP", c["ip"], 15), "ip"
            elif i == 3:
                c["modus"] = MODI[(MODI.index(c["modus"]) + 1) % 2]
                self._speichern()
            elif i == 4:
                self.zustand, self.liste.i = "verwalten", 0
            elif i == 5 and self.kx:
                self.kx.schliessen()
                self.kx = None
                self._melde("Verbinde neu")
        elif z == "verwalten":
            if c["g"]:
                self.gi, self.zustand, self.unter.i = min(self.liste.i, len(c["g"]) - 1), "geraet", 0
        elif z == "sendega":
            if self.text.klick():
                import knxnet
                t = self.text.text.strip()
                if not t:
                    c["g"][self.gi].pop("s", None)
                elif knxnet.ga_lesen(t) is not None:
                    c["g"][self.gi]["s"] = t
                else:
                    self._melde("Ungueltig (1/2/3)")
                self._speichern()
                self.zustand = "geraet"
        elif z == "ip":
            if self.text.klick():
                c["ip"] = self.text.text.strip()
                self._speichern()
                self.zustand = "einst"
        elif z == "suche":
            if self.suche and self.suche.gefunden:
                c["ip"] = self.suche.gefunden[min(self.liste.i, len(self.suche.gefunden) - 1)][0]
                self._speichern()
                self.suche.stop()
                self.suche = None
                self.zustand = "einst"
                self._melde("IP gespeichert")
        elif z == "wlan":
            self.tor.klick()

    def _aktion(self, g, a):
        c = self._cfg()
        if a == "Umschalten":
            self._melde("Gesendet" if self._senden(g, "umschalten") else "Nicht verbunden")
        elif a in ("An", "Aus"):
            self._melde("Gesendet" if self._senden(g, a.lower()) else "Nicht verbunden")
        elif a.endswith("%"):
            self._melde("Gesendet" if self._senden(g, int(a[:-1])) else "Nicht verbunden")
        elif a == "Status lesen":
            self._melde("Angefragt" if self._lesen_anfrage(g) else "Nicht verbunden")
        elif a == "Sende-Adresse":
            self.text, self.zustand = Texteingabe("Senden an 1/2/3", g.get("s", ""), 9), "sendega"
        elif a == "Umbenennen":
            self.text, self.zustand = Texteingabe("Neuer Name", g["n"], 14), "umbenennen"
        elif a == "Loeschen":
            del c["g"][self.gi]
            self._speichern()
            self.zustand = "liste"
            self.liste.i = 0

    def _suche_starten(self):
        import knxnet
        self.suche = knxnet.Suche()
        self.suche.start(time.ticks_ms())
        self.zustand, self.liste.i = "suche", 0

    def lang(self):
        z = self.zustand
        if z == "liste":
            return False
        if z == "wlan":
            if not self.tor.lang():
                self.zustand = "liste"
            return True
        back = {"geraet": "liste", "monitor": "liste", "einst": "liste", "name": "monitor", "ip": "einst",
                "umbenennen": "geraet", "sendega": "geraet", "suche": "einst", "verwalten": "einst"}
        if z == "suche" and self.suche:
            self.suche.stop()
            self.suche = None
        self.zustand = back.get(z, "liste")
        return True

    # ---------- Anzeige ----------
    def _status(self):
        if not self._wlan_da():
            return "WLAN"
        if not self._cfg()["ip"] and self._cfg()["modus"] == "tunnel":
            return "IP?"
        s = self.kx.status if self.kx else "aus"
        return "OK" if s == "ok" else "..." if s == "verbinde" else "--"

    def _zeile(self, g):
        s = self._stand_text(g)
        n = g["n"][:15 - len(s)]
        return n + " " * (16 - len(n) - len(s)) + s

    def bild(self, o, jetzt, frame):
        z = self.zustand
        c = self._cfg()
        if z == "wlan" and self.tor.w:
            self.tor.bild(o, jetzt, frame)
            return
        if z in ("name", "ip", "umbenennen", "sendega"):
            self.text.bild(o)
            ui.zurueck(o, "Wahl")
            return
        a = "OK"
        if time.ticks_diff(self.meld_bis, jetzt) > 0:
            ui.titel(o, "Smart Home", self._status())
            ui.mitte(o, self.meld, 26)
            ui.zurueck(o)
            return
        if z == "liste":
            ui.titel(o, "Smart Home", self._status())
            texte = [self._zeile(g) for g in c["g"]] + ["+ Lesen/Lernen", "Einstellungen"]
            self.liste.zeichnen(o, texte)
            e = self._eintraege()[min(self.liste.i, len(texte) - 1)]
            a = "Schalt." if e[0] == "g" and c["g"][e[1]]["t"] == "sw" else "OK"
        elif z == "geraet":
            g = c["g"][self.gi]
            ui.titel(o, g["n"], self._stand_text(g))
            self.unter.zeichnen(o, list(self._akt(g)))
        elif z == "monitor":
            ui.titel(o, "Lesen", self._status())
            st = self._status()
            if not self.mon and st == "IP?":
                ui.mitte(o, "Erst Router-IP", 20)
                ui.mitte(o, "einstellen:", 31)
                ui.mitte(o, "Einst>IP eingeben", 42)
            elif not self.mon and st in ("--", "..."):
                ui.mitte(o, "Keine Verbindung", 20)
                ui.mitte(o, (self.kx.text if self.kx else "")[:16], 31)
            elif not self.mon:
                ui.mitte(o, "Schalte jetzt am", 20)
                ui.mitte(o, "Bus, z.B. Licht", 31)
            else:
                import knxnet
                zeilen = []
                for ga, apci, daten, t in self.mon:
                    gt = knxnet.ga_text(ga)
                    zeilen.append(("*" if self._geraet(gt) is not None else "") + gt + " " + knxnet.wert_text(daten))
                self.liste.zeichnen(o, zeilen)
            a = "Merken"
        elif z == "einst":
            ui.titel(o, "Einstellungen")
            texte = ["Router " + (c["ip"] or "?"), "Router suchen", "IP eingeben",
                     "Modus " + ("Tunnel" if c["modus"] == "tunnel" else "Routing"), "Geraete", "Neu verbinden"]
            self.liste.zeichnen(o, texte)
        elif z == "verwalten":
            ui.titel(o, "Geraete")
            self.liste.zeichnen(o, [g["n"] + " " + g["a"] for g in c["g"]] or ["(keine)"])
        elif z == "suche":
            ui.titel(o, "Router suchen")
            if self.suche and self.suche.gefunden:
                self.liste.zeichnen(o, [(n or "KNX") + " " + ip for ip, n in self.suche.gefunden])
            else:
                ui.mitte(o, "suche" + "." * ((frame // 3) % 4), 28)
        ui.zurueck(o, a)

    # ---------- Website (auch vom iPad) ----------
    def _web_an(self):
        self._cfg()
        self.web_aktiv = True

    def web_status(self):
        import knxnet
        self._web_an()
        c = self.cfg
        wlan = self._wlan_da()
        kx = self.kx.status if self.kx else "aus"
        text = ("Kein Heimnetz (Web-Steuerung im Modus Heimnetz starten)" if not wlan else
                "Router-IP eintragen" if not c["ip"] and c["modus"] == "tunnel" else
                (self.kx.text if self.kx else "") or "...")
        g = []
        for i, d in enumerate(c["g"]):
            e = self._ein(d)
            v = self.stand.get(knxnet.ga_lesen(d["a"]))
            pct = None if v is None or isinstance(v, int) else (v[0] * 100 + 127) // 255
            g.append({"i": i, "n": d["n"], "a": d["a"], "t": d["t"], "s": self._stand_text(d), "e": e, "p": pct})
        mon = []
        for ga, apci, daten, t in self.mon:
            gt = knxnet.ga_text(ga)
            k = self._geraet(gt)
            mon.append({"a": gt, "w": knxnet.wert_text(daten), "n": c["g"][k]["n"] if k is not None else "",
                        "t": self._typ_raten(daten)})
        such = None
        if self.suche:
            such = {"fertig": self.suche.fertig, "l": [[ip, n] for ip, n in self.suche.gefunden]}
        return {"info": "KNX " + ("verbunden" if kx == "ok" else text), "knx": {
            "ok": kx == "ok", "text": text, "ip": c["ip"], "modus": c["modus"], "g": g, "mon": mon, "such": such,
            "diag": self.diag}}

    def web_befehl(self, c, a):
        import knxnet
        self._web_an()
        cfg = self.cfg
        k, _, rest = a.partition("|")
        if c in ("ksend", "klesen", "kloesch", "kname") and k.isdigit() and int(k) < len(cfg["g"]):
            g = cfg["g"][int(k)]
            if c == "ksend":
                w = rest if rest in ("umschalten", "an", "aus") else int(rest) if rest.isdigit() else None
                if w is not None:
                    self._senden(g, w)
            elif c == "klesen":
                self._lesen_anfrage(g)
            elif c == "kloesch":
                del cfg["g"][int(k)]
                self._speichern()
            elif sauber(rest):
                g["n"] = sauber(rest)
                self._speichern()
        elif c == "kspeichern":
            ga, _, rest = a.partition("|")
            name, _, typ = rest.partition("|")
            if knxnet.ga_lesen(ga) is not None and self._geraet(ga) is None and typ in ("sw", "pct", "wert") and sauber(name):
                self._neu_speichern(ga, name, typ)
        elif c == "kip":
            cfg["ip"] = sauber(a, 15)
            self._speichern()
            if self.suche:
                self.suche.stop()
                self.suche = None
        elif c == "kmodus" and a in MODI:
            cfg["modus"] = a
            self._speichern()
        elif c == "ksuche":
            if self.suche:
                self.suche.stop()
            self._suche_starten_web()
        elif c == "kdiag":
            ip = sauber(a, 15) or cfg["ip"]
            if ip and (self.diag_task is None or self.diag_task.done()):
                self.diag = []
                self.diag_task = asyncio.create_task(knxnet.diagnose(ip, self.diag))
        elif c == "kneu" and self.kx:
            self.kx.schliessen()
            self.kx = None

    def _suche_starten_web(self):
        import knxnet
        self.suche = knxnet.Suche()
        self.suche.start(time.ticks_ms())


APP = SmartHome