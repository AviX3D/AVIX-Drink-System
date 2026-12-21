"""Téléversement du firmware : faux bootloader Arduino (STK500v1) sur un pseudo-terminal."""
import os, pty, select, sys, threading, time, tty
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
import serial
import avix_flash as F

fails = 0
def check(c, m):
    global fails
    print(("ok  " if c else "FAIL") + "  " + m, flush=True); fails += 0 if c else 1


class FakeNano:
    """Bootloader à `baud` bauds ; ne répond qu'après une impulsion DTR et à la bonne vitesse."""
    def __init__(self, baud=57600, sig=b"\x1e\x95\x0f", banner=b"", bad_reads=0, die_at=None):
        self.master, s = pty.openpty(); tty.setraw(s); self.dev, self._s = os.ttyname(s), s
        self.baud, self.sig, self.banner, self.bad_reads, self.die_at = baud, sig, banner, bad_reads, die_at
        self.flash, self.addr, self.boot, self.line, self.resets, self.writes = bytearray(b"\xff" * 32768), 0, False, 0, 0, 0
        self.buf, self.dead = b"", False
        threading.Thread(target=self._run, daemon=True).start()

    def reset(self):
        self.resets += 1; self.buf = b""; self.boot = True
        if self.banner and self.line == 115200:
            threading.Timer(0.4, os.write, (self.master, self.banner)).start()

    def opener(self, dev, baud):
        nano = self
        if self.dead:
            raise FileNotFoundError(2, "absent")
        class S(serial.Serial):
            _d = False
            def _update_dtr_state(self):
                if self._dtr_state and not self._d: nano.reset()
                self._d = self._dtr_state
            def _update_rts_state(self): pass
            def write(self, b):
                if nano.dead: raise serial.SerialException("débranchée")
                return super().write(b)
        s = S(); s.port, s.baudrate, s.timeout = dev, baud, 0.1
        self.line = baud; s.open(); return s

    def _need(self, n):
        while len(self.buf) < n:
            r, _, _ = select.select([self.master], [], [], 0.3)
            if not r: return None
            self.buf += os.read(self.master, 4096)
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _run(self):
        while True:
            c = self._need(1)
            if c is None: continue
            if not self.boot or self.line != self.baud: self.buf = b""; continue
            ok = lambda d=b"": os.write(self.master, b"\x14" + d + b"\x10")
            if c in (b"\x30", b"\x50"): self._need(1); ok()
            elif c == b"\x51": self._need(1); ok(); self.boot = False
            elif c == b"\x75": self._need(1); ok(self.sig)
            elif c == b"\x55": a = self._need(3); self.addr = (a[0] | a[1] << 8) * 2; ok()
            elif c == b"\x64":
                h = self._need(3); n = h[0] << 8 | h[1]; d = self._need(n + 1)[:-1]
                self.writes += 1
                if self.die_at == self.writes: self.dead = True; continue
                self.flash[self.addr:self.addr + n] = d; ok()
            elif c == b"\x74":
                h = self._need(4); n = h[0] << 8 | h[1]; d = bytearray(self.flash[self.addr:self.addr + n])
                if self.bad_reads: self.bad_reads -= 1; d[3] ^= 1
                ok(bytes(d))


def err(f):
    try: f()
    except F.FlashError as e: return str(e)
    return ""

HEX = os.path.join(ROOT, "firmware", "AVIX_Drink.hex")
img = F.load_hex(HEX)
ino = open(os.path.join(ROOT, "firmware", "AVIX_Drink_V2", "AVIX_Drink_V2.ino"), encoding="utf-8").read()
check(F.image_version(img) == F.banner_version(ino[ino.index('Serial.println(F("=== AVIX'):]) != None,
      f"le .hex embarqué correspond à la version du .ino ({F.version_text(F.image_version(img))})")
check(F.banner_version("=== AVIX DRINK SYSTEM V2 - pret ===") == (2, 0) and F.banner_version("AVIX") is None, "lecture de la version")

for baud in (115200, 57600):
    n = FakeNano(baud); steps = []
    got = F.flash(n.dev, img, lambda s, f: steps.append(s), n.opener)
    check(got == baud and n.flash[:len(img)] == img and not n.boot, f"envoi à {baud} bauds, contenu exact, box relancée")
    check(list(dict.fromkeys(steps)) == ["check", "connect", "write", "verify"], "étapes dans l'ordre")
n = FakeNano(bad_reads=1); F.flash(n.dev, img, None, n.opener, check_board=False)
check(n.flash[:len(img)] == img and n.writes == 2 * len(img) // F.PAGE, "relecture fausse : tout est renvoyé")
n = FakeNano(bad_reads=99); check("échoué plusieurs fois" in err(lambda: F.flash(n.dev, img, None, n.opener, check_board=False)), "relecture toujours fausse : erreur")
n = FakeNano(sig=b"\x1e\x94\x06"); check("Rien n'a été modifié" in err(lambda: F.flash(n.dev, img, None, n.opener, check_board=False)) and not n.writes, "mauvaise puce refusée")
n = FakeNano(banner=b"AVIXWIND,3\r\n"); check("AviX Wind" in err(lambda: F.flash(n.dev, img, None, n.opener)) and not n.writes, "AviX Wind refusé")
n = FakeNano(banner=b"=== AVIX DRINK SYSTEM V2 - pret ===\r\n"); F.flash(n.dev, img, None, n.opener); check(n.flash[:len(img)] == img, "ancienne drink box acceptée")
n = FakeNano(die_at=10); check("coupée" in err(lambda: F.flash(n.dev, img, None, n.opener, check_board=False)), "débranchée en plein envoi : message clair")
n = FakeNano(baud=9600); check("ne répond pas" in err(lambda: F.flash(n.dev, img, None, n.opener, check_board=False)), "carte muette : message clair")
def busy(d, b): raise PermissionError(13, "Accès refusé")
check("autre programme" in err(lambda: F.flash("COM5", img, None, busy)), "port occupé : message clair")
good = open(HEX).read()
check(all(err(lambda t=t: F.parse_hex(t)) for t in ("", ":10", good[:4000], good.replace(":10001", ":10002", 1))), "fichier abîmé refusé")
print("ECHECS:", fails); sys.exit(fails)
