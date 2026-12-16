# Am PC ausfuehren (nicht auf dem Pico):   pip install segno   und dann   python qr_erzeugen.py
# Liest NAMEN und PASSWORT aus app_hotspot.py und schreibt qr_daten.py. Die neue Datei auf den Pico laden.
import ast
import segno

quelle = ast.parse(open("app_hotspot.py", encoding="utf-8").read())
werte = {}
for knoten in quelle.body:
    if isinstance(knoten, ast.Assign) and isinstance(knoten.targets[0], ast.Name):
        if knoten.targets[0].id in ("NAMEN", "PASSWORT"):
            werte[knoten.targets[0].id] = ast.literal_eval(knoten.value)
namen = list(werte["NAMEN"]) + ["PicoBot"]
pw = werte["PASSWORT"]


def esc(s):
    for z in (chr(92), ";", ",", ":", '"'):
        s = s.replace(z, chr(92) + z)
    return s


aus = ["# erzeugt von qr_erzeugen.py - nicht von Hand aendern", "QR = {"]
for n in namen:
    text = "WIFI:T:WPA;S:%s;P:%s;;" % (esc(n), esc(pw))
    try:
        q = segno.make(text, error="l", version=3, micro=False, boost_error=False)
    except Exception:
        print("Zu lang fuer das Display, uebersprungen:", n)
        continue
    zeilen = [int("".join(str(int(b)) for b in z), 2) for z in q.matrix]
    assert len(zeilen) == 29
    aus.append("    %r: %r," % (n, tuple(zeilen)))
aus.append("}")
open("qr_daten.py", "w", encoding="utf-8").write("\n".join(aus) + "\n")
print("qr_daten.py geschrieben,", len(namen), "Eintraege")
