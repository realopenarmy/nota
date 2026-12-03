import os
from pathlib import Path

HOME = Path(os.environ.get("NOTA_HOME", Path(__file__).resolve().parent.parent))
DATA = HOME / "data"
FONTS = HOME / "fonts"


def state_dir() -> Path:
    return Path(os.environ.get("NOTA_STATE", HOME / "state"))


def renders_dir() -> Path:
    return Path(os.environ.get("NOTA_RENDERS", HOME / "renders"))
