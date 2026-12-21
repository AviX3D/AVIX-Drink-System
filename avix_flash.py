"""
AVIX Drink System — téléversement du firmware dans la box (Arduino Nano), sans Arduino IDE ni avrdude.

Parle directement au bootloader Arduino (protocole STK500v1) avec pyserial :
- 115200 bauds : bootloader récent (Optiboot) ;
- 57600 bauds : ancien bootloader (« Old Bootloader », la plupart des clones CH340).
La bonne vitesse est trouvée toute seule. Chaque page écrite est relue et comparée.
Le bootloader n'est jamais touché : un envoi interrompu se recommence sans risque.
Les réglages gardés par la box (EEPROM : sens de la pompe) sont conservés.
"""

import re
import time

import serial

BAUDS = (115200, 57600)
PAGE = 128
MAX_SIZE = 30720                       # place disponible quel que soit le bootloader (32 Ko - 2 Ko)
# ATmega328P · 328 · 328PB : même mémoire, le firmware y tourne tel quel
CHIPS = {b"\x1e\x95\x0f": "ATmega328P", b"\x1e\x95\x14": "ATmega328", b"\x1e\x95\x16": "ATmega328PB"}
# autres produits AVIX à base d'Arduino : on refuse de les écraser
OTHER_AVIX = (("AVIXWIND", "un AviX Wind"), ("AVIXLIGHTBOX", "une AviX LightBox"),
              ("AVIXBB", "une Button Box AviX"), ("BUTTON", "une Button Box AviX"),
              ("TRACKMAP", "une AviX Track Map"))

_OK_START, _OK_END = 0x14, 0x10
_EOP = b"\x20"


class FlashError(Exception):
    """Erreur expliquée en clair, affichable telle quelle."""


class _OpenError(FlashError):
    """Port absent ou occupé."""


class _Resync(Exception):
    """Réponse inattendue du bootloader : on recommence depuis le reset."""


# ── FICHIER .HEX ──────────────────────────────────────────────────────────────
def parse_hex(text):
    """Intel HEX -> image mémoire (0xFF dans les trous, complétée à la page)."""
    mem = {}
    base, ended = 0, False
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            if line[0] != ":":
                raise ValueError
            b = bytes.fromhex(line[1:])
            if len(b) < 5 or len(b) != b[0] + 5 or sum(b) & 0xFF:
                raise ValueError
        except ValueError:
            raise FlashError(f"Fichier firmware abîmé (ligne {n}). Réinstalle l'appli.") from None
        addr, kind, data = (b[1] << 8) | b[2], b[3], b[4:-1]
        if kind == 0:
            for i, v in enumerate(data):
                mem[base + addr + i] = v
        elif kind == 1:
            ended = True
            break
        elif kind == 2:
            base = ((data[0] << 8) | data[1]) << 4
        elif kind == 4:
            base = ((data[0] << 8) | data[1]) << 16
    if not mem or not ended:
        raise FlashError("Fichier firmware incomplet. Réinstalle l'appli.")
    size = max(mem) + 1
    if size > MAX_SIZE:
        raise FlashError("Firmware trop gros pour la Nano.")
    size = -(-size // PAGE) * PAGE
    return bytes(mem.get(i, 0xFF) for i in range(size))


def load_hex(path):
    try:
        with open(path, encoding="ascii") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        raise FlashError("Firmware introuvable dans l'appli. Réinstalle-la.") from None
    return parse_hex(text)


def banner_version(text):
    """« === AVIX DRINK SYSTEM V2.1 - pret === » -> (2, 1), None si la version n'est pas écrite."""
    m = re.search(r"AVIX DRINK SYSTEM V(\d+)(?:\.(\d+))?", text.upper())
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


def image_version(image):
    """Version du firmware contenu dans l'image (lue dans sa bannière)."""
    return banner_version(image.decode("latin-1"))


def version_text(v):
    return f"V{v[0]}.{v[1]}" if v else "version inconnue"


# ── PORT SÉRIE ────────────────────────────────────────────────────────────────
def _default_opener(dev, baud):
    s = serial.Serial()
    s.port, s.baudrate, s.timeout, s.write_timeout = dev, baud, 0.3, 2.0
    s.dtr = s.rts = False
    s.open()
    return s


def _open(dev, baud, opener, patience=5.0):
    """Ouvre le port, en insistant un peu : SimHub peut le tester pendant une seconde ou deux."""
    t0 = time.time()
    while True:
        try:
            return opener(dev, baud)
        except (OSError, ValueError) as e:              # SerialException est une OSError
            missing = isinstance(e, FileNotFoundError) or getattr(e, "errno", None) == 2 or "FileNotFoundError" in str(e)
            if time.time() - t0 < (1.0 if missing else patience):
                time.sleep(0.25)
                continue
            if missing:
                raise _OpenError(f"Aucune carte sur {dev}. Rebranche la box puis réessaie.") from None
            raise _OpenError(f"Le port {dev} est utilisé par un autre programme. Ferme SimHub, l'Arduino IDE "
                             "ou tout autre logiciel qui utilise la box, puis réessaie.") from None


def _reset(ser):
    """Même impulsion DTR/RTS que l'Arduino IDE : la Nano redémarre dans son bootloader."""
    ser.dtr = False
    ser.rts = False
    time.sleep(0.25)
    ser.dtr = True
    ser.rts = True
    time.sleep(0.05)
    ser.reset_input_buffer()


def identify(dev, opener=_default_opener, listen=2.6):
    """Laisse la carte se présenter. Renvoie le nom d'un autre produit AVIX, « drink », ou None (carte neuve / inconnue)."""
    ser = _open(dev, 115200, opener)
    try:
        _reset(ser)
        got, t0, asked = "", time.time(), False
        while time.time() - t0 < listen + 0.6:
            got += ser.read(max(1, ser.in_waiting)).decode("latin-1").upper()
            if "AVIX DRINK" in got:
                return "drink"
            for key, name in OTHER_AVIX:
                if key in got and "AVIX" in got:
                    return name
            if not asked and time.time() - t0 > listen:
                ser.write(b"?\n")                       # la LightBox ne se présente que si on lui demande
                asked = True
        return None
    except OSError:
        return None                                     # la suite donnera une erreur précise
    finally:
        try:
            ser.close()
        except OSError:
            pass


# ── BOOTLOADER (STK500v1) ─────────────────────────────────────────────────────
class _Boot:
    def __init__(self, ser):
        self.ser = ser

    def _read(self, n, timeout):
        out, t0 = b"", time.time()
        while len(out) < n and time.time() - t0 < timeout:
            out += self.ser.read(n - len(out))
        return out

    def cmd(self, data, n=0, timeout=1.5):
        self.ser.write(data + _EOP)
        r = self._read(n + 2, timeout)
        if len(r) != n + 2 or r[0] != _OK_START or r[-1] != _OK_END:
            raise _Resync(f"commande 0x{data[0]:02X} : réponse {r[:4].hex()}…")
        return r[1:-1]

    def sync(self, tries=5):
        for _ in range(tries):
            self.ser.reset_input_buffer()
            self.ser.write(b"\x30" + _EOP)
            if self._read(2, 0.25) == bytes((_OK_START, _OK_END)):
                time.sleep(0.03)                        # réponses en retard : on repart propre
                self.ser.reset_input_buffer()
                self.cmd(b"\x30")
                return True
        return False

    def address(self, byte_addr):
        w = byte_addr >> 1
        self.cmd(bytes((0x55, w & 0xFF, w >> 8)))

    def write_page(self, addr, data):
        self.address(addr)
        self.cmd(bytes((0x64, len(data) >> 8, len(data) & 0xFF)) + b"F" + data)

    def read_page(self, addr, n):
        self.address(addr)
        return self.cmd(bytes((0x74, n >> 8, n & 0xFF)) + b"F", n)


def _program(ser, image, progress):
    """Bootloader déjà synchronisé : contrôle de la puce, écriture, relecture."""
    boot = _Boot(ser)
    sig = boot.cmd(b"\x75", 3)
    if sig not in CHIPS:
        raise FlashError("Cette carte n'est pas une Arduino Nano ATmega328P "
                         f"(puce {sig.hex().upper()}). Rien n'a été modifié.")
    boot.cmd(b"\x50")                                   # mode programmation
    pages = range(0, len(image), PAGE)
    for i, a in enumerate(pages):
        boot.write_page(a, image[a:a + PAGE])
        progress("write", (i + 1) / len(pages))
    for i, a in enumerate(pages):
        if boot.read_page(a, PAGE) != image[a:a + PAGE]:
            raise _Resync(f"relecture différente à 0x{a:04X}")
        progress("verify", (i + 1) / len(pages))
    try:
        boot.cmd(b"\x51")                               # fin : la box redémarre sur le nouveau firmware
    except _Resync:
        pass                                            # tout est déjà écrit et vérifié


def flash(dev, image, progress=None, opener=None, check_board=True, log=None):
    """Envoie `image` à la Nano branchée sur `dev`. Lève FlashError (message prêt à afficher) en cas d'échec.
       progress(étape, 0..1) avec étape ∈ check | connect | write | verify."""
    progress = progress or (lambda stage, frac: None)
    opener = opener or _default_opener
    log = log or (lambda m: None)
    if check_board:
        progress("check", 0.0)
        who = identify(dev, opener)
        if who not in (None, "drink"):
            raise FlashError(f"La carte sur {dev} est {who}, pas une drink box. Rien n'a été modifié : choisis un autre port.")
    progress("connect", 0.0)
    talked = False                                      # le bootloader a déjà répondu au moins une fois
    try:
        for attempt in range(3):
            for baud in BAUDS:
                ser = _open(dev, baud, opener)
                try:
                    _reset(ser)
                    if not _Boot(ser).sync():
                        continue
                    talked = True
                    log(f"bootloader trouvé à {baud} bauds")
                    _program(ser, image, progress)
                    return baud
                except _Resync as e:
                    log(f"essai {attempt + 1} à {baud} bauds : {e}")
                    progress("connect", 0.0)
                finally:
                    try:
                        ser.close()
                    except OSError:
                        pass
    except (OSError, _OpenError) as e:
        if isinstance(e, _OpenError) and not talked:
            raise
        log(f"port perdu : {e}")
        raise FlashError("La liaison avec la box a été coupée pendant l'envoi. Rebranche le câble USB et recommence : "
                         "la carte n'est pas abîmée.") from None
    if talked:
        raise FlashError("L'envoi a échoué plusieurs fois. Essaie un autre câble ou un autre port USB (sans hub), puis recommence.")
    raise FlashError(f"La carte sur {dev} ne répond pas. Vérifie que c'est bien la box (Arduino Nano), "
                     "débranche-la, rebranche-la, puis réessaie.")
