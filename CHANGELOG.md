# Changelog

## 1.27.0

- Block languages completed: blocks inserted from the code box
  carry the pane language automatically; manual choices persist
  in Markdown fence tags too (indented blocks stay session-only);
  Ctrl+Shift+L (configurable in Editor settings) opens the
  language menu for the block under the caret, in preview and
  Edit mode. Dismissing the menu or re-picking the active
  language changes nothing.
- Heading styles in Follow-document preview mode: heading font
  and size now come from the document's Heading styles (basedOn
  chains and theme fonts) when runs carry no direct formatting.
- Folding reworked: double-click a block (or press Enter in it)
  to fold/unfold — single click always selects, including the
  first line of an expanded block. Fold toggles update in place
  (no whole-preview repaint; selection and caret survive), and
  scroll anchoring is pixel-exact across fold toggles, Edit-mode
  toggles, and background rebuilds such as the async page-number
  rendering landing after a fresh load.
- Review fixes: unique language bookmark names so Word keeps
  every marker, theme fonts taking precedence over direct fonts,
  Markdown fence writes that refuse lossy decoding (non-UTF-8
  files are never corrupted) and preserve line endings, file
  modes and symlinks.
- CI now also runs the test suite on macOS.

## 1.26.0

- Working-copy save model: edits stay in a session copy until Save
  (Save As adopts its target); closing or opening another document
  with unsaved edits prompts Save / Discard / Cancel. Save warns
  when the file changed on disk or appears open in Word/LibreOffice,
  and a single rolling `.bak` beside the document is refreshed only
  when a save actually changes the file. All writes are atomic and
  preserve file permissions; Refresh now really reloads external edits.
- Edit mode reworked as a split gutter + editor pair (like the code
  pane): real typing, Enter creates paragraphs, deleting a line
  deletes it (numbering regenerates on commit), syntax colours
  follow the draft language and newly pasted blocks highlight,
  gutter clicks place the caret, Esc discards with confirmation,
  and Ctrl+S commits then saves. Toggling Edit mode or folding
  keeps your scroll anchor; single-line blocks are never folded.
- Headings: font size now encodes the level (H1 largest) in the
  preview and Edit mode; colour still encodes the numbering list.
- Block language can be set manually (right-click → Set block
  language): in Word documents the choice is stored in the file
  itself via a hidden bookmark (Save to keep it; Undo or Clear
  override removes it); in Markdown/PDF views it lasts for the
  session. The language guesser now handles Java/Go imports, JSON,
  JavaScript, C/PHP and bash functions correctly across DOCX,
  Markdown and PDF sources, and ghost suggestions follow the
  selected language.
- Detection: an isolated marginal line that reads as plain prose
  is no longer treated as a code block.
- Fix: opening a missing Markdown file now reports the error
  instead of crashing.

## 1.25.0

- Edit preview reworked: edit text and code lines directly in the
  normal-looking preview (gutter, badges and syntax colours stay),
  including inserting and deleting lines; toggling off applies
  everything as one undoable edit, and failures roll the file back
  while keeping your draft.
- Page numbers now follow LibreOffice-rendered pagination when
  available, so documents without stored breaks no longer report
  everything as page 1; the toolbar checkbox is labelled
  "Page number".
- Make image inline converts an anchored figure to an inline
  paragraph; figure captions follow the UI language.
- Move paragraph up/down (Alt+Up/Down), Duplicate paragraph with
  fresh bookmark/drawing identities, and a word count for the
  selected paragraph in the context strip.
- Automated LibreOffice render checks for inserted content.
- README trimmed to the main-window and settings screenshots,
  with a short demo video.

## 1.24.0

- Plain-text language mode: "text" is first in the language list
  (before Python; .txt files load into it). Typing prose in the
  code box and pressing Insert inserts plain paragraphs; Run and
  ghost suggestions stay off in this mode.
- Insert blank paragraph at the selected paragraph.
- Edit preview: toggle in the preview toolbar to edit paragraph
  and code lines directly in the preview; toggling off applies
  everything as one undoable edit (draft undo with Ctrl+Z while
  editing). Markdown sources commit by line span; PDF sources
  stay read-only.
- Make image inline converts an anchored figure to an inline
  paragraph; figure captions follow the UI language.
- Fixes from review: transactional preview-edit commits (the
  draft is kept for retry and the file restored on failure),
  correct run-text rewriting across formatted runs, Markdown
  spans after skipped comment lines, and duplicating the final
  section properties is now rejected.

## 1.23.0

- Insert text: code-box lines become plain paragraphs
  (after/before/replacing the selected paragraph).
- Quick heading actions: Set style, Promote/Demote (Ctrl+[ / Ctrl+])
  and a Page break before toggle on the selected paragraph.
- Insert caption: numbered Figure paragraphs below images,
  localized and gap-safe numbering.
- Insert table: bordered rows x columns with optional header row.
- Make image inline: converts an anchored (floating) figure to an
  inline paragraph so text sits above/below it everywhere.
- Move paragraph up/down (Alt+Up/Down) and Duplicate paragraph,
  with fresh bookmark/drawing identities in the copy; the context
  strip shows the selected paragraph's word count.
- Page badges are now a distinct [Page N] prefix (also on code and
  folded starts) and respect explicit false breaks and continuous
  sections.
- Automated LibreOffice render checks for inserted content; the
  placement combobox shows localized labels.
- Readability refactors (edit_paragraph, ensure_numbering and
  others) with unchanged detector output on the sample corpus.

## 1.22.0

- Insert text: the code-box contents can be inserted as plain
  paragraphs (after/before/replacing the selected paragraph).
- Quick heading actions: Set style (Normal, Heading 1-6, Title),
  Promote/Demote (Ctrl+[ / Ctrl+]) and a Page break before toggle
  on the selected paragraph - without touching its runs.
- Page badges are now a distinct [Page N] prefix on the first
  paragraph of each page (including code-block starts), and page
  assignment respects explicit false break values and continuous
  sections.
- Insert caption: a numbered Figure N paragraph below an image.
- Insert table: rows x columns with an optional shaded header
  row, inserted at the selected paragraph.
- The placement combobox shows localized After/Before/Replace
  labels while storing the same tokens as before.
- Schema fixes from review: table property order, SVG extension
  placement/URI, section-aware text width, relationship part
  registration for packages without one.
- README screenshots refreshed (page badges, Editor settings,
  Search & go-to popup).

## 1.21.1

- SVG image insertion always emits the svgBlip extension, so the
  generated structure no longer depends on whether a rasterizer
  (LibreOffice/Inkscape) is available on the machine.

## 1.21.0

- Search & go to: one popup (Go to… button, Ctrl+Shift+F, or Ctrl+F in the
  code box) searches both the document and the code box, groups the
  results, and jumps live as you arrow through them; an empty query lists
  the document outline (headings and code blocks).
- Keyboard navigation: Ctrl+Up/Down jumps between headings and
  Ctrl+Shift+Up/Down between code blocks in the preview.
- Per-document view memory: scroll position, selected paragraph and
  expanded blocks are restored when a document is reopened.
- Optional page numbers: a quiet [p.N] badge on the first paragraph of
  each page, from the page breaks stored in the file.
- Insert image: inline pictures in their own paragraph, fitted to the
  text width - including SVG with a PNG fallback - so text above and
  below behaves the same in Word and LibreOffice.
- The placement combobox shows localized labels while storing the same
  tokens as before.
- Fixed nested-blockquote fenced code losing its closing fence, and the
  flaky real-key editor tests (focus race in the test helper).
- Readability refactors with no behaviour change (detector output on the
  sample corpus is unchanged); README screenshots refreshed.

## 1.20.1

- Fixes from the CodeRabbit review of 1.20.0: the Chinese inserted-lines
  message swapped its line-count and paragraph arguments; switching the
  UI language now also refreshes generated preview labels; preview action
  buttons whose labels share a translation survive a language round trip;
  heading tags follow preview zoom changes without a rebuild.

## 1.20.0

- Bug fix: folded-block labels now follow the **Bold folded-block label**
  setting (the bold configuration previously sat on an unused tag, so the
  label stayed normal weight); the toggle applies live.
- Settings: batch toggles persist immediately, and **Reset settings** now
  also restores bold, batch, label-colour and UI-language defaults.
- UI localization completed: the whole interface (chrome, menus, dialogs,
  status messages, preview labels) is available in English, Bahasa
  Indonesia and Simplified Chinese, switchable live in Editor settings.
  A coverage test guards against unwrapped or untranslated strings.

## 1.19.1

- PDF extraction requires code evidence for small/proportional runs, so papers and
  tables no longer produce dozens of false code blocks (Attention 45 -> 16,
  BERT 36 -> 8) while real listings are kept.

## 1.19.0

- Preview: heading badges are grey metadata, code lines have their own inset band,
  folded labels read `[language] CODE BLOCK · N lines` in the language's GitHub
  Linguist colour (overridable in Editor settings), paragraph numbers stay aligned,
  tables read `[TABLE]` (no XML element names), search shows a match count
  (Shift+Enter = previous), Enter toggles a folded block, and folding keeps the
  clicked block in place.
- Recent documents are restored on launch (the menu used to be rebuilt too early).
- Repair: icon-font prefixes are removed with a warning, except/else/elif align
  inside nested suites, and comments no longer block a valid repair.
- Chinese/Japanese/Korean: CJK monospace font choices, a UTF-8 round-trip test and
  README notes.
- `docs/coderabbit.md`; the Editor settings dialog sizes itself to its content.

## 1.18.0

- 45 curated languages in the dropdown (validated Pygments lexers) with extension mappings.
- Code box: Ctrl+A selects all, and the right-click menu copies all code.
- Preview: Enter toggles a folded block, folding keeps the block in place, code lines get
  their own background band, Find shows a match count (Shift+Enter = previous), and the
  More menu has Recent documents.
- "Edit block" is available from the preview's right-click menu.
- Lines prefixed by icon-font glyphs are scored normally (imports, shell commands, SQL).
- Blank lines inside a listing stay in one code block; HTML is detected before Python.
- The find row keeps every control visible at the minimum window size; CI reports startup time.

## 1.17.0

- The window icon now ships inside the installed package (`pip install meikadocs` shows it).
- CLI: `insert_highlighted_code.py --version`.
- Releases include SHA256 checksums for the Windows and macOS assets (Linux ones stay GPG-signed).
- Coverage job in CI; Python 3.9 is the supported floor (was 3.8, untested).
- `run_gui.sh` falls back to `python3` when no `.venv` exists; the installer shows the license.
- The PyPI publish workflow now runs automatically after the packaging workflow on a tag.

## 1.16.1

- Windows installer (**Inno Setup**): Start-menu and desktop shortcuts, uninstaller,
  attached to releases next to the portable zip.
- **Legacy-glibc Linux bundle** built on Ubuntu 22.04 (glibc floor 2.14 reported in CI),
  for older distributions.
- Published to **PyPI** as `meikadocs` (`meikadocs` GUI and `meikadocs-cli`), with
  `pip install meikadocs` documented in the README.

## 1.16.0

- Codebase split into the **meikadocs** package (`meikadocs.engine` for the engine, GUI mixins for
  editor/preview/PDF view); the old module names remain as compatibility facades, and
  `python -m meikadocs` works alongside `python insert_code_gui.py`.
- Linux distribution as an **AppImage**; per-OS bundles are attached to releases.
- Linux release checksums are **GPG-signed** (`KEYS.asc`, `SHA256SUMS.asc`).
- CI: Python 3.9/3.12 matrix, a pyflakes lint job, and the macOS arm64 bundle.
- Added the SignPath **Code signing policy**; README restructured (grouped features, a
  user-facing prebuilt-app section, dependency list).

## 1.15.1

- Added per-OS standalone bundles (PyInstaller onedir) built in CI and attached to releases.
- CI installs the development requirements.

## 1.15.0

- Renamed the product to **MeikaDocs** (window title, About dialog, settings folder, README).
- Preview text is read-only but selectable/copyable; the selection stays visible over
  paragraph and search highlights, and the code editor's selection now wins over syntax colours.
- The code toolbar keeps every control visible (Run, Load, PDF/MD) at the minimum window size.
- Embedded images in the preview open in a popup; Esc closes it and the other popups.

## Unreleased

- Markdown support: `md_code.py` reads a README.md (fenced and indented code, ATX/setext headings, front matter skipped) read-only. **PDF / MD source…** shows it in the preview with every block clickable, **From PDF/MD…** and the code box's right-click menu import one block, dropping a `.md` file opens it, and "Save all blocks" names files by line (`block_01_L10.sh`).
- Nothing selected: the strip under the preview shrinks to one line (the preview gets the height); it grows back when a paragraph is selected. **Esc**, a click on the empty area below the list, or "Deselect (Esc)" in the right-click menu clears the selection (and cancels a pending block edit).
- Detector: program output set in the listing's own size (a run of at least three lines after a code block and at most two short label paragraphs, most lines not sentences, size below the prose size read from the document's own sentences) is now part of the block. On the real sample recall 0.912 -> 1.000 and precision 0.976 -> 0.989; 108 of 109 comparison documents are unchanged (the one that differs is that sample).
- Detector: a decorator must be `@name` or `@name(...)`; prose such as "@property / raise." no longer scores as code.

- Reading a document for the preview now decompresses only `document.xml`, `styles.xml` and `numbering.xml` (every part the read-only analysis can touch) instead of the whole package; saving paths still load everything. Byte-identical parts; real sample 56 → 29 ms.
- `_has_noise_ref` makes one walk over the paragraph instead of five. Identical on 8,780 paragraphs; the detector output was identical on 109 documents (synthetic corpus, 60 random documents with footnotes/fields/images, a real docx, a 3000-paragraph document).
- Added `tests/test_cache_staleness.py`: edits between reads, same text with different formatting, memo reset after an exception, per-pass contexts.

- Performance: `guess_language`, `_sentence_like` and `_content_score_line` are pure functions of their text and are now cached (preview rebuild of 300 blocks 256 ms -> 88 ms). Differential check against the previous version on 42 documents: identical flags, ranges, noise and scores.
- Performance (pure Python, no new dependency): `qn()` is cached and the run-property scan (size, first colour, colours) is one walk per paragraph, remembered for the length of one detection pass only. 3000 paragraphs 192 ms -> 143 ms on top of the earlier text cache; results are identical on 27 test documents (scores included).

## 1.14.0

- Review fixes: legal-numbering recognition follows OOXML booleans (bare `<w:isLgl/>`, levels 1-8); footnote marks, superscripts and PAGE/NUMPAGES fields no longer leak into detected text; `normalize_block(apply_noise_removal=True)` really removes the confirmed lines; a font *name* alone no longer makes PDF text fixed-pitch; `clear_manual_marks()` ends element-based marks when the document changes.

- **PDF source view**: "PDF source…" (or drop a PDF) shows the whole PDF in the preview, prose and headings as paragraphs and every code block clickable; double-click or right-click loads a block into the code box, "Save all PDF blocks as files…" exports them, "Back to document" returns. The PDF is never changed and Insert/Replace are blocked while it is shown.
- PDF extraction now also finds code set in a **proportional font** (Google Docs exports): content shape, indentation spaces, font family/size against the body text; fixed-pitch detection no longer fires on short words in tables.
- `numPr` is now inserted in schema order inside `w:pPr` (it was appended last, which Word may reject).

- Import code from PDF (button, drop, right-click): whole blocks across page breaks, running headers and footnotes dropped, two-column pages, line-number gutters removed, language guessed. PDFs are only read.
- The preview now uses the document-relative code detector, so listings written by other tools show as code; SQL, HTML, shell prompts/commands and YAML-style lines are recognised, not only Python/C-like code.
- Mark as code / Not code now survive a refresh; Normalize and Replace work on any detected block, asking before removing pasted page-header noise.
- Code typed into one paragraph with Shift+Enter keeps its lines when loaded for editing.
- New: "Load table text into code box" for listings kept in a one-cell Word table (read-only).

## 1.13.0

- Moved Insert placement, Fold code and Hide into the Find row, giving the preview more height.
- Made the selected-paragraph context a fixed-height, pixel-truncated three-line label.
- Replaced the autocomplete popup with optional inline ghost suggestions (default off; Tab accepts, Esc dismisses).
- Fixed ghost text so typing, Backspace and punctuation no longer combine with or block it.
- Preserved the preview scroll position when clicking a folded block or toggling Fold code.

## 1.12.6

- GUI tests now skip cleanly when tkinterdnd2 cannot load on Windows CI.

## 1.12.5

- Added an IDLE-like live syntax-highlighted editor with line numbers and current-line highlight.
- Added auto-indent, bracket/quote pairing and Ctrl+Space keyword autocomplete.
- Added Editor settings in More… with all features default-on and persisted.
- Applied syntax highlighting to detected code blocks in the document preview.
- Rewrote paragraph context with explicit labels and width-aware trimming.
- Preserved the preview scroll position when folding or expanding code blocks.

## 1.12.4 (unreleased)

- Compacted Code style into one row with tooltips replacing the inline hint.
- Widened the document preview pane and increased its text area.
- Grouped Save As Browse with Log and Page preview in Output.
- Put all five preview tools on one row with shorter labels and full tooltips.
- Set a fixed 35/65 left/right column ratio and aligned the log box with the preview scrollbar.

## 1.12.3

- Realigned Output into a controls group and a status/log/Page preview group.
- Replaced the cramped status label with a two-line read-only status textbox.
- Evenly distributed bottom-bar buttons and grouped preview actions into two rows.
- Promoted Page preview to Output and added Ctrl+Z / Ctrl+Y shortcuts.

## 1.12.2

- Fixed the tooltip corner flash by creating the tooltip window hidden and only
  showing it after its position has been clamped to the screen.

## 1.12.1

- Reverted: delayed tooltip positioning did not fix the corner flash.

## 1.12.0

- Moved the status/log control into **Output**, beside **Create .bak backup**, with a full session log dialog (Clear / Copy).
- Added action-state awareness: Insert, Save, Save As and More… entries disable when unavailable.
- Added preview font zoom (`−` / `+`) and persisted it in settings.
- Added tooltips to the structured-text dialog and wrapped tooltips to the screen.
- Added **About…** with the application version.
- Refreshed README screenshots and added captions describing each image.

## 1.11.1

- Corrected the README tooltip wording and made GUI tests skip cleanly when Tk cannot start.

## 1.11.0

- Reduced bottom-bar clutter with a **More…** menu.
- Added before/after insertion, Open result, Redo, Help popup and main-control tooltips.

## 1.10.0

- Added CLI style options, undo history rebuilt from backups and Reset settings.

## 1.9.0

- Added in-repo pytest suite, Windows/Linux CI, table-cell support and split-run find/replace.

## 1.8.0

- Added window-view persistence, language selector, style presets and opt-in page preview.

## 1.7.0

- Added backup browser, Ctrl+click multi-select styling and find/replace.

## 1.6.0 and earlier

- Code insertion/editing, structured text dialog, heading numbering repair,
  atomic writes, timestamped backups and the original GUI/CLI.

