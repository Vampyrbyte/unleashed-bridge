# Notice

Unleashed Bridge is a modified version of the bridge mod (`mod/factorio-3d-bridge`) from
[Zenith](https://github.com/Zenith-3D-Team/Zenith).

- Original work: Copyright (c) 2026 Zenith contributors. Licensed under the GNU General Public
  License, version 3.
- Modifications: Copyright (c) 2026 Vampyrbyte. Licensed under the same terms.

This program is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License as published by the Free Software Foundation, version 3
([LICENSE](LICENSE)). It comes with no warranty.

## What was changed

Modifications began on 2026-11-26. The git history records every change. Changes on top of
Zenith are the commits on `main` that aren't on the `upstream` branch.
[UPSTREAM.md](UPSTREAM.md) lists which Zenith versions were adopted. In summary:

- Only the bridge mod, its tests, its protocol tools and its protocol documentation were kept,
  rearranged into this repository's layout (`tools/upstream-paths.txt`).
- The mod is renamed `unleashed-bridge` and rebranded: player-visible text says Unleashed, not
  Zenith.
- Zenith's changelog is kept as `docs/zenith-changelog.txt`. `mod/changelog.txt` is this
  fork's own.

## Not included

- **Zenith's branding.** The gear icon and mod thumbnail are part of Zenith's logo art. That art
  is © David (Vasillo), used by Zenith with his permission and not under the GPL. It was
  removed from this repository's entire history (`tools/upstream-exclude.txt`). The icon and
  thumbnail here are this fork's own.
- **Factorio.** Factorio and its graphics, sounds, fonts and prototype data are © Wube
  Software and are not part of this repository.

"Factorio" is a trademark of Wube Software. This is an unofficial fan project. Neither Wube
nor the Zenith project made, endorsed or supports it.
