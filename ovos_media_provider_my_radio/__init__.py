# Copyright 2026 emkay-voice
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""My radio: "play the radio" plays your radio.

Said with no station, "play the radio" finds nothing in a radio catalog – it
looks for a station called "radio". This MediaProvider (opm.media.provider
"my-radio") answers exactly that, and nothing else: the station played last
on this device, or the one chosen in the control panel (media_providers.my-radio
in mycroft.conf: ``choice`` "last" or "station", ``station`` a name or an
address). A named station ("play DR P1") is left to the radio catalogs.

What was played last is heard on the bus (ovos.common_play.play with a radio
station) and kept in this device's data folder. Nothing leaves the device but
one radio-browser.info search when a station is chosen by name.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import ClassVar, List, Optional, Set
from urllib.parse import unquote

from mediavocab import MediaType, Release, Signals, Work
from ovos_plugin_manager.templates.media_provider import MediaProvider
from ovos_utils.log import LOG

NAME = "my-radio"
BUS = "ovos.my_radio."
#: OCP's legacy media types (ovos_utils.ocp.MediaType): GENERIC, RADIO
OCP_GENERIC, OCP_RADIO = 0, 7
#: providers whose every result is a radio station ("radio" is ovos-media-provider-radio's)
RADIO_CATALOGS = frozenset({NAME, "radio", "pyradios", "radio-browser", "tunein"})
LOCALE = Path(__file__).parent / "locale"
#: above every catalog's own score, since it answers only "play the radio"
CONFIDENCE = 1.0
#: "play DR P1 radio": the station named, found by its name without "radio"
NAMED_CONFIDENCE = 0.9
#: a station chosen by name is looked up again after a day
RESOLVE_SECONDS = 24 * 3600

_bus = None
_bus_lock = threading.Lock()


#: the providers made in this process, to hear the bus once one is attached
_providers: list = []


def attach(bus) -> None:
    """The bus to use in this process: a host that has one at hand (Emkay in
    a browser, which has no messagebus to connect to and no threads), or a
    test. Providers made before it start listening on it now."""
    global _bus
    with _bus_lock:
        _bus = bus
        waiting = [p for p in _providers if not p.listening]
    for p in waiting:
        p.listen_on(bus)


def get_bus():
    """The bus attached here, or a client of this OVOS's messagebus (the
    provider runs inside ovos-core's OCP pipeline, which keeps no bus for it)."""
    global _bus
    with _bus_lock:
        if _bus is None:
            try:
                from ovos_bus_client import MessageBusClient
                bus = MessageBusClient()
                bus.run_in_thread()
                if not bus.connected_event.wait(10):
                    LOG.warning("my-radio: no messagebus")
                _bus = bus
            except Exception as e:  # noqa: BLE001 - no bus: nothing heard, nothing asked
                LOG.warning(f"my-radio: no messagebus: {e}")
        return _bus


def state_file() -> Path:
    try:
        from ovos_config.locations import get_xdg_data_save_path
        base = Path(get_xdg_data_save_path())
    except Exception:  # noqa: BLE001
        base = Path.home() / ".local" / "share" / "mycroft"
    return base / "my-radio" / "state.json"


def settings() -> dict:
    """The control panel's choice, read fresh each time (no restart needed)."""
    try:
        from ovos_config import Configuration
        return dict(Configuration().get("media_providers", {}).get(NAME, {}) or {})
    except Exception:  # noqa: BLE001
        return {}


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (text or "").lower()).split())


def generic_words(lang: str) -> Set[str]:
    """What "play ___" is, when no station is named: radio.voc of the language
    (da-DK, or da), and English as well."""
    words: Set[str] = set()
    lang = (lang or "en-US").replace("_", "-")
    want = {lang.lower(), lang.split("-")[0].lower(), "en-us"}
    if not LOCALE.is_dir():
        return words
    for d in LOCALE.iterdir():
        if d.name.lower() in want or d.name.split("-")[0].lower() in want:
            voc = d / "radio.voc"
            if voc.is_file():
                for line in voc.read_text(encoding="utf-8").splitlines():
                    line = _norm(line.split("#")[0])
                    if line:
                        words.add(line)
    return words


def is_just_radio(signals: Signals, lang: str) -> bool:
    """"play the radio", "spil radio" – no station named."""
    medium = getattr(signals, "medium", None)
    title = _norm(signals.title or "")
    if not title:
        return medium == MediaType.RADIO
    if medium not in (None, MediaType.RADIO):
        return False
    return title in generic_words(lang)


def named_station(signals: Signals, lang: str) -> str:
    """"play DR P1 radio", "spil radio DR P1" – a station named with the word
    radio: the name without it (a radio catalog finds no "DR P1 radio"), or ""."""
    medium = getattr(signals, "medium", None)
    if medium not in (None, MediaType.RADIO):
        return ""
    title = _norm(signals.title or "")
    words = sorted(generic_words(lang), key=len, reverse=True)
    for w in words:
        padded = f" {title} "
        if f" {w} " in padded:
            rest = " ".join(padded.replace(f" {w} ", " ", 1).split())
            if rest and rest not in words:
                return rest
    return ""


def is_station(media: dict) -> bool:
    """Whether what OCP plays is a radio station. OCP stamps a result with the
    media type of the question, not of the result – "play DR P1" is asked as
    GENERIC – so also: a radio catalog's result, or a live stream (no length)
    the house lends (ovos-media-provider-peer: its radio, not a song)."""
    try:
        kind = int(media.get("media_type", -1))
    except (TypeError, ValueError):
        kind = -1
    if kind == OCP_RADIO:
        return True
    source = media.get("skill_id") or ""
    if source in RADIO_CATALOGS:
        return True
    try:
        live = not float(media.get("length") or 0)
    except (TypeError, ValueError):
        live = False
    return source == "peer" and live and kind in (OCP_GENERIC, OCP_RADIO)


def address(uri: str) -> str:
    """The station's own address. One played in another room of the house has
    the room in it (ovos-media-provider-peer's and ovos-media-provider-radio's), and
    "play the radio" is about the station, not about that room."""
    if uri.startswith("house-room"):
        try:
            return json.loads(unquote(uri[len("house-room"):].lstrip("/").lstrip(":")))["uri"]
        except (ValueError, KeyError, TypeError):
            return ""
    return uri.partition("#radio=")[0]


def station_release(station: dict, confidence: float = CONFIDENCE) -> Optional[Release]:
    uri = (station.get("uri") or "").strip()
    title = (station.get("title") or "").strip()
    if not uri or not title:
        return None
    return Release(work=Work(title=title, media_type=MediaType.RADIO),
                   uri=uri, image=(station.get("image") or "").strip(),
                   platform=NAME, match_confidence=confidence)


class MyRadioProvider(MediaProvider):
    """Answers "play the radio": the last station played here, or yours."""

    name: ClassVar[str] = NAME

    def __init__(self, config: Optional[dict] = None, *, listen: bool = True):
        super().__init__(config)
        self.lock = threading.Lock()
        self.path = state_file()
        self.state = self._load()
        self.listening = False
        if not listen:
            return
        with _bus_lock:
            _providers.append(self)
            attached = _bus
        if attached is not None:
            self.listen_on(attached)
            return
        try:     # its own client of the messagebus, without holding up OCP's start
            threading.Thread(target=self._listen, daemon=True).start()
        except RuntimeError:     # no threads (a browser): heard once a bus is attached
            pass

    # --- what is kept -------------------------------------------------------

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text())
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.state, indent=1))
        except OSError as e:
            LOG.warning(f"my-radio: could not keep {self.path}: {e}")

    def remember(self, media: dict) -> bool:
        """A station was played here: the one "play the radio" plays next time."""
        if not isinstance(media, dict):
            return False
        uri, title = address(media.get("uri") or ""), media.get("title") or ""
        if not is_station(media) or not uri or not title:
            return False
        with self.lock:
            self.state["last"] = {"title": title, "uri": uri, "image": media.get("image") or "",
                                  "source": media.get("skill_id") or "", "at": int(time.time())}
            self._save()
        return True

    # --- which station ------------------------------------------------------

    def chosen(self, conf: dict) -> Optional[dict]:
        """The station named in the control panel: an address as it is, a name
        looked up once at radio-browser.info (the most played match)."""
        name = (conf.get("station") or "").strip()
        if not name:
            return None
        if re.match(r"^https?://", name):
            return {"title": conf.get("station_title") or name, "uri": name}
        return self.resolved("chosen", name)

    def resolved(self, key: str, name: str) -> Optional[dict]:
        """A station by name, looked up once a day and kept under key."""
        with self.lock:
            kept = self.state.get(key) or {}
        if kept.get("name") == name and time.time() - kept.get("at", 0) < RESOLVE_SECONDS:
            return kept
        found = self.look_up(name)
        if not found:
            return kept if kept.get("name") == name else None
        with self.lock:
            self.state[key] = {**found, "name": name, "at": int(time.time())}
            self._save()
            return self.state[key]

    def last(self) -> Optional[dict]:
        """The station played here last. One the house lent was played from an
        address of the house's that lasts only a while: found again by name."""
        with self.lock:
            last = self.state.get("last")
        if last and last.get("source") == "peer":
            return self.resolved("last_found", last["title"]) or last
        return last

    @staticmethod
    def look_up(name: str) -> Optional[dict]:
        try:
            from pyradios import RadioBrowser
            stations = RadioBrowser().search(name=name, limit=5, hidebroken=True,
                                             order="clickcount", reverse=True) or []
        except Exception as e:  # noqa: BLE001 - offline: the last one found stays
            LOG.info(f"my-radio: could not look up {name!r}: {e}")
            return None
        for s in stations:
            uri = (s.get("url_resolved") or s.get("url") or "").strip()
            if uri and (s.get("name") or "").strip():
                return {"title": s["name"].strip(), "uri": uri, "image": (s.get("favicon") or "").strip()}
        return None

    def station(self) -> Optional[dict]:
        """The control panel's station when chosen, else the last one played
        here; the other one when the first isn't there."""
        conf = settings()
        if conf.get("choice") == "station":
            return self.chosen(conf) or self.last()
        return self.last() or self.chosen(conf)

    def search(self, signals: Signals, lang: str = "en-us", *,
               supported_playback_types: Optional[Set[str]] = None,
               blocked_genres: Optional[Set[str]] = None,
               region: Optional[str] = None,
               session_id: Optional[str] = None) -> List[Release]:
        if supported_playback_types and "audio" not in supported_playback_types:
            return []
        if not is_just_radio(signals, lang):
            name = named_station(signals, lang)
            st = self.resolved("named", name) if name else None
            rel = station_release(st, NAMED_CONFIDENCE) if st else None
            return [rel] if rel else []
        st = self.station()
        rel = station_release(st) if st else None
        return [rel] if rel else []

    # --- the bus: what is played, and the control panel ---------------------

    def status(self) -> dict:
        conf = settings()
        with self.lock:
            last = self.state.get("last") or {}
            chosen = self.state.get("chosen") or {}
        st = self.station() if conf.get("station") or last else None
        return {"choice": conf.get("choice") or "last", "station": conf.get("station") or "",
                "last": last.get("title") or "", "chosen": chosen.get("title") or "",
                "plays": (st or {}).get("title") or ""}

    def _listen(self) -> None:
        bus = get_bus()
        if bus is not None and not self.listening:
            self.listen_on(bus)

    def listen_on(self, bus) -> None:
        """Hear what is played, and the control panel's page."""
        self.listening = True

        def played(m):
            self.remember((m.data or {}).get("media") or {})

        def asked(m):
            bus.emit(m.response(self.status()))

        def forget(m):
            with self.lock:
                self.state.pop("last", None)
                self._save()
            bus.emit(m.response({"ok": True}))

        bus.on("ovos.common_play.play", played)
        bus.on(BUS + "status", asked)
        bus.on(BUS + "forget", forget)


__all__ = ["MyRadioProvider", "attach", "get_bus", "is_just_radio", "settings"]
