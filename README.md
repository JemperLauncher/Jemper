# JEMPER 0.3.1-beta

Game launcher: Roblox, Minecraft, Steam and your own games.

## Run
```
pip install -r requirements.txt
python main.py
```
Build an exe: `pip install kivy_deps.sdl2 kivy_deps.glew`, then `pyinstaller jemper.spec`.

## Features
- Every game is a card with a banner and icon; click it to open the game page (Esc goes back).
- Banners, headers and icons come from the Steam CDN and are cached in `%LOCALAPPDATA%\Jemper\art`.
  Custom games are matched to Steam by name (or enter an AppID in Edit).
- Minecraft: "Open folder" menu (saves, mods, resourcepacks, shaderpacks, screenshots, logs, config, versions),
  custom .minecraft and launcher paths, installed versions, RAM setting (-Xmx in the launcher profile, backed up first).
- Update check on startup against GitHub Releases, with a "Update found" banner.
- Running games: PLAY turns into CLOSE GAME while the game is running (needs psutil); cards show "Running".
- Discord Rich Presence (assets: `jemper`, `roblox_icon`, `minecraft_icon`).

## Releasing updates
1. Set `GITHUB_REPO = "owner/repo"` in `config.py` (the repository must be public).
2. Build the new version with a higher `APP_VERSION` in `config.py`.
3. On GitHub: Releases -> Draft a new release -> tag `v0.4.0-beta` (higher than the version users run),
   attach `jemper.exe` or a `.zip`, publish.
4. Users on an older version see the banner; "Download" opens the attached file (or the release page).
