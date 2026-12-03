#!/usr/bin/env python3
"""End-to-end simulation through the CLI layer: a 3-player game, a cancel vote, and a long game.
Writes images to samples/ (or $NOTA_RENDERS). Prints each reply."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path(os.environ.get("NOTA_SAMPLES", ROOT / "samples"))
os.environ.setdefault("NOTA_STATE", tempfile.mkdtemp(prefix="nota-sim-"))
os.environ["NOTA_RENDERS"] = str(OUT / "renders")

from nota import cli, render  # noqa: E402

T = 1_800_000_000.0
log = []


def say(chat, player, text, dt):
    parsed = cli.parse(text)
    if not parsed:
        log.append(f"[{chat}] {player}: {text}\n    -> ignored")
        return None
    cmd, word = parsed
    r = cli.run(cmd, chat, player, word, now=T + dt, msg_id=f"{chat}-{dt}-{player}",
                secret={"sim": "PLANET", "vote": "GARDEN", "long": "CHAMPIONS"}.get(chat))
    log.append(f"[{chat}] {player}: {text}\n    -> {r['status']}: {r['message']}  {r['images']}")
    return r


def main():
    shutil.rmtree(OUT / "renders", ignore_errors=True)
    # 1. full 3-player game
    say("sim", "@mina", "new game", 0)
    for i, (p, t) in enumerate([("@mina", "stone"), ("@alex", "plan"), ("@sam", "table"),
                                ("@mina", "nice one lol"), ("@mina", "plate"), ("@alex", "cane"),
                                ("@sam", "planets"), ("@sam", "xqzt"), ("@alex", "new game"),
                                ("@sam", "planer"), ("@mina", "plan")], 1):
        say("sim", p, t, i * 20)
    win = say("sim", "@alex", "planet", 400)
    assert win["status"] == "won" and win["points"] == 28
    # 2. cancel vote with one player gone quiet
    say("vote", "@mina", "new game", 0)
    for i, (p, t) in enumerate([("@mina", "tea"), ("@alex", "rag"), ("@sam", "den"),
                                ("@kim", "stop")], 1):
        say("vote", p, t, i * 10)
    say("vote", "@mina", "grand", 700)    # @alex, @sam, @kim now idle > 10 min ...
    say("vote", "@sam", "range", 710)     # ... @sam comes back
    say("vote", "@lurker", "vote cancel", 720)  # never played: rejected
    r = say("vote", "@mina", "vote cancel", 730)
    assert r["status"] == "vote_recorded" and r["needed"] == 2
    r = say("vote", "@sam", "vote cancel", 740)
    assert r["status"] == "cancelled" and r["word"] == "GARDEN"
    # 3. long game: 9 letters, 15 guesses -> board shows the latest rows (older ones are noted)
    say("long", "@ana", "new game", 0)
    words = ["cat", "dog", "map", "chip", "camp", "champ", "pianos", "onions", "scoops", "champion",
             "machine", "sponsor", "mansion", "chimps", "phonics"]
    players = ["@ana", "@ben", "@chloe_the_very_long_name", "@dev"]
    for i, w in enumerate(words):
        r = say("long", players[i % 4], w, 10 + i)
    say("long", "@dev", "board", 60)
    sc = say("sim", "@x", "scores", 999)
    print("\n".join(log))
    print(sc["message"])
    render.render_avatar(OUT / "avatar.png")


if __name__ == "__main__":
    main()
