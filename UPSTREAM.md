# Upstream (Zenith)

This repository is a fork of the bridge mod from
[Zenith](https://github.com/Zenith-3D-Team/Zenith). Zenith doesn't accept pull requests or
feature requests, and we respect that. We don't send any. If a bug reproduces in *unmodified*
Zenith, it may be reported on Zenith's issue tracker.

## How upstream is tracked

- **`upstream` branch:** a read-only, filtered copy of Zenith's history. It holds only the
  bridge-relevant paths, renamed into our layout (`tools/upstream-paths.txt`), minus files we
  must not redistribute (`tools/upstream-exclude.txt`). Zenith's release tags appear as
  `upstream/vX.Y.Z`.
- **`tools/sync-upstream.sh`:** refreshes `upstream` and its tags. It never touches `main`.
  Filtering is deterministic, so shared history keeps the same commit IDs between runs.
  - Changing either paths file rewrites every upstream commit ID. Avoid doing that.
  - If it has to happen, merge the old and new `upstream` with `git merge -s ours`, and note
    it below.

## Adopting changes (always opt-in)

Nothing from upstream reaches `main` automatically. To adopt something:

1. Run `tools/sync-upstream.sh`, then review it with `git log main..upstream` and
   `git diff main...upstream`.
2. On a branch, either merge a chosen upstream commit (taking everything up to it) or
   cherry-pick individual commits.
3. Revert anything unwanted in the same branch, and say why.
4. Run the test suites.
5. Record the decision below, including what was declined and why.

The fork must stand on its own: we may never adopt another upstream change.

## Log

| Date | Upstream | Zenith commit | Decision | Notes |
|---|---|---|---|---|
| 2026-11-26 | `upstream/v0.3.0` (`295b5fb`) | `e91eec2` | Forked | Initial base. |
