from PyInstaller.utils.hooks import collect_data_files
from kivy_deps import sdl2, glew

datas = collect_data_files('customtkinter') + [('iconstandart.ico', '.'), ('logo.png', '.')]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['ui_settings', 'customart', 'running', 'psutil', 'config', 'updater', 'steam_art', 'art_gen', 'finders', 'minecraft', 'games',
                   'theme', 'ui_pages', 'discord_rpc', 'diskutils', 'library', 'settings',
                   'steam_scan', 'translations'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    *[Tree(p) for p in (sdl2.dep_bins + glew.dep_bins)],
    [],
    name='jemper',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['icon.ico'],
)
