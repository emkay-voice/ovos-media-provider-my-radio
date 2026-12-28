import ovos_media_provider_my_radio as mr
from mediavocab import MediaType, Signals


def provider(tmp_path, monkeypatch, conf=None):
    monkeypatch.setattr(mr, "state_file", lambda: tmp_path / "state.json")
    monkeypatch.setattr(mr, "settings", lambda: dict(conf or {}))
    return mr.MyRadioProvider(listen=False)


def q(title=None, medium=None):
    kw = {"title": title}
    if medium is not None:
        kw["medium"] = medium
    return Signals.as_query(**kw)


P1 = {"uri": "http://live-icy.dr.dk/A/A03H.mp3", "title": "DR P1", "media_type": 7}


def test_just_radio_words():
    assert mr.is_just_radio(q("radio"), "da-DK")
    assert mr.is_just_radio(q("Radioen"), "da-DK")
    assert mr.is_just_radio(q("the radio"), "en-US")
    assert mr.is_just_radio(q(None, MediaType.RADIO), "da-DK")
    assert not mr.is_just_radio(q("dr p1"), "da-DK")
    assert not mr.is_just_radio(q("kim larsen"), "da-DK")
    assert not mr.is_just_radio(q(None), "da-DK")


def test_nothing_before_anything_is_played(tmp_path, monkeypatch):
    p = provider(tmp_path, monkeypatch)
    assert p.search(q("radio"), "da-DK") == []


def test_last_played(tmp_path, monkeypatch):
    p = provider(tmp_path, monkeypatch)
    assert p.remember(P1)
    assert not p.remember({"uri": "x.mp3", "title": "a song", "media_type": 2})
    [rel] = p.search(q("radio"), "da-DK")
    assert rel.uri == P1["uri"] and rel.work.title == "DR P1"
    assert rel.match_confidence == 1.0
    # kept for the next start
    assert provider(tmp_path, monkeypatch).search(q("radio"), "da-DK")[0].uri == P1["uri"]
    # a named station is the catalogs'
    assert p.search(q("dr p3"), "da-DK") == []


def test_chosen_station_by_address(tmp_path, monkeypatch):
    conf = {"choice": "station", "station": "https://example.org/stream.mp3"}
    p = provider(tmp_path, monkeypatch, conf)
    p.remember(P1)
    [rel] = p.search(q("radio"), "da-DK")
    assert rel.uri == "https://example.org/stream.mp3"


def test_chosen_station_by_name(tmp_path, monkeypatch):
    conf = {"choice": "station", "station": "DR P2"}
    p = provider(tmp_path, monkeypatch, conf)
    monkeypatch.setattr(mr.MyRadioProvider, "look_up",
                        staticmethod(lambda name: {"title": "DR P2", "uri": "http://p2.mp3"}))
    assert p.search(q("radio"), "da-DK")[0].uri == "http://p2.mp3"
    # looked up once, then kept
    monkeypatch.setattr(mr.MyRadioProvider, "look_up", staticmethod(lambda name: None))
    assert p.search(q("radio"), "da-DK")[0].uri == "http://p2.mp3"


def test_chosen_is_the_fallback_for_last(tmp_path, monkeypatch):
    conf = {"choice": "last", "station": "https://example.org/stream.mp3"}
    p = provider(tmp_path, monkeypatch, conf)
    assert p.search(q("radio"), "da-DK")[0].uri == "https://example.org/stream.mp3"
    p.remember(P1)
    assert p.search(q("radio"), "da-DK")[0].uri == P1["uri"]


def test_what_is_a_station():
    # as OCP plays them: "play DR P1" is asked as GENERIC (0)
    assert mr.is_station({"media_type": 0, "skill_id": "pyradios", "length": 0})
    assert mr.is_station({"media_type": 0, "skill_id": "peer", "length": 0})
    assert not mr.is_station({"media_type": 0, "skill_id": "peer", "length": 215000})
    assert not mr.is_station({"media_type": 2, "skill_id": "local", "length": 0})
    assert not mr.is_station({"media_type": 8, "skill_id": "peer", "length": 0})    # the news


def test_a_lent_station_is_found_again_by_name(tmp_path, monkeypatch):
    p = provider(tmp_path, monkeypatch)
    p.remember({"uri": "https://house/media/TOKEN.mp3", "title": "DR P1", "media_type": 0,
                "skill_id": "peer", "length": 0})
    monkeypatch.setattr(mr.MyRadioProvider, "look_up",
                        staticmethod(lambda name: {"title": name, "uri": "http://p1.mp3"}))
    assert p.search(q("radio"), "da-DK")[0].uri == "http://p1.mp3"
    # offline: the house's address is better than nothing
    p2 = provider(tmp_path / "x", monkeypatch)
    p2.remember({"uri": "https://house/media/TOKEN.mp3", "title": "DR P1", "media_type": 0,
                 "skill_id": "peer", "length": 0})
    monkeypatch.setattr(mr.MyRadioProvider, "look_up", staticmethod(lambda name: None))
    assert p2.search(q("radio"), "da-DK")[0].uri == "https://house/media/TOKEN.mp3"


def test_status(tmp_path, monkeypatch):
    p = provider(tmp_path, monkeypatch)
    p.remember(P1)
    s = p.status()
    assert s["last"] == "DR P1" and s["plays"] == "DR P1" and s["choice"] == "last"


LANGUAGES = ["ca-ES", "da-DK", "de-DE", "en-US", "es-ES", "eu-ES", "fr-FR", "gl-ES", "it-IT",
             "nb-NO", "nl-NL", "pt-BR", "pt-PT", "sv-SE"]


def test_every_language_has_every_text():
    import json, re
    loc = mr.LOCALE
    en = json.loads((loc / "en-US" / "controlpanel.json").read_text(encoding="utf-8"))
    used = set(re.findall(r'"(myr\.[\w.]+)"', (loc.parent / "controlpanel.json").read_text()))
    assert used <= set(en)
    for lang in LANGUAGES:
        texts = json.loads((loc / lang / "controlpanel.json").read_text(encoding="utf-8"))
        assert set(texts) == set(en), lang
        for k, v in en.items():
            assert set(re.findall(r"\{\w+\}", texts[k])) == set(re.findall(r"\{\w+\}", v)), (lang, k)
        assert (loc / lang / "radio.voc").is_file(), lang


def test_each_language_says_radio():
    for lang, said in [("de-DE", "das Radio"), ("fr-FR", "la radio"), ("sv-SE", "radion"),
                       ("nb-NO", "radioen"), ("eu-ES", "irratia"), ("pt-BR", "o rádio")]:
        assert mr.is_just_radio(q(said), lang), lang


class FakeBus:
    def __init__(self):
        self.handlers, self.sent = {}, []

    def on(self, t, fn):
        self.handlers.setdefault(t, []).append(fn)

    def emit(self, m):
        self.sent.append(m)

    def send(self, t, data):
        from ovos_bus_client.message import Message
        for fn in self.handlers.get(t, []):
            fn(Message(t, data))


def test_a_bus_attached_later_is_heard(tmp_path, monkeypatch):
    # a browser: no threads, the host attaches its bus after OCP made the provider
    monkeypatch.setattr(mr, "_bus", None)
    monkeypatch.setattr(mr, "_providers", [])
    monkeypatch.setattr(mr.threading.Thread, "start", lambda self: (_ for _ in ()).throw(RuntimeError()))
    monkeypatch.setattr(mr, "state_file", lambda: tmp_path / "state.json")
    monkeypatch.setattr(mr, "settings", lambda: {})
    p = mr.MyRadioProvider()
    assert not p.listening
    bus = FakeBus()
    mr.attach(bus)
    assert p.listening
    bus.send("ovos.common_play.play", {"media": P1})
    assert p.search(q("radio"), "da-DK")[0].uri == P1["uri"]
    bus.send("ovos.my_radio.status", {})
    assert bus.sent[-1].data["last"] == "DR P1"
    # made after: heard at once
    p2 = mr.MyRadioProvider()
    assert p2.listening


def test_a_station_named_with_the_word_radio(tmp_path, monkeypatch):
    assert mr.named_station(q("dr p1 radio"), "da-DK") == "dr p1"
    assert mr.named_station(q("radio dr p1"), "da-DK") == "dr p1"
    assert mr.named_station(q("radio"), "da-DK") == ""
    assert mr.named_station(q("kim larsen"), "da-DK") == ""
    asked = []
    p = provider(tmp_path, monkeypatch)
    monkeypatch.setattr(mr.MyRadioProvider, "look_up",
                        staticmethod(lambda name: asked.append(name) or dict(P1)))
    found = p.search(q("DR P1 radio"), "da-DK")
    assert asked == ["dr p1"] and found[0].uri == P1["uri"]
    assert found[0].match_confidence == mr.NAMED_CONFIDENCE


def test_a_station_of_the_radio_skill(tmp_path, monkeypatch):
    """ovos-skill-radio's, played here or in another room: the station is remembered, not the room."""
    import json
    from urllib.parse import quote
    p = provider(tmp_path, monkeypatch)
    there = "house-room////:" + quote(json.dumps({"room": "stuen", "uri": P1["uri"], "title": "P1"}), safe="")
    for uri in (P1["uri"], there, P1["uri"] + "#radio=dr/p1@stuen"):
        p.state = {}
        assert p.remember({"uri": uri, "title": "P1", "media_type": 0, "skill_id": "radio"})
        assert p.last()["uri"] == P1["uri"]
    assert not p.remember({"uri": "house-room////:x", "title": "P1", "skill_id": "radio"})
    assert not p.remember({"uri": "https://e.org/rec.mp3", "title": "An episode", "skill_id": "radio-recordings", "media_type": 0})
