# How to play Nota

Nota hides a real English word. The board is one wide picture with one empty slot per letter, so you always know how long the word is. Everyone in the chat plays the same word. First right call wins.

## How to play

Just type a word. That's it.

`new game`

Start a game when none is going. The word length is random (3 to 10).

You: `new game`  
Nota: New game! 6 letters. Any word ≤6 letters = clue; a 6-letter word = your call. Type help for commands.

`new game 5`

Start a game with a 5-letter word. Any length from 3 to 10 works. A number outside that range gets: "Pick a length from 3 to 10, or type new game for a random one."

You: `new game 5`  
Nota: New game! 5 letters. Any word ≤5 letters = clue; a 5-letter word = your call. Type help for commands.

`any word`

Type a real word, no keyword needed. Shorter than the board is fine. A word of the exact length is a call. In a solo game you can type as many as you like; in a shared room each turn is one guess (see Shared games).

You: `STONE`  
Nota: Ana · STONE 3–2

`vote cancel`

Vote to give up on this word. Only players who have guessed and were active in the last 10 minutes count. When more than half of them vote, Nota shows the word and waits.

You: `vote cancel`  
Nota: Vote passed (1 of 1). The word was PLANET. Type new game to play again.

`board`

Show the board again, with a short status line.

You: `board`  
Nota: 6 letters, 3 guesses so far.

`scores`

The leaderboard for this chat.

You: `scores`  
Nota: Scores / 1. Ana  1 pt · 1 win

`rules`

The rules in short.

You: `rules`  
Nota: Nota rules / 1. new game: Nota hides a real word. The board shows one slot per letter. …

`guide`

Get the how-to-play guide as a PDF you can keep. `how to play` does the same.

You: `guide`  
Nota: Here's the how-to-play guide.

`video`

Watch the short how-to-play video. Nota sends it only when you ask.

You: `video`  
Nota: Here's the how-to-play video.

`help`

Quick tips and the command list. Also `?` or `commands`. Works any time, including mid-game; it never uses a turn.

You: `help`  
Nota: In a shared room you get one guess per turn, then the turn passes: any word up to the board's length is a clue, a full-length word is your call. In a solo game guess as often as you like. / new game 5: start a solo game (3–10 letters) / start 5: or play a word once a friend joins; start 5 fast (or type fast in the lobby) for 2-min turns / …

`report a problem`

Tell Nota something went wrong. `feedback` does the same. Nota drafts a short report, shows it to you, and sends it only after you say yes. Private chats and names stay out unless you paste them in.

You: `report a problem`  
Nota: I'll draft a short report and show it to you before anything is sent. What went wrong, and when?

A word that is **shorter** than the board gets a clue. A word with **exactly** the board's length is a **call**: if it's the secret you win, if not you just get a clue. Wrong calls cost nothing. In a shared room every guess, a clue or a call, uses your turn.

If you type something that isn't a word, Nota says so and nothing is counted. A word longer than the board is rejected too. Chat that isn't a command or a single word is usually ignored, so talk freely (see Guess plus a comment for the exceptions).

## Reading the board

Nota answers each guess with one wide, landscape picture, so it fills the chat and you don't need to tap it.

- At the top: the title, how many letters, and an empty row of slots for the hidden word.
- One row per guess, oldest first: the player's name and colour dot on the left, the letter tiles in the middle (shorter words fill from the left), and the clue **A–B** in red on the right edge. A full-length guess is marked **CALL**.
- Every guess stays on the board. The picture gets taller with the number of guesses, up to a limit, and then it adapts so nothing is dropped, in this order:
- **Tiles shrink.** The first few guesses use big tiles. When the next row would not fit, the tiles get a little smaller, one step at a time, down to a minimum size that is still easy to read on a phone. The clue numbers stay large and the names stay readable.
- **Two columns.** When one column would need tiles smaller than that, the board splits into two columns: the oldest guesses fill the left column from top to bottom, then the right one. This works for every word length, 3 to 10 letters. In two columns each row shows only the player's colour dot instead of their name; the colours are named in the list of players at the top. In a solo game there are no dots. The small **CALL** tag is dropped once tiles are smaller than the first few, or in two columns, but a full-length guess is still a call.
- **Text lines for the oldest guesses.** When the board is full at the smallest size, the oldest guesses become compact text lines at the top of the guesses, such as "TIDE 0–0 · CORN 0–0 · SLAB 2–0", and the newest guesses stay as tiles. Every clue is still on the board.

## The clue: A–B

Every guess gets two numbers.

- **A**: how many letters your word shares with the secret. A repeated letter counts once per copy in both words.
- **B**: how many of those are in the same slot, counting from the left.

Tiles never change colour. Only the numbers tell you anything.

Examples with the secret **WATER**:

- `PLAY` **1–0**: shares A, but not in the same slot
- `WA` **2–2**: W and A, both in place
- `TREAT` **4–0**: T, R, E, A shared (only one T counts), none in place

With the secret **PLANET**:

- `STONE` **3–2**: T, N, E shared; N and E in place
- `PLAN` **4–4**: all four in place
- `TABLE` **4–1**: T, A, L, E shared; only E in place
- `PLATE` **5–4**
- `CANE` **3–0**

Repeated letters, with the secret **APPLE** (it has two P's):

- `POP` **2–1**: APPLE has two P's, so both of POP's P's count. The second P is in slot 3, the same slot as one of APPLE's P's
- `PUPPY` **2–1**: PUPPY has three P's, but APPLE only has two, so only two count
- `PALE` **4–0**: P, A, L, E shared, none in place
- `PULP` **3–0**: both of PULP's P's count because APPLE has two, and the L counts too. None are in place: APPLE's P's are in slots 2 and 3 and its L is in slot 4

A guess longer than the hidden word, like `PROMPT` on a 5-letter board, is turned down and isn't counted as a guess.

## Winning

The first player to call the word wins **1 point**, whatever the length of the word. Wins add up on the leaderboard, which ranks by wins (points = wins). Nota then posts the winner card with the word and waits: it does not start another game by itself. Type `new game` (or `new game 5`) when you're ready. If you type a word in the meantime, Nota just reminds you to type `new game`.

## Cancelling

Stuck? Type `vote cancel`. In a solo game, the player who started it can end it this way even before the first guess. Only players who played this word and were active in the last 10 minutes count. When more than half of them vote, Nota shows the word, no winner, and waits: it says "Type new game to play again." and does not start a new game on its own.

## Play vs. Bot

Want an opponent without waiting for a friend? Play against Grok Bot, one on one.

`vs bot`

Nota asks "Pick Grok Bot's level:" with three buttons: **Casual**, **Sharp**, **Ruthless**. Tap one, or type the level yourself, like `vs bot sharp`. `vs. bot`, `play vs bot`, `play vs. bot`, `vs grok bot` and `play vs grok bot` all work too (so do `against bot` and `with bot`).

You: `vs bot`  
Nota: Pick Grok Bot's level: (Casual / Sharp / Ruthless)

`vs bot ruthless 6`

Start right away on a level, with an optional word length from 3 to 10 letters (`vs bot 6 ruthless` works too). Without a length, the word is a random 4 to 6 letters.

You: `vs bot ruthless 6`  
Nota: vs. Grok Bot (Ruthless) · 6 letters. You go first. (plus a short opening line from Grok Bot)

- **Levels.** Casual is a relaxed warm-up: it throws in some random probes and works mostly from the last 4 rows of the board. Sharp plays carefully. Ruthless plays hard and takes a calculated shot once only a few words can still fit.
- **Fair play.** Grok Bot never sees the secret word. It only uses the guesses and clues on the board, the same information you have, and it may play shorter probe words, just like you.
- **You go first, and there is no timer.** Take as long as you like. After each of your guesses, Grok Bot answers with its own guess, and then it's your turn again. Your name shows as **You** on the board.
- **Clean boards mid-round.** Each turn just shows the updated board. Grok Bot adds a short line only when the game starts and when it ends, and never repeats its last line. Type `banter off` to turn those lines off too.
- **Ending a round.** The first to call the word wins. To give up, type `stop the game` (or `vote cancel`); Nota asks you to confirm, then shows the word. After the round you get three buttons: **Rematch (Casual)**, **Rematch (Sharp)** or **Rematch (Ruthless)** for the level you just played (or type `rematch`), **Change level** to pick a level again, and **Not now**.
- **Scores.** Type `scores` to see your record against Grok Bot, with a breakdown by level, for example "vs. Grok Bot: 3-2 (Casual 2-0, Sharp 1-1, Ruthless 0-1)". The numbers are your wins and losses.
- **From a shared room.** If you type `vs bot` while you're in a shared room, Nota asks "You're in room K7P3. Leave the room to play vs. Grok Bot?" with **Leave room & play vs. Bot** and **Stay** buttons.

## Guess plus a comment

In a shared room you can add a note after your guess with a space, like `PLANT beat that`. If punctuation is stuck to the guess instead, like `Haha, fair enough`, Nota doesn't count anything and replies with one short line during an active round: "Use a space after your guess for banter (like PLANT beat that), or send one word to guess." With banter off it says "Banter is off. Send one word to guess, or type banter on." In a solo game or vs. Bot there is no banter after your guess, so `Haha, fair enough` gets "Send one word to guess." (and so does `Haha fair enough` vs. Bot). Questions ending in `?`, chat while no round is running, and plain multi-word chat in a solo game stay quiet.

## Play with friends (shared game)

Each friend plays from their own Nota, and everyone sees the same board.

`new shared game`

You get a room code. Invite friends with `invite @handle`, or text them the code. The word length is random until you set one.

You: `new shared game`  
Nota: Room K7P3 is open. Once a friend joins, type start (or start 5) or just play your first word. Type family for a family-friendly game.

Under it is an **Invite a friend** button. Tap it and Nota asks "Who should I invite? Type invite @handle." Then type the friend's handle, like `invite @handle`. If you type `invite @handle` before a room is open, Nota says "No room yet." with an **Open a room** button.

`new shared game 5`

Same, and the room's words will be 5 letters (any length from 3 to 10). The reply says how many letters: "Room K7P3 is open. 5 letters. Once a friend joins, type start or just play your first word. Type family for a family-friendly game."

`invite @handle`

If you type just `invite`, Nota tells you how: "To invite someone, type invite @handle. To check invites waiting for you, type invites." During a round with 6 or more letters, it first asks "Did you mean to guess INVITE, or invite someone?" with **Guess INVITE** and **How to invite** buttons.

Invite a friend by their X handle, with no code to pass around. Anyone in the room can invite, before the first round or between rounds; list up to 5 handles at once (`invite @handle @handle`). If you type your own handle, Nota says "That's your own handle. Invite a friend with invite @handle." Their Nota tells them right away. If a friend hasn't turned on invites, Nota says so and gives you the code to send instead; if they have Nota, they can tell it their X handle to turn invites on.

You: `invite @ben @cy`  
Nota: Invite sent to @ben. @cy hasn't turned on invites by handle yet (their Nota may not have their X handle). Send them the code K7P3. If they have Nota, they can tell it their X handle.

If the friend is already in your room, nothing is sent and Nota says "@ben is already in K7P3 with you." Then, in the lobby or between rounds, it adds how to start (the host gets "Type start to begin the game…", anyone else "Waiting for @host to start the game."); during a round it adds "Type board to see it." If a friend's Nota doesn't answer within a few seconds, the invite still waits for them: "Invite queued for @ben. They can type invites or join K7P3." If their Nota refused the wake, the card can't reach them: "@cy didn't get the invite. Send them code K7P3."

`join`

Got an invite? Ben's Nota posts an invite card: "@ana invited you to a shared game", the room code in big letter tiles, the word length and the time left. Under it are two buttons. **Join game** joins that room; **Not now** leaves the invite waiting. The text under the card says "@ana invited you to a shared game (5 letters, room K7P3). Type join to play.", so plain `join` works too and accepts the newest invite. The card shows the inviter's X handle when their Nota has invites turned on; otherwise it shows their name in the room.

You: `join`  
Nota: Joined K7P3. Players: Ana, Ben. Waiting for Ana to start the game.

`join K7P3`

Joining with the code works too (2 to 8 players). The reply is the same as plain `join`.

`not now`

Leaves an invite for later, or parks the room quietly between rounds (it's what the Not now button sends). Between rounds, conversational words like `no`, `nope`, `done`, or `later` also park the room instead of starting a new round.

`invites`

See the invites waiting for you. Each one lasts 24 hours, or until its room closes. If an invite arrives and you miss the alert, Nota adds a one-line reminder under your next reply ("You have a room invite waiting: type invites to see it.") once per invite.

You: `invites`  
Nota: Invites waiting: 1. @ana · room K7P3 · 5 letters · 23h left. Type join to play.

Once a friend has joined, the host plays a word to start the round. That word is their first guess (a typo or non-word is rejected and nothing starts). The room keeps its length and speed. Same between rounds. If the host is still alone: "Waiting for a friend to join: invite @handle or share code K7P3." If a friend types a word first: "Waiting for Ana to start the game."

You: `crane`  
Nota: (sends the updated board image; the next player's board shows a YOUR TURN badge)

Add a short note right after your guess (up to 140 characters) for table talk with zero clutter:

You: `plant beat that`  
Nota: @ana: beat that (right above the updated board image for everyone else)

Each player sees one reminder line once: "Add banter after your guess, like PLANT beat that." The host sees it when the round opens, and everyone else sees it on their first board with the YOUR TURN badge. Once you type `banter on` or `banter off`, Nota knows you already understand banter and never shows you the reminder. Prefer clean boards without table talk? Type `banter off` (or `mute banter`, `no banter`, `turn off banter`) to hide incoming banter and keep multi-word replies from being played as guesses. Type `banter on` anytime to bring it back. It is per-chat, so everyone else in the room can keep using banter normally. With banter off, if you send a multi-word message during a round, Nota tells you: "Banter is off. Send one word to guess, or type banter on."

A clue word counts as your guess too. A second guess in a row is refused with whose turn it is. A word Nota rejects (not a word, too long) or one already tried doesn't use your turn.

`start` or `start 5` starts a round with an empty board.

You: `start 5`  
Nota: K7P3 · round 1 · 5 letters · 1 min turns. Your turn, Ana (1:00).

`board` (or `show board`)

See the board and whose turn it is. During an active round, bare `board`, `rules`, `help`, `scores`, `leave`, `cancel`, `close`, and `invite` ask whether you meant to guess the word or run the command only when that word fits the board and has not already been tried. Otherwise safe commands (`board`, `rules`, `help`, `scores`, `invite`) run right away, and destructive ones (`leave`, `cancel`, `close`) show a simple two-button confirmation. You can also type `guess <word>` anytime.

To stop a round, type `stop the game` (or `stop game`, `end game`, `end the game`, `quit game`, `cancel game`). It counts as your `vote cancel`, whether or not it is your turn, and is never played as a guess. In a solo game it asks "End this solo round and reveal the word?" first. During a round, a bare `stop` or `quit` asks "Did you mean to guess STOP, or cancel this round?" with **Guess STOP** and **Vote to cancel** buttons (or just votes to cancel if STOP can't be guessed on that board).

You: `show board`  
Nota: K7P3 · round 1 · 5 letters. Your turn, Ana (0:42).

`leave`

Leave the room and go back to solo games. Your solo game and scores are kept. During a shared round, bare `leave` asks what you want: **End this round (stay in room)**, which is your vote to cancel the round while you stay, and **Leave the room**, plus **Guess LEAVE** when LEAVE fits the board and hasn't been tried.

You: `leave`  
Nota: You left K7P3. Type new game or new shared game.

Playing solo? During a solo game, `leave` asks "Did you mean to guess LEAVE, or end this solo game?" with **Guess LEAVE** and **End game** buttons, and `leave game` (or `quit game`, `exit game`) asks "End this solo round and reveal the word?" with **End game** and **Keep playing** buttons. **End game** ends the round and shows the word. If you're not in a room, `leave room` (or `quit room`, `exit room`) says "You're not in a room. Type new game or new shared game."

- **Turns.** Players take turns in the order they joined, host first. The board marks whose turn it is.
- **Your turn.** One guess per turn, then the turn passes to the next player, whether it was a clue or a call. A word of the full length is your call: right wins. A word Nota rejects (not a word, too long) or one already tried doesn't use your turn.
- **Not your turn?** Your words aren't counted; Nota tells you whose turn it is, and shows you the latest board so you can catch up. If your turn ran out and your message arrives just after, Nota doesn't add "Not your turn" for 10 seconds, because the timeout message already told you.
- **Typing `close`.** During a round, a lone `close` could be your guess or a request to leave, so Nota asks with two buttons: **Guess CLOSE** or **Leave room** (**Close room** if you're the only one in it). In the lobby or between rounds, `close` closes the room if you're the host, and just leaves if you're not.
- **Late alerts stay quiet.** If an alert shows up after you've already seen the board, or after the round is over, Nota says nothing instead of posting an old turn.
- **Timer.** Every turn is 1 minute (with a quiet 15-second server delivery buffer and no mid-turn warning). If you do not play in time, your turn is skipped, and only you get the timeout message. If the skip makes it someone else's turn, they just get the board with the YOUR TURN badge, and other waiting players hear nothing. If nobody plays for two full rounds, the game stops and shows the word.
- **Alerts.** After each guess, every other player in the room gets the updated board picture with a short line saying who played and whose turn is next (the board lists the players and underlines whoever's turn it is in red; in a 2-player game, the other player is already next). Nota sets up and repairs its turn alerts automatically. No alerts or invite cards arriving? Your Nota's owner can type `setup status`: Nota sends a quiet test ping to its alert link and repairs it if it's broken (asking first only if the owner paused the routine).
- **Ending a round.** First right call wins 1 point. Mid-round, `vote cancel` (or `cancel`) ends the round when more than half of the players vote. The other players' Notas are told right away ("@x wants to cancel the game (1 of 2 votes). Type vote cancel to agree, or keep playing to clear the vote.", with Cancel the game / Keep playing buttons), and everyone gets the result when it passes. Tapping **Keep playing** (or typing `keep playing`) clears the cancel votes for the round and tells the others ("@y wants to keep playing. The cancel vote was cleared."), so a later `vote cancel` starts from zero. If you repeat your own `vote cancel` while it is still pending, the players who haven't voted are reminded (at most once a minute). Your own reply tells you that you can type `leave` to quit right away (in a 2-player game that ends it; with 3 or more only you drop out); with only one player left, it ends at once and closes the room. Then, for example: "Type start to begin the game, or start 5 to play with 5-letter words (3 to 10). Or just type your first word. Friends can join K7P3 or invite @handle." (the host sees this; everyone else sees "Waiting for Ana to start the game.") The room keeps its own scores. If a round ends because everyone else left, Nota doesn't ask "Another round?". The player left alone sees "Everyone else left. The word was MODEM. Invite @handle to play here, or leave." with **Play solo** and **Leave room** buttons.
- **Closing a room.** In the lobby or after a round, the host types `vote cancel` (or `cancel`) to close the room for everyone. Anyone else who types it just leaves. Nota says "Room K7P3 is closed. Type new game or new shared game."
- **Invites.** To get invites, your Nota's owner tells Nota their X handle once and asks it to turn on invites. If you haven't given Nota your handle yet, it reminds you at most once a day when you start or join a shared game; say your handle (or "skip") and it stops. Invites go only to the Nota that registered that handle; a room can send up to 10 invites an hour.
- **A new room while you're in one.** In the lobby or between rounds, `new shared game` asks "You're in K7P3, between rounds. Close it and open a new room?" Say yes and the host closes the room for everyone (anyone else just leaves it), then a new room opens. During a round Nota still says to type `leave` first. If a friend invites you to the room you're already in, Nota says "You're already in K7P3 with @ana. Type board to see it."
- **Switching rooms.** If a friend invites you to another room while you're in K7P3, Nota shows the invite with a **Leave K7P3 and join XMYK** button (and **Stay in K7P3**). One tap leaves K7P3 and joins XMYK; or type `leave and join XMYK`. If you're not the host and type `start`, Nota says "Only the host (@ana) can start. Type leave, then new shared game, to host your own." with a **Leave and open my own room** button, which leaves and opens your own room in one tap.
- **Family-friendly mode.** The host can type `family` (or `family on`) in the lobby or between rounds to turn it on, and `family off` to turn it off. When it's on, crude words are turned down with "Keep it family-friendly, try another word." and don't use the turn. During a round, typing `family` is just a guess.
- **Dark mode.** Type `dark mode` for a dark board and `light mode` to go back to the light paper board. It is off by default, and your choice stays for your solo and shared games. Bare `dark` or `light` also switches it, except during an active round whose words are that length (4 letters for `dark`, 5 letters for `light`), where it is played as a guess; `dark mode` and `light mode` always switch it.
- **Two Notas on one computer.** They share one alert link. A second Nota asks "Turn alerts are going to another Nota on this computer. Move them here?" with Yes or Keep as is; if you keep it, it asks again at most once a day.
- **Plain words work too.** `quit room`, `exit room`, `close room` and `cancel invite` all mean `leave`. `new multiplayer game` (or `start multiplayer game`) means `new shared game`. `start new game` asks "Solo, or with a friend?" with **Play solo** and **Play with a friend** buttons. "Start a shared game and invite @ben", "new game with @ben" or "play with @ben" opens a room and invites @ben in one step. In the lobby or between rounds, typing `quit` or `exit` asks "Did you mean leave?" with **Leave** and **Stay** buttons, instead of being played as a word; during a round, bare `quit` asks whether you meant to guess QUIT or vote to cancel.
- **Rematch.** After a solo win or cancel, a **Rematch** button starts a new game with the same length (or type `rematch`). After a shared round, the host gets **Rematch** (next round, same length) and **New length** (then type `start 5` for a new length).
- **Playing solo.** Outside a room, `start game` starts a solo game, just like `new game` (add a length, like `start game 6`). `play solo`, `solo`, `solo game`, `new solo game` and `start new game solo` start a solo game (add a length, like `new solo game 5`). In a shared room, Nota doesn't leave on its own: it asks "You're still in K7P3. Leave K7P3 to play solo?" with **Leave K7P3 & play solo** and **Stay in K7P3** buttons. During a 4-letter round, bare `solo` is a guess like any word.
- **Typing `new game` in a room** just points you to `leave`; your solo game and scores are kept and come back after `leave`.
- Rooms close after 24 hours with no moves; the room code stops working then. The server only keeps display names, the board and the room's scores.

## Tips

- Short words are great for testing a few letters at a time: `at`. In a shared room each one is your guess for that turn.
- Compare two guesses that differ by one letter to find out about that letter.
- A wrong call costs no points, so call as soon as you're fairly sure. In a shared room it still uses your turn.

By playing you agree to `TERMS.md`. © Nota, all rights reserved.

---

## Owner notes (not part of the player guide; the bot never posts this section)

**This is not legal advice.** The written terms here (`LICENSE`, `TERMS.md`, `NOTICE.md`) help, but they are only as strong as your ability to prove authorship and enforce them. For real protection before you launch an app:

1. **Register the copyright** with the US Copyright Office (copyright.gov). Registration is what lets you sue and claim statutory damages, and it is cheap compared with what it protects. Register the source code and the artwork (board, cards, avatar) as separate works if you can.
2. **Search for the name "Nota" and file a trademark** (USPTO TESS/trademark search, then an application, or ask a trademark attorney). "Nota" is a short common word and may be taken in games or software. Search before you invest in branding, and have a plan B name.
3. **Keep the dated record**: `CHANGELOG.md`, git history, and the files in this repo. Don't delete early history.
4. **Rules are not protected by copyright**, only their wording and the code are. Game mechanics are hard to protect on their own. Your real moat is the name, the art, the polish, and shipping first. A patent is possible but rarely worth it for a word game.
5. Before an app: replace or license the secret-word source (see `data/SOURCES.md`), and have a lawyer review the license, terms and a privacy policy that fits the App Store.

**Shared-game server.** Runs on your Cloudflare account (free plan) as the Worker `nota-server`: `https://nota-server.openarmyqa.workers.dev`. Code in `server/` (see `server/README.md`). It stores display names, boards, room scores, each player's turn-alert webhook URL and key, and (for owners who opt in to invites) an X handle with its webhook and pending invites, and deletes a room after 24 hours idle. Free-plan ceilings: 100,000 Worker requests and 100,000 Durable Object requests a day (each move is 1 of each, each timer tick 1 DO request), which is thousands of games a day.

**Turn alerts for your own Nota.** Nota creates its "Nota turn alerts" routine and registers its webhook URL and sender key itself (without displaying the key), then verifies it with `nota webhook test`. You never need to paste a webhook URL or sender key. Friends who install Nota from your template get the same automatic setup. If registration or the test fails, Nota looks up (or recreates) its "Nota turn alerts" routine, registers its current URL and key again, and retries the repair automatically the next time you use it. If alerts or invite cards stop arriving (friends see "alerts look broken" or "Invite queued"), you can also type `setup status`: Nota asks the server to send a test ping to the saved link, and repairs it automatically if it fails (if you paused the routine, it still asks before resuming). A ping wakes the routine once and posts nothing; the server reuses its answer for a while, so checking again is free.

**Names in a shared room.** A player whose Nota holds a claimed X handle shows as @handle on the board, in turn messages and in votes and results. If you claim your handle after you've joined, your Nota renames you in the room the next time you use it. Without a handle you show under your chat's own name.

**Direct invites.** During setup Nota asks for your X handle as its own step (right after it saves the turn-alert key). If it can see your own X account it asks you to confirm the handle ("Is your X handle @handle?" with Yes / Skip; if it's different, just type the right handle); otherwise it asks you to type it. Nota never claims a handle you haven't confirmed. You can also tell it your handle any time (it runs `nota handle set @yourhandle`). Until a handle is saved or you skip, `setup status` shows invites as not on and Nota adds a one-line reminder (at most once a day) when you open or join a shared game. From then on, friends in a shared room can type `invite @yourhandle`, and the same turn-alert routine wakes your Nota to tell you. If your Nota doesn't check for the invite within about a minute, the server automatically sends the same invite to your turn-alert routine again a few times with a gap between attempts, stopping as soon as your Nota checks, joins, dismisses it, or the invite expires (and your Nota ignores a repeat only after the invite has actually been shown). The invite also stays stored until it expires: type `invites` or `join` (or `join CODE`). Opt-in only: the first Nota to claim a handle keeps it, and only that Nota (it holds a private key) can change it, read its invites or release it (`nota handle clear`). The server doesn't check X itself, so claim yours before someone else does. A handle whose alerts keep failing is released automatically, but only after at least 3 refused wakes (HTTP 401, 403, 404 or 410) spread over at least 7 days, with no successful wake in between and no sign of life from your Nota in that time. Then invites to it get "hasn't turned on invites by handle yet" and the code. If your Nota still holds its key, the next time you use it, it claims the handle again (if it's still free) and tells you. The server stores the handle, a hash of the key, your webhook, and pending invites (up to 24 hours).
