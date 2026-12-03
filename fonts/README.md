# Fonts

Checked 2026-12-02. Every font file here carries an embedded SIL Open Font License 1.1 notice
(https://openfontlicense.org). The OFL allows bundling and redistributing the fonts with software,
for free or for sale, as long as the font is not sold on its own and the copyright notice and
license text come along. The fonts are used unmodified (the renderer picks weight and size at run
time; the files are never edited).

| Font file | Used for | Copyright | License text |
|---|---|---|---|
| `PlayfairDisplay.ttf` | "Nota" title, clue pair | 2017 The Playfair Display Project Authors (github.com/clauseggers/Playfair-Display), Reserved Font Name "Playfair Display" | `licenses/OFL-PlayfairDisplay.txt` |
| `SourceSerifPro-Regular.ttf`, `-Semibold.ttf`, `-Bold.ttf` | letters, labels | 2014-2019 Adobe, Reserved Font Name "Source" | `licenses/OFL-SourceSerifPro.txt` |
| `Newsreader-Italic.ttf` | player names, notes | 2020 The Newsreader Project Authors (github.com/productiontype/Newsreader) | `licenses/OFL-Newsreader.txt` |
| `Nunito.ttf` | spare | 2014 The Nunito Project Authors (github.com/googlefonts/nunito) | `licenses/OFL-Nunito.txt` |

Reserved Font Names: if you modify one of these fonts you must rename it. Nota does not modify them.

Other font files in a working copy (Fraunces, Fredoka, IBM Plex Mono, Inter, Outfit, Space Grotesk,
Newsreader roman, Playfair italic, Source Serif italic) are used only by `tools/render_mockups.py`
for early style mockups. They are all OFL too, but they are not in the public repo, so their
license texts are not shipped.

Concerns: none. All four families used by the game are OFL and unmodified.
