# hochladen.py - laeuft am PC: kopiert alle PicoBot-Dateien in einem Rutsch auf den Pico (statt einzeln per Thonny).
# Einmal: pip install mpremote     Dann im Projektordner:  python hochladen.py
# Optional nur geaenderte Dateien:  python hochladen.py main.py tft.py
import glob
import subprocess
import sys

NICHT = ("qr_erzeugen.py", "test_imu.py", "hochladen.py")


def main():
    dateien = sys.argv[1:] or sorted(f for f in glob.glob("*.py") + glob.glob("*.html") if f not in NICHT)
    cmd = [sys.executable, "-m", "mpremote", "connect", "auto"]
    for f in dateien:
        cmd += ["fs", "cp", f, ":" + f, "+"]
    cmd += ["reset"]
    print("Kopiere %d Dateien ..." % len(dateien))
    sys.exit(subprocess.call(cmd))


main()
