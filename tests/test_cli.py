import json
import subprocess
import sys
import threading
from pathlib import Path

from PIL import Image

from nota import cli
from nota.cli import parse

ROOT = Path(__file__).resolve().parent.parent


def test_parse():
    assert parse("new game") == ("new", None)
    assert parse("New Game!") == ("new", None)
    assert parse("new game 5") == ("new", "5")
    assert parse("new 8") == ("new", "8")
    assert parse("new shared game") == ("shared_new", None)
    assert parse("new shared game 6") == ("shared_new", "6")
    assert parse("new shared 4") == ("shared_new", "4")
    assert parse("vote cancel") == ("vote", None)
    assert parse("scores") == ("scores_bare", None) and parse("show scores") == ("scores", None)
    assert parse("rules") == ("rules_bare", None) and parse("show rules") == ("rules", None)
    assert parse("help") == ("help_bare", None) and parse("?") == ("help", None) and parse("commands") == ("help", None)
    assert parse("Help!") == ("help_bare", None) and parse("commands?") == ("help", None)
    assert parse("guide") == ("guide_bare", None)
    assert parse("Guide!") == ("guide_bare", None)
    assert parse("how to play") == ("guide", None)
    assert parse("How-to-play?") == ("guide", None)
    assert parse("the guide") is None
    assert parse("guidebook") == ("bare", "guidebook")
    # a lone word is a (bare) guess, punctuation and case don't matter
    assert parse("stone") == ("bare", "stone")
    assert parse("  Stone?! ") == ("bare", "Stone")
    # old prefixes still work, silently
    assert parse("probe stone") == ("guess", "stone")
    assert parse("CALL Planet") == ("guess", "Planet")
    # chatter that is not a single word is not for Nota
    for chatter in ("nice one lol", "I think it's planet", "hello there",
                    "12345", "st0ne", "caf\u00e9", ""):
        assert parse(chatter) is None, chatter


def say(chat, player, text, now, msg_id=None):
    parsed = parse(text)
    if parsed is None:
        return {"status": "ignored"}
    cmd, word = parsed
    return cli.run(cmd, chat, player, word, now=now, msg_id=msg_id)


def test_bare_word_is_a_guess_and_full_length_is_a_call():
    cli.run("new", "w", "@a", now=1, secret="PLANET")
    r = say("w", "@a", "stone", 2)
    assert r["status"] == "probed" and r["message"] == "@a \u00b7 STONE 3\u20132" and r["image"]
    r = say("w", "@a", "planer", 3)
    assert r["status"] == "wrong_call" and (r["a"], r["b"]) == (5, 5)
    r = say("w", "@b", "planet!", 4)
    assert r["status"] == "won" and r["points"] == 1 and r["winner"] == "@b"


def test_old_probe_and_call_prefixes_still_work():
    cli.run("new", "o", "@a", now=1, secret="PLANET")
    assert say("o", "@a", "probe stone", 2)["message"] == "@a \u00b7 STONE 3\u20132"
    assert say("o", "@a", "call plan", 3)["status"] == "probed"  # shorter than the board: just a clue
    assert say("o", "@a", "call planet", 4)["status"] == "won"


def test_non_words_and_long_words_get_short_replies():
    cli.run("new", "n", "@a", now=1, secret="PLANET")
    r = say("n", "@a", "zzqxk", 2)
    assert r["status"] == "rejected" and r["message"] == "ZZQXK isn't in my word list." and not r["images"]
    r = say("n", "@a", "planets", 3)
    assert r["status"] == "rejected" and r["message"] == "PLANETS is too long. The board has 6 letters."
    assert cli.run("board", "n", None)["message"].startswith("6 letters, 0 guesses so far")


def test_chatter_and_idle_words_stay_quiet():
    # no game running: a lone word is just talk
    assert say("q", "@a", "hello", 1)["status"] == "ignored"
    assert say("q", "@a", "thanks!", 2)["status"] == "ignored"
    cli.run("new", "q", "@a", now=3, secret="PLANET")
    assert say("q", "@a", "nice one lol", 4)["status"] == "ignored"
    assert say("q", "@a", "lol", 5)["status"] == "ignored"  # not a word, but chatter
    assert say("q", "@a", "hahaha", 6)["status"] == "ignored"
    assert cli.run("board", "q", None)["message"].startswith("6 letters, 0 guesses so far")
    # a real word that is also chatter-ish still counts as a guess
    assert say("q", "@a", "wow", 7)["status"] == "probed"


def test_commands_beat_guesses():
    cli.run("new", "c", "@a", now=1, secret="PLANET")
    assert say("c", "@a", "board", 2)["status"] == "disambiguate" and say("c", "@a", "show board", 2)["status"] == "board"
    assert say("c", "@a", "scores", 3)["status"] == "disambiguate" and say("c", "@a", "show scores", 3)["status"] == "scores"
    assert say("c", "@a", "help", 4)["status"] == "disambiguate" and say("c", "@a", "show help", 4)["status"] == "help"
    assert say("c", "@a", "new", 5)["status"] == "probed" and say("c", "@a", "new game", 5)["status"] == "game_active"


def test_idempotent_msg_ids():
    a = cli.run("new", "chat1", "@a", now=1000, msg_id="m1", secret="PLANET")
    b = cli.run("new", "chat1", "@a", now=1001, msg_id="m1", secret="CAT")
    assert b["duplicate"] and b["status"] == a["status"] == "started"
    p1 = cli.run("guess", "chat1", "@a", "stone", now=1002, msg_id="m2")
    p2 = cli.run("guess", "chat1", "@a", "stone", now=1003, msg_id="m2")
    assert p1["status"] == "probed" and p2["duplicate"]
    assert cli.run("board", "chat1", None)["message"].startswith("6 letters, 1 guess ")


def test_concurrent_probes_all_recorded():
    cli.run("new", "chatc", "@a", now=1000, secret="PLANET")
    words = ["stone", "plan", "table", "plate", "cane", "lane", "tan", "net"]
    errs = []

    def go(i, w):
        try:
            cli.run("guess", "chatc", f"@p{i}", w, now=1000 + i, msg_id=f"x{i}")
        except Exception as e:  # pragma: no cover
            errs.append(e)

    ts = [threading.Thread(target=go, args=(i, w)) for i, w in enumerate(words)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs
    assert cli.run("board", "chatc", None)["message"].startswith(f"6 letters, {len(words)} guesses")


def test_cli_subprocess_json_and_images(tmp_path):
    env = {"NOTA_STATE": str(tmp_path / "s"), "NOTA_RENDERS": str(tmp_path / "r"), "PATH": "/usr/bin:/bin"}

    def nota(*args):
        out = subprocess.run([sys.executable, "-m", "nota.cli", *args], cwd=ROOT, env=env,
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    r = nota("new", "--chat", "k", "--player", "@a", "--secret", "planet", "--now", "1")
    assert r["status"] == "started" and Path(r["image"]).exists()
    assert "probe" not in r["message"].lower()
    r = nota("say", "--chat", "k", "--player", "@a", "--now", "2", "stone")
    assert r["message"] == "@a \u00b7 STONE 3\u20132"
    with Image.open(r["image"]) as im:
        from nota import render as R
        assert im.size[0] == R.BOARD_OUT_W and im.size[1] <= round(R.MAX_PAPER_H * R.BOARD_OUT_W / R.BOARD_W)
    assert nota("say", "--chat", "k", "--player", "@a", "good luck all")["status"] == "ignored"
    assert nota("rules")["message"].startswith("Nota rules")
    assert "probe" not in nota("rules")["message"].lower()
    assert nota("version")["status"] == "ok"


def test_no_probe_keyword_in_player_facing_files():
    """Nothing players or the bot read may still tell people to type `probe WORD` (changelog history is exempt)."""
    for name in ("README.md", "GUIDE.md", "PLAYBOOK.md", "SETUP.md"):
        text = (ROOT / name).read_text()
        assert "probe WORD" not in text and "call WORD" not in text, name
    from nota import render
    import inspect
    assert "probe WORD" not in inspect.getsource(render)


def test_idle_word_after_a_game_hints_to_start_one():
    cli.run("new", "idle", "@a", now=1, secret="CAT")
    assert say("idle", "@a", "lol", 2)["status"] == "ignored"  # no game has ended yet; chatter
    cli.run("guess", "idle", "@a", "cat", now=3)
    r = say("idle", "@a", "dog", 4)
    assert r["status"] == "no_game" and "Type new game, vs bot, or new shared game to start." in r["message"]
    assert say("idle", "@a", "lol", 5)["status"] == "ignored"
    r = say("idle", "@a", "new game 5", 6)
    assert r["status"] == "started" and r["length"] == 5


def test_say_new_game_rejects_bad_length():
    r = say("len", "@a", "new game 11", 1)
    assert r["status"] == "rejected" and "3 to 10" in r["message"] and not r["image"]
    r = say("len", "@a", "new game 3", 2)
    assert r["status"] == "started" and r["length"] == 3


def test_guide_attaches_the_pdf_not_an_image():
    r = say("g", "@a", "guide", 1)
    pdf = ROOT / "Nota-How-to-Play.pdf"
    assert r["status"] == "guide"
    assert r["message"] == "Here's the how-to-play guide."
    assert r["images"] == [] and r["image"] is None
    assert r["files"] == [str(pdf.resolve())]
    data = pdf.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 10_000
    r2 = say("g", "@a", "how to play", 2)
    assert r2["status"] == "guide" and r2["files"] == r["files"]


def test_guide_is_a_command_during_a_game():
    cli.run("new", "g2", "@a", secret="PLANT")
    r = say("g2", "@a", "guide", 1)
    assert r["status"] == "wrong_call"  # bare guide fits a 5-letter board, so it is a guess mid-round
    r2 = say("g2", "@a", "how to play", 1)
    assert r2["status"] == "guide" and r2["files"]
    r = say("g2", "@a", "plant", 2)
    assert r["status"] == "won"


def test_help_is_a_command_anytime_and_does_not_use_a_turn():
    cli.run("new", "h1", "@a", secret="PLANT")
    before = cli.run("board", "h1", None)
    r = say("h1", "@a", "help", 1)
    assert r["status"] == "disambiguate"
    r = say("h1", "@a", "show help", 1)
    assert r["status"] == "help"
    assert r["message"] == __import__("nota.game", fromlist=["HELP_TEXT"]).HELP_TEXT
    assert "new game 5" in r["message"] and "invite @handle" in r["message"]
    assert "report a problem" in r["message"] and "never uses a turn" in r["message"]
    assert not r.get("images")
    after = cli.run("board", "h1", None)
    assert after["message"] == before["message"]
    assert say("h1", "@a", "?", 2)["status"] == "help"
    assert say("h1", "@a", "commands", 3)["status"] == "help"
    won = say("h1", "@a", "plant", 4)
    assert won["status"] == "won"


def test_help_cli_subcommand(capsys):
    assert cli.main(["help"]) == 0
    out = __import__("json").loads(capsys.readouterr().out)
    assert out["status"] == "help" and "Type help, ?, or commands any time" in out["message"]


def test_rules_mentions_guide():
    r = say("r", "@a", "rules", 1)
    assert r["status"] == "rules" and "guide" in r["message"]
    assert "help" in r["message"] and "guide" in r["message"]


def test_guide_cli_subcommand(capsys):
    assert cli.main(["guide"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "guide" and out["files"][0].endswith("Nota-How-to-Play.pdf")


def test_player_facing_files_have_no_owner_contact():
    """Public files may name the copyright holder and the repo URL, nothing else personal."""
    allowed = {"realopenarmy"}  # copyright holder + github.com/realopenarmy/nota
    email = __import__("re").compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    for name in ("README.md", "GUIDE.md", "PLAYBOOK.md", "SETUP.md", "CHANGELOG.md"):
        text = (ROOT / name).read_text()
        found = {m.group(0).lower() for m in email.finditer(text)}
        # the public feedback form is a docs.google.com URL, not an email; ignore @ in that host if any
        found = {a for a in found if "docs.google.com" not in a and not a.endswith("@handle")
                 and a.split("@")[0] not in {"ben", "cy", "ana", "you", "name", "x", "their"}
                 and a not in {"invite @handle", "invite @name"}}
        # @ben etc in prose aren't emails; filter obvious non-emails (no dot in domain already handled)
        leaked = {a for a in found if a.split("@")[1] not in allowed and "." in a.split("@")[1]}
        assert not leaked, f"{name}: {leaked}"


def test_setup_md_covers_first_conversation_and_avoids_a_web_guide_link():
    text = (ROOT / "SETUP.md").read_text()
    assert "nota setup-status" in text
    assert "What's your X handle, so friends can invite you?" in text
    assert "Nota-How-to-Play.pdf" in text
    assert "Type guide for the full guide, or type video to watch how to play." in text
    assert "Type guide any time to get it again." not in text
    assert "another Nota may be using this same folder" in text
    assert "github.com/realopenarmy/nota/blob" not in text
    assert "report a problem" in (ROOT / "PLAYBOOK.md").read_text()  # 2026-12-18.2: the hello no longer lists help
    assert "images and then every file in files" in text
    assert "WakeParent" in text
    assert "nota event --chat main" in text
    assert "routine_prompt" in text
    # 2026-12-11.3: the handle is its own step, confirmed before claiming, and gates the start widget
    assert "## 4. Your X handle (its own step)" in text
    assert "handle_missing" in text and "with exactly two options, \"Yes\" and \"Skip\"" in text and "Skip for now" not in text
    assert "Is your X handle @<handle>?" in text and "Never run `handle set` before the owner confirms".replace("`", "\x60") in text
    assert "do not show this widget" in text
    assert "Play solo" in text and "Play with a friend" in text
    assert "Hi, I'm Nota. Guess the hidden word." in text


def test_guide_has_report_a_problem_example():
    text = (ROOT / "GUIDE.md").read_text()
    assert "`report a problem`" in text
    assert "I'll draft a short report and show it to you before anything is sent." in text


def test_playbook_and_guide_describe_the_handle_reminders():
    pb = (ROOT / "PLAYBOOK.md").read_text()
    assert "Next: your X handle." in pb
    assert "Tap Open a room, then invite @handle." in pb
    assert "handle_nudge" in pb and "handle_missing" in pb
    assert "never with a handle the owner hasn't confirmed" in pb
    assert 'and reply only "Turn alerts are on."' not in pb
    gd = (ROOT / "GUIDE.md").read_text()
    assert "hasn't turned on invites by handle yet" in gd and "hasn't set up invites" not in gd
    version = (ROOT / "VERSION").read_text().strip()
    log = (ROOT / "CHANGELOG.md").read_text()
    released = [s for s in log.split("## ")[1:] if not s.startswith("Unreleased")]  # an Unreleased batch may sit on top
    assert released[0].startswith(version)
    assert "## 2026-12-11.3" in log and "## 2026-12-11.4" in log
    assert "vote_cancel" in pb and "Keep playing" in pb or "keep playing" in pb


# ---------- 2026-12-18.2: shorter setup and invite messages ----------

def test_video_command_sends_the_explainer(tmp_path):
    assert cli.parse("video") == ("video_bare", None)
    assert cli.parse("Video!") == ("video_bare", None)
    assert cli.parse("watch the video") == ("video", None)
    r = say("v", "@a", "video", 1)
    assert r["status"] == "video" and r["message"] == "Here's the how-to-play video."
    assert r["images"] == [] and len(r["files"]) == 1 and r["files"][0].endswith("Nota-explainer.mp4")
    assert Path(r["files"][0]).is_file()


def test_how_do_i_open_a_room_gets_the_short_reply():
    for q in ("How do I open a room?", "how do i open a room", "How can I make a room?", "how to open a room"):
        assert cli.parse(q) == ("how_open_room", None), q
    r = say("h", "@a", "How do I open a room?", 1)
    assert r["message"] == "Tap Open a room, then invite @handle."
    assert r["buttons"] == [{"label": "Open a room", "value": "new shared game"}]
    assert cli.parse("new shared game") == ("shared_new", None)


def test_setup_describes_the_short_first_conversation():
    text = (ROOT / "SETUP.md").read_text()
    assert "Is your X handle @<handle>?" in text
    assert "No, it's different" not in text
    assert "they type a different handle instead of tapping" in text
    assert "Hi, I'm Nota. Guess the hidden word. Each guess gets two numbers: letters in common, then letters in the right spot." in text
    assert "Have more questions? Type guide for the full guide, or type video to watch how to play." in text
    assert "Do not attach" in text


def test_docs_never_ask_to_paste_sender_key_or_webhook_url():
    for name in ("SETUP.md", "PLAYBOOK.md", "GUIDE.md"):
        text = (ROOT / name).read_text().lower()
        assert "paste its url" not in text, name
        assert "paste its webhook url" not in text, name
        assert "paste them from the routine" not in text, name
        assert "ask for the key first" not in text, name
    setup = (ROOT / "SETUP.md").read_text()
    pb = (ROOT / "PLAYBOOK.md").read_text()
    assert "ROUTINE_WEBHOOK_SECRET_" in setup and "nota webhook test" in setup
    assert "ROUTINE_WEBHOOK_SECRET_" in pb and "nota webhook test" in pb
    assert "board_updated" in pb
