# My radio

An OpenVoiceOS media provider for one sentence: **"play the radio"** – with no station named.

A radio catalog can't answer it: it looks for a station called "radio". My radio answers exactly
that, and nothing else:

- **the station played last on this device**, or
- **the station you chose** in the control panel (*Music → My radio*), always.

Name a station ("play DR P1") and the radio catalogs play it as before – and that is the one
"play the radio" plays next time.

## Settings

In the control panel, or in `mycroft.conf`:

```json
"media_providers": {
  "my-radio": {
    "choice": "last",
    "station": "DR P1"
  }
}
```

- `choice`: `last` (the station played last here; the chosen one until something has been played)
  or `station` (always the chosen one).
- `station`: a name, looked up once a day at [radio-browser.info](https://www.radio-browser.info)
  (the most played match), or the address of a stream.

## What it keeps

What was played last is heard on the bus (`ovos.common_play.play` with a radio station) and kept in
the device's data folder (`my-radio/state.json`). Nothing leaves the device but the look-up of a
station chosen by name.

The words for "the radio" are in `locale/<lang>/radio.voc` – Danish and English for now.

## Bus

| Message | Answer |
|---|---|
| `ovos.my_radio.status` | `{choice, station, last, chosen, plays}` – for the control panel |
| `ovos.my_radio.forget` | forgets the last one played |

Part of [Emkay](https://github.com/emkay-voice/emkay).
