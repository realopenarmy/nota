#!/usr/bin/env python3
"""End-to-end latency of `nota say` as a cold process. Usage: tools/bench.py [N]
BENCH_COLD=1 skips the paper pre-draw; BENCH_PREFIX=1 sends "probe WORD"."""
import os, subprocess, sys, tempfile, time, shutil
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
tmp = tempfile.mkdtemp(prefix="nota-bench-")
env = dict(os.environ, NOTA_STATE=tmp + "/s", NOTA_RENDERS=tmp + "/r")
def say(player, text, secret=None):
    t = time.perf_counter()
    args = [str(ROOT / "bin/nota"), "say", "--chat", "bench", "--player", player, text]
    subprocess.run(args, env=env, capture_output=True, check=True)
    return time.perf_counter() - t
def new():
    subprocess.run([str(ROOT / "bin/nota"), "new", "--chat", "bench", "--player", "A", "--secret", "planet"],
                   env=env, capture_output=True, check=True)
if not os.environ.get("BENCH_COLD"):  # default: as installed (install.sh pre-draws the paper)
    subprocess.run([str(ROOT / "bin/nota"), "warm"], env=env, capture_output=True, check=True)
t0 = time.perf_counter(); new(); print(f"first call (new game): {time.perf_counter()-t0:.2f}s")
words = ["stone", "plan", "table", "plate", "cane", "lane", "net", "tan", "ale", "pen", "tale", "lean"]
words = [("probe " if os.environ.get("BENCH_PREFIX") else "") + w for w in words]
ts = [say("B", w) for w in words[:N]]
print("guess latencies:", " ".join(f"{x:.2f}" for x in ts), f"| median {sorted(ts)[len(ts)//2]:.2f}s")
t = [say("B", "nice one lol") for _ in range(3)]; print(f"ignored chatter: {min(t):.2f}s")
t = [say("B", "scores") for _ in range(3)]; print(f"scores: {min(t):.2f}s")
shutil.rmtree(tmp)
