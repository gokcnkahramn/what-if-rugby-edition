# PyInstaller spec for "What If Rugby Edition".
#
# Build with:  pyinstaller rugby_sim.spec
# Output:      dist/RugbyEdition/RugbyEdition.exe  (onedir build - see the
#              module docstring notes in DISTRIBUTION.md for why onedir
#              rather than onefile was chosen)
#
# Bundles rugby_sim/web (the entire frontend - HTML/JS/CSS/logos/sfx) and
# rugby_sim/data (the committed CSV/MD reference data under data/sport_eden_elo
# and data/sources - NOT data/cache, which is a runtime-populated, gitignored
# fetch cache the app already knows how to rebuild on first run) as data
# files, since webapp_state.py's `_web_dir()` and the data-loading modules
# resolve paths relative to `os.path.dirname(__file__)` - PyInstaller's
# default module-extraction layout preserves that same relative structure,
# so no path-resolution code changes were needed in the app itself.
import os

from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

datas = [
    ("rugby_sim/web", "rugby_sim/web"),
    ("rugby_sim/data/sport_eden_elo", "rugby_sim/data/sport_eden_elo"),
    ("rugby_sim/data/sources/ATTRIBUTE_MAPPING.md", "rugby_sim/data/sources"),
]

# `rugby_sim/data/national_teams/__init__.py` builds `POOLS` via
# `pkgutil.iter_modules(__path__)` - real auto-discovery, not a hand-written
# import list, so none of these per-union files (`england.py`, `france.py`,
# ...) are ever statically `import`ed anywhere in the source. PyInstaller's
# own import analysis only bundles what it can see via static imports, so
# without this the whole package came up EMPTY in a frozen build (confirmed:
# `/api/unions` returned `[]`) - every national pool silently missing, not
# an error, just empty, so this is easy to miss without actually running the
# built EXE. `collect_submodules` force-includes every submodule AND makes
# `pkgutil.iter_modules` able to enumerate them from inside the frozen
# bundle (PyInstaller's own frozen importer supports this specifically for
# explicitly-collected packages).
hiddenimports = collect_submodules("rugby_sim.data.national_teams")

a = Analysis(
    ["rugby_sim_launcher.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RugbyEdition",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="RugbyEdition",
)
