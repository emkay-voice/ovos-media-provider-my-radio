# <img src='https://raw.githubusercontent.com/emkay-voice/ovos-media-provider-my-radio/main/icon.png' card_color='#5D8233' width='50' height='50' style='vertical-align:bottom'/> My radio

**"Play the radio"** – with no station named – plays your radio: the station played last on this
device, or the one you chose. Made for [Emkay](https://emkay.ai), works on any OpenVoiceOS.

A radio catalog can't answer "play the radio": it looks for a station called "radio". My radio
answers exactly that, and nothing else. Name a station ("play DR P1") and the radio catalogs play it
as before – and that is the one "play the radio" plays next time.

## Examples

- "Play the radio"
- "Spil radio"
- "Put some radio on"

## Settings

In the control panel, under *Music → My radio*:

- **"Play the radio" plays** – the station played here last (the chosen one until something has been
  played), or always the station you choose.
- **Station** – a name, looked up once a day at [radio-browser.info](https://www.radio-browser.info)
  (the most played match), or the address of a stream.
- **Forget the last one played.**

## Without the control panel

The settings are in `~/.config/mycroft/mycroft.conf`, under `media_providers` → `my-radio`:

| Setting | Default | What it does |
|---|---|---|
| `choice` | `"last"` | What "play the radio" plays: `"last"`, the station played here last, or `"station"`, always the one you choose |
| `station` | `""` | A name, looked up once a day at [radio-browser.info](https://www.radio-browser.info), or the address of a stream |
| `station_title` | `""` | What to call it, when `station` is an address |
| `enabled` | `true` | The provider itself. `false` turns it off |

For example, always DR P1:

```json
{
  "media_providers": {
    "my-radio": {
      "choice": "station",
      "station": "DR P1"
    }
  }
}
```

If `mycroft.conf` already has a `media_providers` part, put the plugin's part inside it. Restart
OpenVoiceOS afterwards.

## Languages

ca-ES, da-DK, de-DE, en-US, es-ES, eu-ES, fr-FR, gl-ES, it-IT, nb-NO, nl-NL, pt-BR, pt-PT, sv-SE –
the control-panel page and the words for "the radio" (`locale/<lang>/radio.voc`). Swedish and
Norwegian are machine translated; corrections are welcome through
[OVOS Localize](https://openvoiceos.github.io/ovos-localize/).

## How it works

A media provider (`opm.media.provider` "my-radio") for OpenVoiceOS' OCP pipeline. It answers only
when the search is "the radio" in one of its languages, or a radio search with nothing named, and
then with one station, above every catalog's own score.

What was played last is heard on the bus (`ovos.common_play.play` with a radio station) and kept in
the device's data folder (`my-radio/state.json`). A station the house lent
([ovos-media-provider-peer](https://github.com/emkay-voice/ovos-media-provider-peer)) is played
from an address of the house's that lasts only a while, so it is found again by name. One found by
[ovos-media-provider-radio](https://github.com/emkay-voice/ovos-media-provider-radio) is remembered too (from 0.1.2). A
station played in another room is remembered as the station, not the room. Nothing leaves
the device but those look-ups at radio-browser.info.

In a browser (Emkay), where there is no messagebus to connect to, the host gives it its bus with
`ovos_media_provider_my_radio.attach(bus)`.

The bus messages are in [docs/bus.yaml](https://github.com/emkay-voice/ovos-media-provider-my-radio/blob/main/docs/bus.yaml).

## Category

**Music**

## Tags

#radio #music #ocp

## Questions and ideas

Ask, share an idea or show what you made in [Store & Skills](https://github.com/orgs/emkay-voice/discussions/categories/store-skills) in Emkay's discussions – reading needs no account. Something that doesn't work goes in this repo's [issues](https://github.com/emkay-voice/ovos-media-provider-my-radio/issues).

## License

Apache-2.0. Made by [emkay-voice](https://github.com/emkay-voice), maintained by Andreas Lorensen.
