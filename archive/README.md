# Archive

These builds are no longer maintained. They stay in the repo so that the work
can be read and rebuilt. The game now ships as one HTML file, made from the
Godot project in [`../web/`](../web/). The main
[README](../README.md#play) links the page and the download.

| Item | What it was | Last published build |
|---|---|---|
| [`macos/`](macos/) | The Swift + SceneKit port: the first full rebuild, and the code that the Godot port was translated from, file by file | `Cannonballs-macOS.dmg` on the [v1.0 release](https://github.com/CannonballsResurrection/Cannonballs-Resurrection/releases/tag/v1.0) |
| Windows desktop build | The same Godot project as the browser build, exported as `Cannonballs.exe` | `Cannonballs-Windows.zip` on the v1.0 release |
| [`publish-native.sh`](publish-native.sh) | Built the two installers and uploaded them to the latest release | none |

Both installers are unsigned, so Gatekeeper and SmartScreen show a warning
before the first start.

## macOS port

It still builds, from this folder:

```sh
cd archive/macos && swift run -c release
```

`archive/macos/tools/make_dmg.sh` makes the `.dmg`. It also refreshes the
installed copies of the app that the script names, so read it before you run
it.

## Windows desktop build

The Godot project is not in the archive, because the browser build comes from
it. It is in [`../web/`](../web/) (the folder had the name `windows/` until
2026-12-18). Only the desktop export stopped. `archive/package_win.sh` still
makes it from that project, with the "Windows Desktop" export preset.
Known issue when it was archived: after you enter a game, the screen can
garble and show the main menu. A restart of the app clears it.
