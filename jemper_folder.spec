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
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='jemper',
    console=False,
    icon=['icon.ico'],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    *[Tree(p) for p in (sdl2.dep_bins + glew.dep_bins)],
    name='jemper',
)
