"""Callsign -> DXCC entity and approximate location, from AD1C's cty.dat.

Downloaded from country-files.com at startup and cached in ``cache/cty.dat`` (refreshed
weekly). Note cty.dat longitudes are positive WEST; this module returns positive east.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass

import requests

from ..config import CACHE_DIR

log = logging.getLogger(__name__)

URL = "https://www.country-files.com/cty/cty.dat"
CACHE = CACHE_DIR / "cty.dat"
MAX_AGE_S = 7 * 86400


@dataclass(frozen=True)
class Entity:
    name: str
    prefix: str
    continent: str
    lat: float
    lon: float


class CtyDB:
    def __init__(self):
        self._prefixes: dict[str, Entity] = {}
        self._exact: dict[str, Entity] = {}
        self._maxlen = 0
        self.ready = False

    # ------------------------------------------------------------------ loading
    def load_async(self):
        threading.Thread(target=self._load, name="cty", daemon=True).start()

    def _load(self):
        text = None
        try:
            fresh = CACHE.exists() and time.time() - CACHE.stat().st_mtime < MAX_AGE_S
            if not fresh:
                r = requests.get(URL, timeout=30, headers={"User-Agent": "ShackClock/1.0"})
                r.raise_for_status()
                if "Sov Mil Order of Malta" not in r.text[:500]:
                    raise ValueError("unexpected cty.dat content")
                CACHE.write_text(r.text, encoding="utf-8")
            text = CACHE.read_text(encoding="utf-8")
        except Exception as exc:
            log.warning("cty.dat download failed (%s); using cache if any", exc)
            if CACHE.exists():
                text = CACHE.read_text(encoding="utf-8")
        if text:
            self.parse(text)
            log.info("cty.dat loaded: %d prefixes, %d exact calls",
                     len(self._prefixes), len(self._exact))

    def parse(self, text: str):
        prefixes, exact = {}, {}
        for block in text.split(";"):
            block = block.strip()
            if not block:
                continue
            head, _, aliases = block.partition("\n")
            f = [x.strip() for x in head.split(":")]
            if len(f) < 8:
                continue
            try:
                ent = Entity(f[0], f[7].lstrip("*"), f[3], float(f[4]), -float(f[5]))
            except ValueError:
                continue
            prefixes[ent.prefix] = ent
            for alias in re.split(r"[,\s]+", aliases.strip()):
                if not alias:
                    continue
                alias = re.sub(r"\(.*?\)|\[.*?\]|<.*?>|\{.*?\}|~.*?~", "", alias)
                if alias.startswith("="):
                    exact[alias[1:]] = ent
                elif alias:
                    prefixes[alias] = ent
        self._prefixes, self._exact = prefixes, exact
        self._maxlen = max((len(p) for p in prefixes), default=0)
        self.ready = True

    # ------------------------------------------------------------------ lookup
    def lookup(self, call: str) -> Entity | None:
        if not self.ready or not call:
            return None
        call = call.upper().strip()
        if call in self._exact:
            return self._exact[call]
        base = call
        if "/" in call:
            parts = [p for p in call.split("/") if p]
            # Drop operating suffixes; a short non-suffix part is a location prefix.
            suffixes = {"P", "M", "MM", "AM", "QRP", "A", "B", "LH", "R"}
            parts = [p for p in parts if p not in suffixes and not p.isdigit()]
            if not parts:
                return None
            base = min(parts, key=len) if len(parts) > 1 else parts[0]
        for n in range(min(len(base), self._maxlen), 0, -1):
            ent = self._prefixes.get(base[:n])
            if ent:
                return ent
        return None
