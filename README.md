[![Tests](https://github.com/oehrasa/MeikaDocs/actions/workflows/tests.yml/badge.svg)](https://github.com/oehrasa/MeikaDocs/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-blue)](README.md)
[![Python](https://img.shields.io/badge/Python-3.9%2B-blue)](requirements.txt)
[![PyPI](https://img.shields.io/pypi/v/meikadocs.svg)](https://pypi.org/project/meikadocs/)

<img src="docs/logo.png" width="96" alt="MeikaDocs logo" align="center">

# MeikaDocs

A small cross-platform GUI and CLI that edits **existing** `.docx` files in place.
Paste syntax-highlighted Python (or other languages), fix A/B/C heading lists,
detect code already in a document, import code from a PDF,
and keep every change recoverable. Built for lab reports edited in LibreOffice.

```
    ┌──────────────┐                              ┌──────────────┐
    │  report.docx ├────── insert / edit ───────► │  report.docx │
    └──────┬───────┘                              └──────┬───────┘
           │                                             │
           │                                             │
           └────────────► backups/ + undo snapshots ◄────┘
```

<img width="750" src="docs/main-preview.png" alt="Main window with heading language badges and page numbers" align="center">

*Main window: lab-report headings with language badges and page numbers.*

<img width="750" src="docs/demo.gif" alt="Demo: inserting code, unifying heading lists, editing a code block in place, and saving" align="center">

*Demo: open a lab report, insert code, unify heading lists, enable page numbers, edit a code block in place with a diff confirmation, and save.*

## Contents

- [Install and run](#install-and-run)
- [Features](#features)
- [Typical lab-report workflow](#typical-lab-report-workflow)
- [Everyday how-to](#everyday-how-to)
- [Headings and lists](#headings-and-lists)
- [Command line](#command-line)
- [Dependencies](#dependencies)
- [Safety and settings](#safety-and-settings)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Windows manual checklist](#windows-manual-checklist)
- [Manual Word check](#manual-word-check)
- [License](#license)

## Install and run

**From PyPI** (no checkout needed):

```bash
python -m pip install meikadocs
meikadocs                        # the GUI
meikadocs-cli --list report.docx  # the CLI
```

The rest of this section runs from a checkout (development, or the standalone bundles).

### Linux / macOS

```bash
# Debian / Ubuntu: sudo apt install python3-tk
# Fedora:          sudo dnf install python3-tkinter
cd /path/to/MeikaDocs
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip certifi
pip install -r requirements.txt
./run_gui.sh
```

### Windows

1. Install Python 3.9+ from [python.org](https://www.python.org/downloads/)
   and tick **"Add Python to PATH"** (the installer includes Tkinter).
   Make sure no other Python virtual environment is active first.
2. Open Command Prompt in the cloned folder and install dependencies in a
   project virtual environment:

   ```bat
   python -m venv .venv
   .venv\Scripts\activate.bat
   python -m pip install --upgrade pip certifi
   python -m pip install -r requirements.txt
   ```

   If `python` is not recognised, use `py -3` instead of `python` above.
   In PowerShell, run `.venv\Scripts\Activate.ps1` instead of `activate.bat`.
3. Start the GUI by double-clicking `run_gui.bat`, or run:

   ```bat
   python -m meikadocs
   ```

You never need to type the venv's folder yourself: `Scripts\` (Windows) /
`bin\` (Linux/macOS) is simply where `python -m venv` puts the venv's
executables, and activating the venv makes plain `python`/`pip` point at them.
Only if activation fails should you call them by full path, e.g.
`.venv\Scripts\python …` (Windows) or `.venv/bin/python …` (Linux/macOS).

### Prebuilt app (no Python needed)

1. Download the asset for your OS from the Releases page:
   - Windows: `MeikaDocs-Setup-<version>-windows-x64.exe` (installer) or `MeikaDocs-windows-x64.zip` (portable)
   - Linux: `MeikaDocs-x86_64.AppImage`, or `MeikaDocs-linux-x64.tar.gz`
     (use the `-legacy` archive on older distributions)
   - macOS: `MeikaDocs-macos-arm64.zip`
2. Unzip the archive (keep the folder together), or run the installer / AppImage.
3. Run it:
   - Windows: `MeikaDocs` from the Start menu, or `MeikaDocs.exe` in the unzipped folder
   - Linux: `./MeikaDocs-x86_64.AppImage` or `./MeikaDocs/MeikaDocs` (`chmod +x` if needed)
   - macOS: `MeikaDocs.app`

Nothing else to install: Python and the dependencies are inside the bundle.
Unsigned builds may show a SmartScreen (Windows) or Gatekeeper (macOS) warning.
LibreOffice is still needed only for the optional page preview.

Verify a Linux download with the release key in `KEYS.asc`:

```bash
gpg --import KEYS.asc
sha256sum -c SHA256SUMS
gpg --verify SHA256SUMS.asc SHA256SUMS
```

The GUI opens empty. Pick a `.docx`, click the paragraph before your insertion
point, paste or load code, then click **Insert code**. Use **Structured text…**
for headings and lists, **Save** / **Save As…** to write the result.

## Features

**Write into the document**
- Insert syntax-highlighted, editable code blocks before or after the clicked paragraph; click a block in the preview to edit it
- Structured-text dialog: mix headings, A/B/C lists, bullets and legal numbering in one insertion
- Fix headings, match the previous heading, or copy one paragraph's style to many (same numbering ID and colour = same list)
- Find/replace across the document, including phrases split across coloured runs
- Edit or insert code in table cells via **Table cell…**
- **Normalize this block…** repairs lost indentation in a detected Python block (other languages are never re-indented) and asks before removing noise paragraphs

**Read and navigate the preview**
- Plain-text preview with paragraph numbers, search, click-to-select and font zoom
- Code blocks are highlighted in the preview; fold them (double-click a block to fold/unfold) while keeping your scroll position. Single-line blocks stay unfolded, and toggling folding keeps your place. Listings typed as one paragraph with soft line breaks (Shift+Enter) display—and edit—as one line per break; the file is only rewritten if you actually change a line.
- Folded code labels show their language and use its identity colour (GitHub Linguist)
- **Esc**, a click below the list, or the right-click menu deselects; the strip under the list then shrinks so the preview is taller
- **Enter** toggles the folded block under the caret; Find shows the match count and **Shift+Enter** goes to the previous hit
- **Search & go to** (**Go to…** button or **Ctrl+Shift+F**; **Ctrl+F** in the code box opens the same popup): one popup searches both the document and the code box, groups the results, and jumps live as you move with the arrow keys. **Enter** confirms, **Esc** closes. With an empty query it lists the document outline (headings and code blocks)
- **Page numbers (optional):** `Show page numbers` in the preview toolbar adds a distinct `[Page N]` badge at the start of the first paragraph of each page, from the page breaks stored in the file (Word/LibreOffice may paginate slightly differently after edits). **Page break before** in the preview menu toggles a break on the selected paragraph
- **Insert image:** right-click a preview paragraph (or Settings) → **Insert image…** puts the picture in its own paragraph, fitted to the text width. Inline like Word's default, so text above/below flows predictably in both Word and LibreOffice (no anchors or wrap). PNG/JPEG/GIF/BMP/TIFF and SVG (embedded with a PNG fallback) are supported. **Insert caption** below a selected image adds a numbered `Figure N` paragraph
- **Insert text:** **Insert text from code box** puts the code-box lines in as plain paragraphs (the prose counterpart of code/image insertion)
- **Set style / Promote / Demote:** the preview menu restyles the selected paragraph (Normal, Heading 1–6, Title) without touching its runs; **Ctrl+[** / **Ctrl+]** promote/demote headings
- **Insert table:** rows × columns with an optional shaded header row, inserted at the selected paragraph; edit its cells with the Table cell dialog
- **Make image inline:** converts an anchored (floating) figure in the selected paragraph to inline, so its text sits above/below it in Word and LibreOffice alike
- **Move / Duplicate paragraph:** reorder or copy the selected paragraph (Alt+Up/Down moves); the context strip shows its word count
- **Edit mode:** toggle it in the preview toolbar to edit paragraph/code lines directly in the preview; toggling off applies everything as one undoable edit (Markdown sources commit by line span; PDF sources stay read-only). Your scroll position is kept when toggling on and off, including after a commit
- Opt-in page preview rendered through headless LibreOffice
- Session log with Clear/Copy

**Work with code you did not write**
- Document-relative code detection (certain vs likely), with pasted running headers and page furniture filtered out as noise; a lone marginal line that reads as plain prose stays prose
- **Mark selection as code** / **Not code** overrides the detector for the session
- **Set block language** (right-click a code block, also in Edit mode, or the configurable **Ctrl+Shift+L** key) overrides the guessed language: in Word documents the choice is stored in the file itself (use **Save** to keep it there), in Markdown it is stored in the block's fence tag, and in PDF views it lasts for the session; **Clear override** removes it. Blocks inserted from the code box carry the pane language automatically
- Import code from a **PDF or Markdown** file via **From PDF/MD…** (read-only; sources are never written)
- **PDF / MD source…** shows the whole file in the preview with every code block clickable; fenced and indented Markdown blocks keep their language tag

**The code editor**
- Line numbers, live syntax colours (IDLE-like for Python) and 45 programming languages
- Auto-indent and bracket/quote pairing, plus optional inline ghost suggestions. All are toggleable in **Editor settings…**
- Select all / copy all with Ctrl+A or the code box's right-click menu

**Keep it safe**
- Edits stay in a working copy until **Save**; if the file changed on disk or appears open in Word/LibreOffice, Save asks before overwriting. A single rolling `.bak` beside the document is refreshed only when a save actually changes the file
- **Crash recovery:** working copies live in locked session folders, so unsaved edits survive a crash or kill; the next launch offers to recover or discard them
- Timestamped backups are kept; Undo, Redo and Restore are always available
- Style presets export/import as JSON
- Standard shortcuts: Ctrl+S save, Ctrl+Shift+S save as, Ctrl+R refresh, Ctrl+F find
- Undo/Redo, Open result, Help/About and tooltips across the main window and dialogs
- The CLI shares the same engine, including safe writes and backups

## Typical lab-report workflow

1. Load the report with **Browse…** or drag the `.docx` onto the window. The
   preview lists every paragraph with an index.
2. Click the paragraph next to the new content and choose `after` or `before`
   in the **Insert** dropdown.
3. Paste your code, or load a file, pick the language, then click **Insert code**.
   The new block is highlighted and folded if **Fold code blocks** is enabled.
4. To change it later, click a line inside the block → **Edit block** → edit
   the text → **Insert code**. That replaces the block instead of adding another.
5. For a heading followed by a numbered list, open **Structured text…**. Each row
   is one paragraph. For example: a `Heading4` row with `None`, then a `Normal`
   row with `A) B) C)`, then another with `Continue previous`. A/B/C is only an
   example. Decimal, lower-letter, Roman and bullet formats are also available.
   Click **Apply**, then save from the main window.
6. If a heading sequence looks wrong, see **Headings and lists** below. Use
   **Settings → Refresh** after editing the file in LibreOffice, and **Undo** / **Redo**
   / **Restore .bak** if a change goes wrong. **Open result** launches the file.

## Everyday how-to

- **Drag & drop:** drop a `.docx` anywhere on the window, or a code file into the code box (language from the extension).
- **Insert before/after:** pick `after` or `before` in the **Insert** dropdown next to the preview; it applies to code and structured text.
- **Edit a code block:** click a line inside it → **Edit block** → edit the text → **Insert code** replaces that block instead of adding another.
- **Structured text:** each row is one paragraph. Set Text, Style, Numbering and Level, then **Apply**. Save from the main window, not the dialog.
- **Table cells:** **Table cell** lists every paragraph inside tables; insert code after it or replace its text.
- **Foreign code:** right-click a preview paragraph for **Mark selection as code**, **Not code**, **Set block language** or **Normalize this block…**; **From PDF/MD…** in the code-box menu imports a block from a PDF or Markdown file.
- **Page preview:** needs LibreOffice; nothing is rendered until you click the button.

<details>
<summary><strong>Settings and reference</strong></summary>

- **Live syntax check:** the code box shows `Syntax: OK` or the error line; invalid Python asks for confirmation before inserting.
- **Settings menu:** Editor settings, Preview colors, Refresh, Undo/Redo, Restore, Replace, Open result, Recent documents and Help. The bottom bar keeps only primary actions.
- **Editor settings:** toggles for live highlighting, line numbers, pairing, preview highlighting and inline ghost suggestions, plus `Context lines`, the code-block label colour, **Bold code blocks** / **Bold folded-block label**, opt-in batch editing, and the **UI language** (English, Bahasa Indonesia or 简体中文； switching applies immediately and is remembered). The editor toggles are on by default **except ghost suggestions (off)** and batch editing (off). While ghost suggestions are enabled, type a keyword prefix, press **Tab** to accept the grey inline completion or **Esc** to dismiss it; the suggestion is never written into the document unless accepted.
- **Tooltips / Help:** hover a control for a short explanation, or open **Settings → Help / shortcuts** / **About…** for the full list and version.

<img width="600" src="docs/editor-settings.png" alt="Editor settings dialog" align="center">

*Editor settings, including UI language and the bold/batch toggles.*
- **Log:** the latest message appears in **Output**; **Log…** opens the full session history with **Clear** and **Copy**.
- **Preview zoom:** the `−` / `+` buttons next to Find; the size is remembered.
- **Chinese / Japanese / Korean text:** UTF-8 text round-trips and Chinese identifiers are valid Python; for the code box pick a CJK-capable monospace font (Noto Sans Mono CJK, Sarasa Mono, WenQuanYi, YaHei, MS Gothic). The interface is available in English, Bahasa Indonesia and Simplified Chinese (Editor settings → **UI language**; the command-line help stays English), and PDF import needs a PDF with real embedded text.
- **Presets:** **Export preset** / **Import preset** save and load theme, font, language, size, background and backup mode as JSON.
- **Remembered view:** the fold/hide-blank checkboxes, window size and pane split are restored on the next launch. **Reset settings** clears them all.
- **Undo after restart:** the Undo list is rebuilt from `backups/` on launch.

</details>

## Headings and lists

Each heading in the preview shows `[H4 · N7]`: `H4` is the style level, `N7` is
the numbering instance. Headings with the same N and colour share a list;
different N values mean they look alike but are not connected. In the preview
colour encodes the list while font size encodes the level (H1 largest); the
same distinction applies in Edit mode. With the preview font set to
**Follow document**, heading font and size come from the document's Heading
styles (following `basedOn` chains and theme fonts) when the runs carry no
direct formatting of their own.

- **Match head** connects the selected heading to the previous one.
- **Fix heads** unifies every heading style onto one list.
- **Copy style** copies the active paragraph's style to Ctrl+click selections.

Heading font and size come from the document's Heading style by default;
uncheck **Match heading style** to set them manually.

## Command line

Activate `.venv` first (`.venv/bin/activate` on Linux/macOS, `.venv\Scripts\activate`
on Windows); otherwise call `.venv/bin/python` (`.venv\Scripts\python`) instead of
`python3`/`python` below. On Windows use `python` or `py -3` instead of `python3`
once activated. Structured-text editing, heading repair and page preview are GUI-only.

```bash
python3 insert_highlighted_code.py --list report.docx
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 --no-backup
python3 insert_highlighted_code.py report.docx snippet.py --after-index 12 \
  --theme Dark --font "Courier New" --size 12 --background ABCDEF --language python
```

## Dependencies

Runtime (`requirements.txt`):

| Package | Used for | Built on |
|---|---|---|
| [lxml](https://lxml.de) | reading and writing the OOXML parts of `.docx` files | libxml2 (C) |
| [Pygments](https://pygments.org) | syntax highlighting and tokenizing | pure Python |
| [tkinterdnd2](https://pypi.org/project/tkinterdnd2/) | drag & drop into the Tk window | Tcl/Tk `tkdnd` (C) |
| [PyMuPDF](https://pymupdf.readthedocs.io) | reading code out of PDFs | MuPDF (C) |
| [Pillow](https://python-pillow.org) | decoding embedded images for the preview popup | libjpeg / zlib (C) |

`tkinter` ships with Python (Tk, C) and is not in the requirements.
**LibreOffice** is optional (page preview); `pdftotext` is only used by the render tests.
Development-only: `pytest`, `python-docx` (`requirements-dev.txt`).

## Safety and settings

Every write is atomic: the document is validated first, written to a temp file,
then moved into place. Overwriting also keeps `<file>.bak` plus a timestamped
copy in `backups/`; nothing is deleted. **Undo** restores the last session
snapshot and **Backups…** restores any saved snapshot.

Preferences live in a per-user JSON file (`~/.config/meikadocs/settings.json`
on Linux, `%APPDATA%\meikadocs\settings.json` on Windows). Document paths and
save paths are never stored.

**Privacy:** MeikaDocs does not send any information to other networked systems.
It runs locally and edits only the files you choose. The optional page preview
starts a local LibreOffice process; importing a PDF or Markdown file reads only
the file you pick.

## Troubleshooting

- A list shows `B, B, C` → headings use different numbering IDs → **Fix heads**.
- A code block cannot be edited → click a line inside it before **Edit block**.
- Page preview fails → LibreOffice is not installed or not detected.
- Inserted text is not highlighted → check the **Language** dropdown.
- `ModuleNotFoundError: No module named 'PIL' / 'pygments' / 'lxml' /
  'tkinterdnd2'` → you're running system Python, not the project `.venv`.
  Check `which python3`, run `deactivate`, then `./run_gui.sh` (or
  `.venv/bin/python …`); re-run `.venv/bin/pip install -r requirements.txt`.
  Don't nest one virtual environment inside another.
- `SSL: CERTIFICATE_VERIFY_FAILED … EE certificate key too weak` during
  `pip install` → `.venv/bin/pip install --upgrade pip certifi`, or repair your
  trust store / use an approved CA bundle with `--cert`.
- **From PDF/MD…** is disabled / finds nothing → PyMuPDF is not installed
  (`pip install PyMuPDF`), or the PDF is scanned (no extractable text).
- `_tkinter.TclError` / Tk missing → install Tk separately (`sudo apt install
  python3-tk` on Debian/Ubuntu; `python3-tkinter` on Fedora; the Python
  installer on Windows).

## Development

Self-contained tests live in `tests/` and generate their own DOCX fixtures:

```bash
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt   # pytest, python-docx (test-only)
python -m pytest tests -q
```

GitHub Actions runs the same suite on Windows and Linux.

Reviews with CodeRabbit are documented in [docs/coderabbit.md](docs/coderabbit.md).

`scripts/validate_docx.py` checks a generated `.docx` for OOXML structure
problems (element order, numbering references, `w:sectPr` placement,
control characters in `w:t`): `python scripts/validate_docx.py output.docx`.
It prints nothing and exits 0 when clean.

### Windows manual checklist

CI covers the engine on Windows, but verify these interactively there:

- drag a `.docx` onto the window and a `.py` into the code box
- **Page preview** with LibreOffice installed (`soffice.exe` detection)
- Consolas font rendering
- **Save** while the document is open in Word (atomic replace)

### Manual Word check

- open the output in Word
- confirm numbered lists restart for each new list
- confirm legal numbering shows 1 / 1.1 / 1.1.1
- confirm line breaks and tabs look right in text and in code
- confirm there is no "unreadable content" prompt
- insert a tall PNG and an SVG, then confirm in Word and LibreOffice that each sits in its own paragraph with text flowing above/below (no overlap, no squashed lines) and the SVG stays sharp
- run `python scripts/validate_docx.py output.docx` and expect no output and exit code 0
- if Word complains, note which part (numbering, styles, a table, media)

### Building a standalone bundle

Contributor step: build on each OS you ship (PyInstaller cannot cross-compile).

```bash
python -m pip install -r requirements-build.txt
./build_bundle.sh          # Linux / macOS
build_bundle.bat           # Windows
```

Output: `dist/MeikaDocs/` (onedir; ~200 MB, mostly Tk, PyMuPDF, Pillow and Pygments).
CI also builds the Windows installer (`installer/`) and the Linux AppImage
(`packaging/appimage/`) and attaches them to each release.
Unsigned builds trigger SmartScreen (Windows) or Gatekeeper (macOS) warnings. To sign, set
`WINDOWS_CERT_FILE` (+ `WINDOWS_CERT_PASSWORD`) for `signtool`, or `APPLE_SIGN_IDENTITY`
(+ `APPLE_NOTARY_PROFILE`) on macOS; Linux bundles get a SHA256 (and optional GPG) signature.

## License

[MIT](LICENSE): free to use, modify and distribute, with attribution.
