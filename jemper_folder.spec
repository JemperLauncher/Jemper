from PyInstaller.utils.hooks import collect_all

wv_datas, wv_bins, wv_hidden = collect_all('webview')

datas = wv_datas + [('web', 'web'), ('iconstandart.ico', '.'), ('logo.png', '.')]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=wv_bins,
    datas=datas,
    hiddenimports=wv_hidden + ['backend', 'customart', 'running', 'psutil', 'config', 'updater', 'steam_art', 'art_gen',
                               'finders', 'minecraft', 'games', 'discord_rpc', 'diskutils', 'library', 'settings',
                               'steam_scan', 'pypresence'],
    hookspath=[],
    runtime_hooks=[],
    excludes=['kivy', 'customtkinter'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='jemper',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=['icon.ico'],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name='jemper',
)
