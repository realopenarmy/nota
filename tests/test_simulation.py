"""End-to-end: run tools/simulate.py (3-player game, cancel vote, long game) into a temp dir."""
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def test_simulation_end_to_end(tmp_path):
    env = dict(os.environ, NOTA_SAMPLES=str(tmp_path / "samples"), NOTA_STATE=str(tmp_path / "state"), NOTA_IMAGE_FORMAT="jpg")
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "simulate.py")], env=env, capture_output=True,
                         text=True, check=True).stdout
    assert "@alex called it: PLANET! +28 points" in out
    assert "Vote passed (2 of 2). The word was GARDEN." in out
    assert "Only players in this game can vote" in out
    assert "XQZT isn't in my word list." in out and "PLANETS is too long" in out
    assert "probe" not in out.lower().replace("probed", "")  # nobody types the old keyword here
    r = tmp_path / "samples" / "renders"
    pngs = [p for p in r.rglob("*.*") if p.suffix in (".png", ".jpg") if "_cache" not in p.parts]
    names = {p.name for p in pngs}
    assert {"g1-winner.jpg", "g1-cancelled.jpg", "g1-board-15.jpg"} <= names
    from nota import render as nota_render
    for p in pngs:
        with Image.open(p) as im:
            if "board" in p.name:
                assert im.width == nota_render.BOARD_W
                assert im.height <= nota_render.MAX_PAPER_H
            else:
                assert im.width == 1080
    assert (tmp_path / "samples" / "avatar.png").exists()
