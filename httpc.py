# httpc.py - winziger HTTP/HTTPS-Client (async) fuer Wetter & Co.
import json
import asyncio


async def holen(url, maxlen=6000, timeout=10):
    """GET -> (Status, Text). url: http://host[:port]/pfad oder https://..."""
    ssl = url.startswith("https://")
    rest = url.split("://", 1)[1]
    host, _, pfad = rest.partition("/")
    host, _, port = host.partition(":")
    port = int(port) if port else (443 if ssl else 80)

    async def _lauf():
        if ssl:
            r, w = await asyncio.open_connection(host, port, ssl=True)
        else:
            r, w = await asyncio.open_connection(host, port)
        try:
            w.write(("GET /%s HTTP/1.0\r\nHost: %s\r\nUser-Agent: PicoBot\r\nAccept: application/json\r\n\r\n"
                     % (pfad, host)).encode())
            await w.drain()
            roh = b""
            while len(roh) < maxlen:
                blk = await r.read(512)
                if not blk:
                    break
                roh += blk
        finally:
            w.close()
        return roh
    roh = await asyncio.wait_for(_lauf(), timeout)
    kopf, _, koerper = roh.partition(b"\r\n\r\n")
    status = int(kopf.split(b" ", 2)[1])
    if b"chunked" in kopf.lower():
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
    try:
        return status, koerper.decode()
    except UnicodeError:
        return status, "".join([chr(c) if c < 128 else "?" for c in koerper])


async def json_holen(url, **kw):
    status, text = await holen(url, **kw)
    if status != 200:
        raise OSError(status)
    return json.loads(text)


def kodieren(s):
    return "".join([chr(b) if (48 <= b <= 57 or 65 <= b <= 90 or 97 <= b <= 122 or b in b"-_.~") else "%%%02X" % b
                    for b in s.encode()])