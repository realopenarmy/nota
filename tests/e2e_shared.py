#!/usr/bin/env python3
"""End-to-end check of shared games against a running Nota server (not part of the pytest run).

Three players, each with their own state dir (= their own Nota bot), drive the real `nota` CLI.
Turn alerts go to a request capture: a local HTTP listener (--local, for `wrangler dev`) or the
test-only capture Worker (--capture URL --read-key K).

    NOTA_TEST_KEY=... python tests/e2e_shared.py --server http://127.0.0.1:8787 --local
    NOTA_TEST_KEY=... python tests/e2e_shared.py --server https://nota-server.<sub>.workers.dev \
        --capture https://nota-hooktest.<sub>.workers.dev --read-key ...
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TURN_S, GRACE_S = 8, 4
UA = "nota-e2e"  # Cloudflare refuses the default Python-urllib agent (error 1010)
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""), flush=True)
    return ok


class Hooks:
    """Collects webhook POSTs per player."""

    def __init__(self, args, run_id: str):
        self.args, self.run_id = args, run_id
        self.local: dict[str, list] = {}
        if args.local:
            hooks = self

            class H(http.server.BaseHTTPRequestHandler):
                def do_POST(self):
                    body = self.rfile.read(int(self.headers.get("content-length", 0))).decode()
                    hooks.local.setdefault(self.path.rsplit("/", 1)[-1], []).append(
                        {"auth": self.headers.get("authorization"), "body": body})
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"{}")

                def log_message(self, *a):
                    pass

            self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
            threading.Thread(target=self.srv.serve_forever, daemon=True).start()
            self.base = f"http://127.0.0.1:{self.srv.server_port}/h"
        else:
            self.base = args.capture.rstrip("/") + "/h"

    def url(self, who: str) -> str:
        return f"{self.base}/{self.run_id}-{who}"

    def events(self, who: str) -> list[dict]:
        if self.args.local:
            raw = self.local.get(f"{self.run_id}-{who}", [])
        else:
            req = urllib.request.Request(f"{self.url(who)}?k={self.args.read_key}", headers={"user-agent": UA})
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = json.loads(r.read())
        out = []
        for e in raw:
            body = json.loads(e["body"])
            out.append({"auth": e.get("auth"), "body": body, **body["nota_event"]})
        return out

    def wait(self, who: str, type_: str, n: int = 1, timeout: float = 20) -> list[dict]:
        end = time.time() + timeout
        while time.time() < end:
            got = [e for e in self.events(who) if e["type"] == type_]
            if len(got) >= n:
                return got
            time.sleep(0.5)
        return [e for e in self.events(who) if e["type"] == type_]

    def clear(self, who: str) -> None:
        if self.args.local:
            self.local.pop(f"{self.run_id}-{who}", None)
        else:
            req = urllib.request.Request(f"{self.url(who)}?k={self.args.read_key}", method="DELETE", headers={"user-agent": UA})
            urllib.request.urlopen(req, timeout=10).read()


class Player:
    def __init__(self, name: str, base: Path, server: str, env_extra: dict):
        self.name = name
        self.env = dict(os.environ, NOTA_STATE=str(base / name / "state"), NOTA_RENDERS=str(base / name / "renders"),
                        NOTA_SERVER=server, **env_extra)
        self.n = 0

    def nota(self, *args: str) -> dict:
        r = subprocess.run([str(ROOT / "bin" / "nota"), *args], env=self.env, capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise RuntimeError(r.stderr)
        return json.loads(r.stdout)

    def say(self, text: str) -> dict:
        self.n += 1
        return self.nota("say", "--chat", "main", "--player", self.name, "--msg", f"m{self.n}", text)

    def event(self, payload: dict) -> dict:
        return self.nota("event", "--chat", "main", json.dumps(payload))


def raw(server: str, path: str, body: dict, key: str | None = None) -> tuple[int, dict]:
    h = {"content-type": "application/json", "user-agent": UA}
    if key:
        h["x-nota-test-key"] = key
    req = urllib.request.Request(server + path, data=json.dumps(body).encode(), headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def invite_checks(server: str, key: str, hooks: "Hooks", ana: "Player", ben: "Player", dee: "Player",
                  run_id: str, rooms: list[str]) -> None:
    """Direct invites: Ben registers a handle, Ana invites it, Ben's webhook wakes, Ben types join."""
    bh, nobody = f"e2e{run_id}b", f"e2e{run_id}n"
    r = ben.nota("handle", "set", f"@{bh}")
    check("Ben registers his handle", r["status"] == "ok" and r["handle"] == f"@{bh}", str(r))
    r = dee.nota("handle", "set", bh)
    check("another Nota can't take a claimed handle", r["status"] == "taken", str(r))
    r = ben.nota("handle", "set", f"@{bh}")
    check("Ben can re-claim his own handle (same key)", r["status"] == "ok", str(r))
    r = ana.say("new shared game 5")
    code = r.get("room")
    rooms.append(code)
    check("Ana opens a 5-letter room; reply is 'Room <code> is open.' with the Invite a friend button", r["status"] == "shared_created" and r["message"].startswith("Room ") and " is open." in r["message"] and [b["label"] for b in r.get("buttons") or []] == ["Invite a friend"], str(r))
    r = ana.say(f"invite @{bh} @{nobody}")
    check("invite reply: sent + not set up with the code",
          r["status"] == "invited" and f"Invite sent to @{bh}." in r["message"]
          and f"@{nobody} hasn't turned on invites by handle yet" in r["message"] and f"Send them the code {code}." in r["message"], str(r))
    got = hooks.wait("Ben", "invited")
    check("Ben's webhook gets the invite event", len(got) == 1 and got[0]["room"] == code, str(got))
    if got:
        check("invite webhook carries Ben's Bearer key", got[0]["auth"] == "Bearer test-key-ben-123", str(got[0]["auth"]))
        r = ben.event(got[0]["body"])
        check("Ben's Nota says who invited him", r["status"] == "invited"
              and r["message"] == "Ana invited you to a shared game (5 letters). Type join to play.", str(r))
        r = ben.event(got[0]["body"])
        check("same invite event twice -> ignored", r["status"] == "ignored", str(r))
    forged = {"nota_event": {"v": 1, "type": "invited", "id": "inv-ZZZZ-forged", "room": "ZZZZ", "from": "Mallory", "handle": bh}}
    r = ben.event(forged)
    check("forged invite event -> ignored", r["status"] == "ignored", str(r))
    r = ben.say("invites")
    check("invites lists Ana's room", r["status"] == "invites" and code in r["message"] and "Ana" in r["message"], str(r))
    c1, b1 = raw(server, f"/handles/{bh}/invites", {"owner_key": "x" * 40})
    c2, b2 = raw(server, f"/handles/{nobody}/invites", {"owner_key": "x" * 40})
    check("wrong key and unclaimed handle look the same (401)", c1 == c2 == 401 and b1 == b2, f"{c1} {b1} / {c2} {b2}")
    r = ben.say("join")
    check("plain join accepts the newest invite", r["status"] == "shared_joined" and code in r["message"], str(r))
    check("Ana gets player_joined", bool(hooks.wait("Ana", "player_joined")), "")
    r = ben.say("invites")
    check("the accepted invite is gone", "No invites waiting" in r["message"], str(r))
    r = ana.say("start")
    check("round starts with Ana and Ben", r["status"] == "started", str(r))
    r = ana.say(f"invite @{nobody}")
    check("no invites during a round (code offered instead)", r["status"] == "rejected" and f"join {code}" in r["message"], str(r))
    r = ana.say("vote cancel")
    r = ben.say("vote cancel")
    check("round cancelled", r["status"] == "cancelled", str(r))
    r = ben.say(f"invite @{nobody}")
    check("any player can invite between rounds", r["status"] == "invited", str(r))
    replies = [ana.say(f"invite @{nobody}") for _ in range(8)]
    statuses = [x["status"] for x in replies]
    check("10 invites per room per hour, then a limit message",
          statuses[:7] == ["invited"] * 7 and statuses[7] == "rate_limited" and "Too many invites" in replies[7]["message"]
          and code in replies[7]["message"], str(replies[7]))
    r = ben.nota("handle", "clear")
    check("Ben releases his handle", r["status"] == "ok" and r["handle"] is None, str(r))
    r = dee.nota("handle", "set", bh)
    check("a released handle can be claimed again", r["status"] == "ok", str(r))
    dee.nota("handle", "clear")
    for p in (ana, ben):
        p.say("leave")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", required=True)
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--capture")
    ap.add_argument("--read-key")
    ap.add_argument("--only", choices=("invites",), help="run just one section")
    args = ap.parse_args()
    key = os.environ["NOTA_TEST_KEY"]
    server = args.server.rstrip("/")
    run_id = secrets.token_hex(3)
    hooks = Hooks(args, run_id)
    tmp = Path(tempfile.mkdtemp(prefix="nota-e2e-"))
    test_env = {"NOTA_TEST_KEY": key, "NOTA_TEST_TIMERS": f"{TURN_S},{GRACE_S},3600",
                "NOTA_TEST_SECRETS": "PLANT,CRANE,STONE"}
    ana, ben, cy = (Player(n, tmp, server, test_env) for n in ("Ana", "Ben", "Cy"))
    rooms: list[str] = []

    for p in (ana, ben, cy):
        r = p.nota("webhook", "set", "--url", hooks.url(p.name), "--key", f"Bearer test-key-{p.name.lower()}-123")
        check(f"webhook saved for {p.name}", r["status"] == "ok" and r["key"])

    if args.only == "invites":
        inv_env = dict(test_env, NOTA_TEST_TIMERS="300,60,3600")
        a2, b2, d2 = (Player(n, tmp / "inv", server, inv_env) for n in ("Ana", "Ben", "Dee"))
        for p in (a2, b2):
            p.nota("webhook", "set", "--url", hooks.url(p.name), "--key", f"Bearer test-key-{p.name.lower()}-123")
        invite_checks(server, key, hooks, a2, b2, d2, run_id, rooms)
        for rc in rooms:
            raw(server, f"/rooms/{rc}/_destroy", {}, key)
        fails = [n for n, ok, _ in RESULTS if not ok]
        print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed" + (f"; failed: {fails}" if fails else ""))
        return 1 if fails else 0

    # --- room, joins, lobby ---
    r = ana.say("new shared game")
    code = r.get("room")
    check("host creates room with a 4-char code", r["status"] == "shared_created" and code and len(code) == 4, str(r))
    rooms.append(code)
    r = ben.say(f"join {code.lower()}")
    check("Ben joins with lowercase code", r["status"] == "shared_joined", str(r))
    r = cy.say(f"join {code}")
    check("Cy joins", r["status"] == "shared_joined", str(r))
    j = hooks.wait("Ana", "player_joined", 2)
    check("host gets player_joined x2", len(j) == 2, str(j))
    check("webhook carries Bearer key", j and j[0]["auth"] == "Bearer test-key-ana-123", str(j[:1]))
    check("webhook body has context text", j and "context" in j[0]["body"], "")
    r = ana.event(j[0]["body"])
    check("nota event player_joined -> message", r["status"] == "player_joined" and "joined" in r["message"], str(r))
    r = ana.event(j[0]["body"])
    check("same event id twice -> ignored", r["status"] == "ignored", str(r))
    r = ana.event({"nota_event": {"v": 1, "id": "x-1", "type": "your_turn", "room": "ZZZZ"}})
    check("event for another room -> ignored", r["status"] == "ignored", str(r))
    r = ben.say("hello there everyone")
    check("chatter ignored in room", r["status"] == "ignored", str(r))
    r = ben.say("table")
    check("non-host lobby word waits for host", r["status"] == "waiting_for_host" and "Waiting for Ana to play the first word" in r["message"], str(r))
    r = ben.say("start")
    check("non-host can't start", r["status"] == "rejected" and "host" in r["message"], str(r))

    # --- round 1: turn order, out of turn, probe, wrong call, nudge, skip, win ---
    r = ana.say("start")
    check("host starts; Ana's turn first", r["status"] == "started" and "Your turn, Ana" in r["message"] and r["images"], str(r))
    gs = hooks.wait("Ben", "game_started")
    check("others get game_started", bool(gs) and bool(hooks.wait("Cy", "game_started")), "")
    r = ben.say("cat")
    check("out of turn -> polite reply, no clue", r["status"] == "not_your_turn" and "Ana" in r["message"] and "–" not in r["message"], str(r))
    r = ana.say("ant")
    check("Ana probes ANT (vs PLANT) -> 3-0, a clue uses the turn -> Ben", r["status"] == "probed" and "3\u20130" in r["message"] and "Ben's turn now" in r["message"], str(r))
    r = ana.say("cat")
    check("a second guess back to back is refused", r["status"] == "not_your_turn" and "Ben" in r["message"] and "\u2013" not in r["message"], str(r))
    r = ben.say("zzzq")
    check("non-word rejected without using the turn", r["status"] == "rejected", str(r))
    r = ben.say("ant")
    check("repeat word -> repeat, still Ben's turn", r["status"] == "repeat", str(r))
    t0 = time.time()
    yt = hooks.wait("Ben", "your_turn")
    check("Ben gets your_turn", len(yt) == 1, str(yt))
    r = ben.event(yt[-1]["body"])
    check("nota event your_turn -> 'Your turn' + board", r["status"] == "your_turn" and "Your turn, Ben" in r["message"] and r["images"], str(r))
    r = ana.say("lap")
    check("Ana now out of turn", r["status"] == "not_your_turn" and "Ben" in r["message"], str(r))
    nudge = hooks.wait("Ben", "one_minute_left", timeout=TURN_S + 15)
    check(f"Ben nudged after ~{TURN_S}s", bool(nudge), "")
    if nudge:
        el = nudge[0]["at"] / 1000 - t0
        check("nudge timing about right", TURN_S - 1.5 <= el <= TURN_S + 8, f"{el:.1f}s")
        r = ben.event(nudge[0]["body"])
        check("nota event one_minute_left -> message", r["status"] == "one_minute_left" and "1 min left" in r["message"], str(r))
    skipped = hooks.wait("Ben", "turn_skipped", timeout=GRACE_S + 15)
    check(f"Ben skipped after ~{TURN_S + GRACE_S}s", bool(skipped), "")
    if skipped:
        el = skipped[0]["at"] / 1000 - t0
        check("skip timing about right", TURN_S + GRACE_S - 1.5 <= el <= TURN_S + GRACE_S + 8, f"{el:.1f}s")
        r = ben.event(skipped[0]["body"])
        check("nota event turn_skipped -> message", r["status"] == "turn_skipped" and "skipped" in r["message"], str(r))
    yc = hooks.wait("Cy", "your_turn")
    check("Cy gets your_turn after the skip", bool(yc) and yc[-1].get("after_skip") == "Ben", str(yc))
    if yc:
        r = cy.event(yc[-1]["body"])
        check("Cy's turn message mentions Ben ran out of time", "Ben ran out of time" in r["message"], str(r))
    if nudge:
        r = ben.event(nudge[0]["body"] | {"nota_event": nudge[0]["body"]["nota_event"] | {"id": "replayed-1"}})
        check("stale one_minute_left (no longer his turn) is not a 1-min warning", r["status"] in ("ignored", "catch_up") and "1 min left" not in r["message"], str(r))
    r = cy.say("plant")
    check("Cy calls PLANT -> wins", r["status"] == "won" and "+1 pt" in r["message"] and r["images"], str(r))
    go = hooks.wait("Ana", "game_over")
    check("others get game_over", bool(go) and go[0]["winner"] == "Cy" and go[0]["word"] == "PLANT", str(go))
    check("winner gets no game_over wake for own win", not hooks.events("Cy") or not [e for e in hooks.events("Cy") if e["type"] == "game_over"], "")
    if go:
        r = ana.event(go[0]["body"])
        check("nota event game_over -> winner card", r["status"] == "game_over" and "Cy called it" in r["message"] and r["images"], str(r))
    r = ana.say("scores")
    check("room scores", r["status"] == "scores" and "Cy  1 pt" in r["message"], str(r))
    r = ana.say("board")
    check("board after the round shows the word", "PLANT" in r["message"], str(r))

    # --- round 2: cancel vote ---
    r = ana.say("start")
    check("round 2 starts", r["status"] == "started", str(r))
    r = ana.say("vote cancel")
    check("1 vote of 2 needed", r["status"] == "vote_recorded" and "1 of 2" in r["message"], str(r))
    r = ben.say("vote cancel")
    check("2nd vote passes, word shown", r["status"] == "cancelled" and "CRANE" in r["message"] and r["images"], str(r))
    go = hooks.wait("Cy", "game_over", 1)
    check("Cy gets game_over (cancelled)", len(go) == 1 and go[-1]["status"] == "cancelled", str(go))

    # --- leave ---
    r = cy.say("leave")
    check("Cy leaves", r["status"] == "left", str(r))
    pl = hooks.wait("Ana", "player_left")
    check("others get player_left", bool(pl) and pl[0]["left"] == "Cy", str(pl))
    r = cy.say("table")
    check("after leaving, Cy's lone word is solo again (ignored, no solo game)", r["status"] == "ignored", str(r))
    r = ana.say("start")
    check("round 3 with 2 players", r["status"] == "started", str(r))
    r = ana.say("leave")
    check("host leaves mid-game", r["status"] == "left", str(r))
    go = hooks.wait("Ben", "game_over", 2)
    check("Ben gets game_over (abandoned)", go and go[-1]["status"] == "abandoned", str(go[-1:] if go else go))
    r = ben.say("board")
    check("Ben is host now and sees the word", "Ben plays a word" in r["message"] and "STONE" in r["message"], str(r))
    r = ben.say("leave")
    check("last player leaves -> room closes", r["status"] == "left", str(r))
    c, b = raw(server, f"/rooms/{code}/join", {"name": "Late"}, key)
    check("closed room can't be joined", c == 404, str(b))

    # --- host's first word starts the round ---
    r = ana.say("new shared game 5")
    code5 = r.get("room")
    rooms.append(code5)
    check("create says how to start once a friend joins", r["status"] == "shared_created" and "5 letters. Once a friend joins, type start or just play your first word." in r["message"] and r["message"].split("\n")[0].endswith(" Type family for a family-friendly game."), str(r))
    r = ana.say("table")
    check("host alone is asked to invite a friend", r["status"] == "waiting_for_friend" and "Waiting for a friend to join" in r["message"] and "invite @handle" in r["message"] and code5 in r["message"], str(r))
    r = ben.say(f"join {code5}")
    check("joiner waits for the host's first word", r["status"] == "shared_joined" and "Waiting for Ana to play the first word" in r["message"], str(r))
    r = ben.say("table")
    check("non-host word in a ready lobby waits for the host", r["status"] == "waiting_for_host" and "Waiting for Ana to play the first word" in r["message"], str(r))
    r = ana.say("zzzq")
    check("invalid first word does not start", r["status"] == "rejected" and "isn't in my word list" in r["message"] and not r.get("images"), str(r))
    r = ana.say("board")
    check("room stays in the lobby after an invalid first word", "Play the first word to start" in r["message"], str(r))
    started_before = len([e for e in hooks.events("Ben") if e["type"] == "game_started"])
    r = ana.say("ant")
    check("host word starts the round and counts as a guess", r["status"] == "probed" and "Everyone's in" in r["message"] and "ANT" in r["message"] and "3\u20130" in r["message"] and "turn now" in r["message"] and r["images"], str(r))
    gs = hooks.wait("Ben", "game_started", n=started_before + 1)
    check("friend gets a wake after the host's opening word", len(gs) >= started_before + 1, str(gs))
    if gs:
        ev = ben.event(gs[-1]["body"])
        check("opening wake includes the first guess", ev["status"] == "game_started" and "Everyone's in" in ev["message"] and "ANT" in ev["message"] and ev["images"], str(ev))
    r = ana.say("vote cancel")
    r = ben.say("vote cancel")
    check("opening round can still be cancelled", r["status"] == "cancelled", str(r))
    r = ana.say("fast")
    check("fast in the lobby sets 2-min turns", r["status"] == "pace_set" and "Fast turns are on" in r["message"], str(r))
    r = ana.say("cat")
    check("host word starts the next round", r["status"] == "probed" and "round 2" in r["message"] and "CAT" in r["message"] and r["images"] and "Everyone's in" not in r["message"], str(r))
    r = ana.say("vote cancel")
    r = ben.say("vote cancel")
    r = ana.say("start 5 fast")
    check("start 5 fast still works", r["status"] == "started" and "2 min turns" in r["message"] and "5 letters" in r["message"], str(r))
    r = ana.say("leave")
    r = ben.say("leave")

    # --- max players ---
    c, b = raw(server, "/rooms", {"name": "Host"}, key)
    code2 = b.get("code")
    rooms.append(code2)
    codes = [raw(server, f"/rooms/{code2}/join", {"name": "P"}, key)[0] for _ in range(8)]
    check("8 players max (7 joins ok, 8th refused)", codes[:7] == [201] * 7 and codes[7] == 409, str(codes))

    # --- secret never leaks while active; names deduped ---
    c, b = raw(server, "/rooms", {"name": "Dup"}, key)
    code3, tok = b["code"], b["token"]
    rooms.append(code3)
    c, b2 = raw(server, f"/rooms/{code3}/join", {"name": "dup", "webhook": "https://example.invalid/x", "key": "k" * 20}, key)
    check("duplicate name gets a suffix", b2["state"]["you"] == "dup 2", str(b2.get("state", {}).get("you")))
    raw(server, f"/rooms/{code3}/start", {"token": tok}, key)
    c, b = raw(server, f"/rooms/{code3}/state", {"token": tok}, key)
    blob = json.dumps(b)
    check("state never includes the secret or anyone's webhook", b["state"]["status"] == "active" and "example.invalid" not in blob and "secret" not in blob, "")
    c, b = raw(server, f"/rooms/{code3}/join", {"name": "x", "webhook": "http://insecure.example/x"}, key) if not args.local else (400, {})
    check("non-https webhook refused", c == 400, str(b))
    c, b = raw(server, f"/rooms/{code3}/state", {"token": "nope" * 8}, key)
    check("bad token refused", c == 401, str(b))

    # --- rate limit ---
    codes = [raw(server, f"/rooms/{code3}/state", {"token": tok}, key)[0] for _ in range(32)]
    check("30 requests/min per player, then 429", 429 in codes and codes.count(200) <= 30, str(codes[-5:]))

    # --- idle expiry ---
    c, b = raw(server, "/rooms", {"name": "Idle", "test": {"idle_s": 6}}, key)
    code4, tok4 = b["code"], b["token"]
    time.sleep(12)
    c, b = raw(server, f"/rooms/{code4}/state", {"token": tok4}, key)
    check("idle room expires", c == 404 and b.get("status") == "no_room", f"{c} {b}")

    # --- cleanup ---
    for rc in rooms:
        raw(server, f"/rooms/{rc}/_destroy", {}, key)
    for p in ("Ana", "Ben", "Cy"):
        try:
            hooks.clear(p)
        except Exception:
            pass
    fails = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} checks passed" + (f"; failed: {fails}" if fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
