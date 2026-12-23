# JEMPER 0.6.0-beta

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
- Custom logo and banner for every game (Appearance block on the game page). A custom image replaces the Steam one and deletes the cached Steam file; Reset restores Steam art.
- Favorites, sorting, accent color and Behavior settings.
- Update check on startup against GitHub Releases, with a "Update found" banner.
- Running games: PLAY turns into CLOSE GAME while the game is running (needs psutil); cards show "Running".
- Discord Rich Presence (assets: `jemper`, `roblox_icon`, `minecraft_icon`).

## Releasing updates
1. Set `GITHUB_REPO = "owner/repo"` in `config.py` (the repository must be public).
2. Build the new version with a higher `APP_VERSION` in `config.py`.
3. On GitHub: Releases -> Draft a new release -> tag `v0.4.0-beta` (higher than the version users run),
   attach `jemper.exe` or a `.zip`, publish.
4. Users on an older version see the banner; "Download" opens the attached file (or the release page).


## Releasing without a PC

The workflow in `.github/workflows/build.yml` builds the single-file exe and the installer on GitHub's Windows runners and attaches them to the release. From a phone: open the repository in the GitHub app or in a browser, choose Releases, Draft a new release, type a tag such as `v1.0.0`, write the notes and publish. After a few minutes `Jemper-1.0.0.exe` and `Jemper-Setup-1.0.0.exe` appear in the release assets. The version inside the app is taken from the tag. To rebuild an existing release, run the workflow manually from the Actions tab and enter its tag.

## 0.6.0-beta

- New Year mode (Settings, Appearance): falling snow, a garland, a tree and a Santa hat on the logo, automatic from December 15 to January 10.
- Ctrl+K command palette for games, pages and actions.

- Ely.by sign-in (authlib-injector is downloaded automatically), account import from Legacy Launcher / official launcher profile files, and glass effects pause automatically while Jemper is minimized, in the tray or behind a running game.

- Completely redesigned interface: a floating glass navigation capsule (left, right, top or bottom), a home screen with a featured game, quick tiles and rails, grouped settings lists and new cards. Backend logic and all settings are unchanged.

- The whole interface is now HTML/CSS/JS (folder `web/`) shown in a native window through pywebview (needs the Microsoft WebView2 runtime, already present on Windows 10/11)
- The Python side lives in `backend.py` and is exposed to the page as an API; the Kivy splash was replaced by a built-in loading screen
- Several Steam library folders: add as many as you want in Settings > Library, or find them on every drive automatically
- Liquid glass look: the window is tinted by the artwork of your current game, panels are real frosted/refracting glass (Settings > Appearance > Glass effect: Liquid, Refractive, Frosted or Flat for slower PCs)
- Refractive mode bends the picture at panel edges like a real glass lens (Snell's-law refraction map, colour fringe along the rim and an edge highlight, the same optics as the reference project); inspired by https://github.com/millkivey/liquid-glass (MIT)
- Refractive mode has its own full settings (edge width, bend strength, color fringe, frost, saturation, brightness, light direction, highlight, tint, button press size); buttons grow like on iOS when you hold them; dialog background blur and brightness are adjustable
- Themes, accent color, card size, corners, interface scale, compact sidebar and animations now apply instantly, no restart
- Discord RPC connection fix on Windows and automatic reconnect

- Update check also notices a changed release: same version, but the description or files on GitHub were edited or re-uploaded (the app remembers the release it saw first and compares)

Run from source: `pip install -r requirements.txt` then `python main.py`
Build: `pyinstaller jemper.spec` (single exe) or `pyinstaller jemper_folder.spec` and Inno Setup `installer.iss`
