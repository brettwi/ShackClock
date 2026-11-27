"""DX cluster telnet client (AR-Cluster / CC Cluster / DXSpider compatible).

Runs in a daemon thread, logs in with the station callsign, parses ``DX de`` lines and
hands each spot to a callback. Reconnects with backoff and rotates through the configured
servers. Verified 2026-11-25: dxc.ve7cc.net:23 and dxc.nc7j.com:7373 accept logins;
dx.wb8yfb.net does not resolve.
"""
from __future__ import annotations

import logging
import re
import socket
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)

SPOT_RE = re.compile(
    r"^DX de\s+(?P<spotter>[A-Z0-9/#\-]+?)-?#?:?\s+(?P<freq>\d+(?:\.\d+)?)\s+"
    r"(?P<dx>[A-Z0-9/]+)\s+(?P<comment>.*?)\s*(?P<time>\d{4})Z(?:\s+(?P<grid>[A-R]{2}\d{2}))?\s*$",
    re.IGNORECASE,
)

# "sh/dx" history lines: " 28074.0  VP8ADR      25-Nov-2026 1153Z  GD18 - 1483Hz   <F5NLY>"
HIST_RE = re.compile(
    r"^\s*(?P<freq>\d+(?:\.\d+)?)\s+(?P<dx>[A-Z0-9/]+)\s+\d{1,2}-[A-Za-z]{3}-\d{4}\s+"
    r"(?P<time>\d{4})Z\s*(?P<comment>.*?)\s*<(?P<spotter>[A-Z0-9/#\-]+)>\s*$",
    re.IGNORECASE,
)

# Login prompt at the end of the buffer: "login: ", "Please enter your call: ", etc.
PROMPT_RE = re.compile(rb"(login|call|callsign)[^\n]*:\s*$", re.IGNORECASE)

BAND_EDGES_KHZ = [
    ("160m", 1800, 2000), ("80m", 3500, 4000), ("60m", 5250, 5450), ("40m", 7000, 7300),
    ("30m", 10100, 10150), ("20m", 14000, 14350), ("17m", 18068, 18168),
    ("15m", 21000, 21450), ("12m", 24890, 24990), ("10m", 28000, 29700), ("6m", 50000, 54000),
]


def band_of(freq_khz: float) -> str:
    for name, lo, hi in BAND_EDGES_KHZ:
        if lo <= freq_khz <= hi:
            return name
    return ""


@dataclass
class Spot:
    spotter: str
    freq_khz: float
    dx: str
    comment: str
    time_utc: str           # "HHMM"
    band: str
    received: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self):
        # Use the spot's own HHMM time (today, or yesterday if that would be in the future).
        try:
            now = datetime.now(timezone.utc)
            t = now.replace(hour=int(self.time_utc[:2]), minute=int(self.time_utc[2:]),
                            second=0, microsecond=0)
            if t > now + timedelta(minutes=5):
                t -= timedelta(days=1)
            self.received = t
        except (ValueError, IndexError):
            pass


def parse_spot(line: str) -> Spot | None:
    """Parse a live "DX de" line or a "sh/dx" history line."""
    m = SPOT_RE.match(line.strip()) or HIST_RE.match(line.rstrip())
    if not m:
        return None
    spotter = m.group("spotter").rstrip(":").rstrip("-")
    try:
        f = float(m.group("freq"))
    except ValueError:
        return None
    return Spot(spotter.upper(), f, m.group("dx").upper(), m.group("comment").strip(),
                m.group("time"), band_of(f))


class LoginRejected(ConnectionError):
    pass


def home_call(call: str) -> str:
    """'PY6/WA6SXU' -> 'WA6SXU', 'K1ABC/P' -> 'K1ABC': the longest slash-separated part."""
    return max(call.split("/"), key=len) if "/" in call else call


class ClusterClient:
    def __init__(self, servers, login: str, commands, on_spot, on_status):
        self.servers = [tuple(s) for s in servers]
        self.login = login
        self._login_for: dict[tuple, str] = {}   # per server, after a rejected portable call
        self.commands = list(commands)
        self.on_spot = on_spot
        self.on_status = on_status
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self):
        self._thread = threading.Thread(target=self._run, name="dxcluster", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        idx, backoff = 0, 5
        while not self._stop.is_set():
            host, port = self.servers[idx % len(self.servers)]
            login = self._login_for.get((host, port), self.login)
            try:
                self.on_status(f"Connecting {host}:{port}")
                self._session(host, port, login)
                backoff = 5
            except LoginRejected:
                base = home_call(login)
                if base != login:
                    # Some clusters (DXSpider) refuse prefixed/portable calls; use the home call.
                    log.warning("%s rejected %s; retrying as %s", host, login, base)
                    self._login_for[(host, port)] = base
                    self.on_status(f"{host}: retrying as {base}")
                    backoff = 2
                else:
                    log.warning("%s rejected login %s", host, login)
                    self.on_status(f"{host}: login {login} rejected")
                    idx += 1
            except Exception as exc:
                log.warning("Cluster %s:%s error: %s", host, port, exc)
                self.on_status(f"{host}: {exc.__class__.__name__}, retrying")
                idx += 1
            if self._stop.wait(backoff):
                break
            backoff = min(backoff * 2, 120)

    def _session(self, host: str, port: int, login: str):
        with socket.create_connection((host, port), timeout=20) as s:
            s.settimeout(1.0)
            buf = b""
            logged_in = False
            rejected = False
            last_rx = last_tx = time.time()
            while not self._stop.is_set():
                try:
                    chunk = s.recv(4096)
                    if not chunk:
                        if rejected:
                            raise LoginRejected(f"{login} refused")
                        raise ConnectionError("closed by server")
                    buf += chunk
                    last_rx = time.time()
                except socket.timeout:
                    pass
                if not logged_in:
                    if PROMPT_RE.search(buf[-200:]):
                        time.sleep(0.3)
                        s.sendall(login.encode() + b"\r\n")
                        time.sleep(1.0)
                        s.sendall(b"sh/dx 30\r\n")  # prefill with recent spots
                        for cmd in self.commands:
                            time.sleep(0.5)
                            s.sendall(cmd.encode() + b"\r\n")
                        logged_in = True
                        last_tx = time.time()
                        log.info("Cluster logged in to %s:%s as %s", host, port, login)
                        self.on_status(f"{host}:{port}")
                        buf = b""
                        continue
                    if len(buf) > 65536:
                        buf = buf[-4096:]
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    text = line.decode("latin-1", "replace").strip()
                    if logged_in and "invalid call" in text.lower():
                        rejected = True
                    if text.startswith("DX de") or text.endswith(">"):
                        spot = parse_spot(text)
                        if spot:
                            self.on_spot(spot)
                now = time.time()
                if logged_in and now - last_tx > 600:
                    s.sendall(b"\r\n")  # keepalive so idle NATs don't drop us
                    last_tx = now
                if now - last_rx > 900:
                    raise ConnectionError("no data for 15 minutes")
