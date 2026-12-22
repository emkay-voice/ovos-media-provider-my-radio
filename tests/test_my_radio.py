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
