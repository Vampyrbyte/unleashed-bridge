# Unleashed Bridge

The Factorio mod for [Factorio Unleashed](https://github.com/Vampyrbyte/factorio-unleashed).
It streams the game over localhost UDP to the Unleashed client, a separate program that draws
the world in 2D at your display's refresh rate. It also carries out commands from the client.

It's a fork of the bridge mod from [Zenith](https://github.com/Zenith-3D-Team/Zenith). See
[NOTICE.md](NOTICE.md) for attribution and [UPSTREAM.md](UPSTREAM.md) for how upstream changes are
tracked.

Factorio must be started with `--enable-lua-udp <port>` (e.g. `34200`). Without it, the mod
changes nothing in the game.

## Layout

| Path | What |
|---|---|
| `mod/` | The Factorio mod itself; the only part that ships |
| `tests/` | Offline tests: the mod's `control.lua` run in Lua 5.2 (via lupa) against `fake_factorio.lua` |
| `tests/fixtures/wire_frames.json` | Reference datagrams for checking client-side protocol decoders |
| `tools/protocol.py` | Reference encoder/decoder and checks for the wire protocol |
| `tools/mock_server/` | A mock bridge that streams a synthetic world, for client work without Factorio |
| `tools/live/` | Checks against a real running Factorio (`live_check.py`) |
| `docs/PROTOCOL.md` | The wire protocol |
| `docs/zenith-changelog.txt` | Zenith's changelog (history up to the fork) |

## Development

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
tools/run-tests.sh                                     # offline suites
ln -s "$PWD/mod" ~/factorio/mods/unleashed-bridge      # load the working copy in Factorio
.venv/bin/python tools/package.py                      # dist/unleashed-bridge_<version>.zip
```

## Licence

GPL-3.0 ([LICENSE](LICENSE)). Factorio and its assets are © Wube Software and are not part of
this repository.
