# The game as a folder with a RugbyEdition.exe in it, for computers without Python:
#
#     pyinstaller rugby_sim.spec        ->  dist/RugbyEdition/
#
# Start the game once before that and let it work out every squad (the first start after a
# change of the code in rugby_sim/data takes a few minutes for it). They are packed as well.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

sys.path.insert(0, SPECPATH)
from rugby_sim.data.sources.kept_on_disk import _FOLDER as SQUADS

block_cipher = None

# Files that modules read from the folder they are in. The layout stays the same.
datas = [(path, path if Path(path).is_dir() else str(Path(path).parent)) for path in (
    "rugby_sim/web",
    "rugby_sim/data/sport_eden_elo",
    "rugby_sim/data/birth_dates",
    "rugby_sim/data/classics/six_nations_lineups.csv",
    "rugby_sim/data/sources/ATTRIBUTE_MAPPING.md",
)]

# What a new computer would have to download and work out for hours (rugby_sim/shipped_data.py).
# By name, because saved games are in the same folder, and so are 250 MB of player pages that
# only matter for working out a squad.
CACHE = Path("rugby_sim/data/cache")
for name in ("competition", "dates", "dates_by_season", "rugby08_dataset", "rugby_data_repo", "team", "weather", "wikipedia"):
    if any((CACHE / name).glob("*")):
        datas.append((str(CACHE / name), f"shipped_cache/{name}"))
if (CACHE / "_file_tree.json").exists():
    datas.append((str(CACHE / "_file_tree.json"), "shipped_cache"))
if SQUADS.is_dir():
    datas.append((str(SQUADS), f"shipped_cache/prepared/{SQUADS.name}"))
else:
    print("NOTE: no finished squads to pack. Start the game once before you build it.")

# `national_teams/__init__.py` looks for its modules by itself, so PyInstaller can't see them.
hiddenimports = collect_submodules("rugby_sim.data.national_teams")

# Pandas can do more where these are installed. The game needs nothing of it, and they are large.
not_needed = ["IPython", "black", "cryptography", "fsspec", "matplotlib", "psutil", "pytest", "scipy", "setuptools", "tkinter", "zmq"]

a = Analysis(
    ["rugby_sim_launcher.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=not_needed,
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
