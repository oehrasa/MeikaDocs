"""Small translation layer for the MeikaDocs UI.

Catalogs are plain dictionaries (a gettext ``.po`` pipeline can replace
them later without touching call sites). English is the source language
and the fallback for every missing entry. Every user-visible string is
wrapped with ``_()``; missing translations fall back to English rather
than breaking. ``tests/test_i18n.py`` checks catalog completeness.
"""
LANGUAGES = {
    "English": "en",
    "Bahasa Indonesia": "id",
    "中文（简体）": "zh_CN",
}

_ID = {
    ' 1 · Word document ': ' 1 · Dokumen Word ',
    ' 2 · Python code — paste here or load a .py file ': ' 2 · Kode Python — tempel di sini atau muat file .py ',
    ' 3 · Insertion point — click a paragraph ': ' 3 · Titik sisip — klik sebuah paragraf ',
    ' 4 · Code style ': ' 4 · Gaya kode ',
    ' 5 · Output ': ' 5 · Keluaran ',
    ' Editor ': ' Editor ',
    ' Replace selected cell paragraph ': ' Ganti paragraf sel yang dipilih ',
    ' Text style ': ' Gaya teks ',
    '(blank paragraph)': '(paragraf kosong)',

    'A PDF cannot be changed. Go back to the Word doc'
    'ument to replace a block.':
    'PDF tidak dapat diubah. Kembali ke dokumen Word '
    'untuk mengganti blok.',
    'About MeikaDocs': 'Tentang MeikaDocs',
    'About…': 'Tentang…',
    'Add another paragraph row': 'Tambahkan baris paragraf lain',
    'Add at least one non-empty row.': 'Tambahkan setidaknya satu baris yang tidak kosong.',

    'Add headings and numbered lists, or edit the sel'
    'ected paragraph':
    'Tambahkan judul dan daftar bernomor, atau edit p'
    'aragraf yang dipilih',
    'Add row': 'Tambah baris',

    'Add rows as new paragraphs at the chosen inserti'
    'on point':
    'Tambahkan baris sebagai paragraf baru di titik s'
    'isip yang dipilih',
    'Added block #%d to the batch (%d blocks).': 'Blok #%d ditambahkan ke batch (%d blok).',
    'All files': 'Semua file',
    'Apply': 'Terapkan',

    "Apply the selected paragraph's style to Ctrl+cli"
    'ck selections':
    'Terapkan gaya paragraf yang dipilih ke pilihan C'
    'trl+klik',

    'Apply this edit or these insertions; save from t'
    'he main window':
    'Terapkan edit atau sisipan ini; simpan dari jend'
    'ela utama',
    'Auto (theme)': 'Otomatis (tema)',
    'Auto-indent and pairing': 'Indentasi otomatis dan pemasangan',
    'BG:': 'BG:',
    'Back to document': 'Kembali ke dokumen',
    'Back to the Word document': 'Kembali ke dokumen Word',
    'Back to the document view.': 'Kembali ke tampilan dokumen.',
    'Background hex colour without #': 'Warna latar hex tanpa #',
    'Backups': 'Cadangan',
    'Batch block headers': 'Header blok batch',
    'Batch insert': 'Sisipan batch',
    'Body font:': 'Font isi:',
    'Bold code blocks': 'Blok kode tebal',
    'Bold folded-block label': 'Label blok terlipat tebal',
    'Bold headings': 'Judul tebal',
    'Browse…': 'Jelajahi…',
    'Cancel': 'Batal',
    'Cannot display this image.\n%s': 'Tidak dapat menampilkan gambar ini.\n%s',
    'Cannot read document': 'Tidak dapat membaca dokumen',
    'Choose a Markdown file with code': 'Pilih file Markdown yang berisi kode',
    'Choose a PDF or Markdown file': 'Pilih file PDF atau Markdown',
    'Choose a PDF or Markdown file with code': 'Pilih file PDF atau Markdown yang berisi kode',
    'Choose a Python file': 'Pilih file Python',
    'Choose a Word document': 'Pilih dokumen Word',
    'Choose a backup first.': 'Pilih cadangan terlebih dahulu.',
    'Choose a valid Word document first.': 'Pilih dokumen Word yang valid terlebih dahulu.',
    'Choose the Save As path': 'Pilih jalur Simpan Sebagai',
    'Choose the background colour': 'Pilih warna latar',
    'Clear': 'Bersihkan',
    'Clear code box': 'Bersihkan kotak kode',
    'Clear recent documents': 'Bersihkan dokumen terakhir',

    'Click a line in the document preview to choose w'
    'here to insert.':
    'Klik baris di pratinjau dokumen untuk memilih te'
    'mpat menyisipkan.',

    'Click a line in the preview to choose where to i'
    'nsert.':
    'Klik baris di pratinjau untuk memilih tempat men'
    'yisipkan.',
    'Click a line inside a code block first.': 'Klik baris di dalam blok kode terlebih dahulu.',
    'Close': 'Tutup',
    'Close the tool': 'Tutup alat',
    'Close without applying': 'Tutup tanpa menerapkan',
    'Code background color': 'Warna latar kode',
    'Code block edit cancelled.': 'Pengeditan blok kode dibatalkan.',
    'Code block label colour': 'Warna label blok kode',
    'Code block label:': 'Label blok kode:',
    'Collapse inserted code blocks in this preview only': 'Lipat blok kode yang disisipkan hanya di pratinjau ini',
    'Color:': 'Warna:',
    'Colour palette for highlighted code': 'Palet warna untuk kode yang disorot',
    'Colour…': 'Warna…',

    'Connect the selected heading to the previous hea'
    "ding's list":
    'Hubungkan judul yang dipilih ke daftar judul seb'
    'elumnya',
    'Context lines:': 'Baris konteks:',
    'Copied %d characters (column selection).': '%d karakter disalin (pilihan kolom).',
    'Copied %s (%d characters).': '%s disalin (%d karakter).',
    'Copied all %d characters from the code box.': 'Semua %d karakter disalin dari kotak kode.',
    'Copied style to %d paragraph(s)': 'Gaya disalin ke %d paragraf',
    'Copy': 'Salin',
    'Copy all code': 'Salin semua kode',
    'Copy block': 'Salin blok',
    'Copy paragraph': 'Salin paragraf',
    'Copy style': 'Salin gaya',
    'Could not read this Markdown file.\n%s': 'Tidak dapat membaca file Markdown ini.\n%s',
    'Could not read this PDF.\n%s': 'Tidak dapat membaca PDF ini.\n%s',
    'Could not read this file.\n%s': 'Tidak dapat membaca file ini.\n%s',
    'Create .bak backup': 'Buat cadangan .bak',

    'Ctrl+click other paragraphs first, then click Co'
    'py style.':
    'Ctrl+klik paragraf lain terlebih dahulu, lalu kl'
    'ik Salin gaya.',
    'Current cursor position': 'Posisi kursor saat ini',
    'Delete saved preferences': 'Hapus preferensi tersimpan',
    'Delete saved preferences and return to defaults?': 'Hapus preferensi tersimpan dan kembali ke default?',
    'Deselect (Esc)': 'Batalkan pilihan (Esc)',
    'Document not found: %s': 'Dokumen tidak ditemukan: %s',
    'Done': 'Selesai',
    'Dropped %s': 'Dijatuhkan %s',
    'Each heading style already uses a single list.': 'Setiap gaya judul sudah menggunakan satu daftar.',
    'Edit block': 'Edit blok',
    'Edit block (open in code box)': 'Edit blok (buka di kotak kode)',
    'Edit code block': 'Edit blok kode',

    'Edit or insert code next to a paragraph inside a'
    ' table':
    'Edit atau sisipkan kode di samping paragraf di d'
    'alam tabel',
    'Edit selected paragraph': 'Edit paragraf yang dipilih',

    'Edit the paragraph you selected, or insert new p'
    'aragraphs after it. Rows are applied in order.':
    'Edit paragraf yang Anda pilih, atau sisipkan par'
    'agraf baru setelahnya. Baris diterapkan beruruta'
    'n.',
    'Editing code block #%d — Insert will replace it.': 'Mengedit blok kode #%d — Sisipkan akan menggantinya.',
    'Editor settings': 'Pengaturan editor',
    'Editor settings…': 'Pengaturan editor…',
    'Empty the code box (also in the right-click menu)': 'Kosongkan kotak kode (juga di menu klik kanan)',
    'Enable Run code': 'Aktifkan Jalankan kode',
    'Enable Run code in Editor settings first.':
    'Aktifkan Jalankan kode di Pengaturan editor terl'
    'ebih dahulu.',
    'Enable batch code-block editing': 'Aktifkan pengeditan blok kode batch',
    'Enter text to find.': 'Masukkan teks untuk dicari.',
    'Export preset': 'Ekspor preset',
    'Export style preset': 'Ekspor preset gaya',
    'Exported preset to %s': 'Preset diekspor ke %s',

    'Fallback font for headings when not matching the'
    ' document style':
    'Font cadangan untuk judul bila tidak mengikuti g'
    'aya dokumen',
    'Fallback heading size in points': 'Ukuran judul cadangan dalam poin',

    'Find the code blocks in a PDF or Markdown file a'
    'nd load one into the code box (source files are '
    'only read)':
    'Temukan blok kode dalam file PDF atau Markdown d'
    'an muat satu ke kotak kode (file sumber hanya di'
    'baca)',
    'Find:': 'Cari:',
    'Fix headings': 'Perbaiki judul',
    'Fix heads': 'Perbaiki judul',
    'Fixed %d headings (list N%s)': '%d judul diperbaiki (daftar N%s)',
    'Fold code': 'Lipat kode',
    'Font size in points for body/list rows': 'Ukuran font dalam poin untuk baris isi/daftar',
    'Font size in points; Word stores half-points': 'Ukuran font dalam poin; Word menyimpan setengah poin',
    'Font used for body/list rows': 'Font untuk baris isi/daftar',
    'Font used for inserted code': 'Font untuk kode yang disisipkan',
    'Font:': 'Font:',
    'Heading #%d now follows heading #%d%s': 'Judul #%d sekarang mengikuti judul #%d%s',
    'Heading font:': 'Font judul:',
    'Help / shortcuts': 'Bantuan / pintasan',
    'Help — buttons and shortcuts': 'Bantuan — tombol dan pintasan',
    'Hide blank': 'Sembunyikan kosong',
    'Hide empty paragraphs in this preview only': 'Sembunyikan paragraf kosong hanya di pratinjau ini',
    'Highlight code blocks in preview': 'Sorot blok kode di pratinjau',
    'Image preview': 'Pratinjau gambar',
    'Import code from Markdown': 'Impor kode dari Markdown',
    'Import code from Markdown…': 'Impor kode dari Markdown…',
    'Import code from PDF': 'Impor kode dari PDF',
    'Import code from PDF…': 'Impor kode dari PDF…',
    'Import preset': 'Impor preset',
    'Import style preset': 'Impor preset gaya',
    'Imported Markdown block %s [%s]: %s': 'Blok Markdown %s [%s] diimpor: %s',
    'Imported PDF block %s [%s]: %s': 'Blok PDF %s [%s] diimpor: %s',
    'Imported preset from %s': 'Preset diimpor dari %s',
    'Indent size:': 'Ukuran indentasi:',
    'Inline ghost suggestions (Tab to accept)': 'Saran ghost sebaris (Tab untuk menerima)',
    'Insert': 'Sisipkan',
    'Insert code': 'Sisipkan kode',
    'Insert code here': 'Sisipkan kode di sini',
    'Insert failed': 'Penyisipan gagal',

    'Insert new content after or before the clicked p'
    'aragraph; choose Replace to overwrite the clicke'
    'd paragraph':
    'Sisipkan konten baru setelah atau sebelum paragr'
    'af yang diklik; pilih Ganti untuk menimpa paragr'
    'af yang diklik',
    'Insert new paragraphs': 'Sisipkan paragraf baru',

    'Insert the code box at the chosen paragraph (bef'
    'ore or after)':
    'Sisipkan kode dari kotak pada paragraf yang dipi'
    'lih (sebelum atau sesudah)',

    'Inserted %d highlighted lines after paragraph #%'
    'd\ninto %s%s':
    '%d baris tersorot disisipkan setelah paragraf #%'
    'd\nke %s%s',
    'Inserted %d line(s) in table cell': '%d baris disisipkan di sel tabel',
    'Inserted %d lines into %s': '%d baris disisipkan ke %s',

    'Insertion point\n  Click a paragraph in the previ'
    'ew. New content goes after it by\n  default; choo'
    "se 'before' in the Insert dropdown if needed.\n\nH"
    'eadings\n  [H4 · N7] = Heading 4 on numbering lis'
    't 7. Same colour and N\n  means the headings shar'
    'e one list. Use Match heading or Fix headings.\n\n'
    'Keyboard\n  Ctrl+S  Save        Ctrl+Shift+S  Sav'
    'e As\n  Ctrl+R  Refresh      Ctrl+F  Find\n  Esc  '
    '   Deselect the paragraph (or click the empty ar'
    'ea under the list)\n\nSearch & jump\n  Go to… / Ctr'
    'l+Shift+F  search both panes; arrows jump live\n '
    ' Ctrl+Up/Down  previous/next heading\n  Ctrl+Shif'
    't+Up/Down  previous/next code block\n  Ctrl+[ / C'
    'trl+]  promote/demote heading\n  Alt+Up/Down  mov'
    'e paragraph\n  Edit mode  toggle edits text in pl'
    'ace (toggle off applies)\n\nButtons\n  Insert code '
    '      add highlighted code at the chosen locatio'
    'n\n  Structured text   add headings/lists or edit'
    ' the selected paragraph\n  Settings             e'
    'ditor settings, preview colours, undo/redo, open'
    ' result, help\n\nEverything is written atomically;'
    ' backups are kept in backups/.':
    'Titik sisip\n  Klik sebuah paragraf di pratinjau.'
    ' Konten baru masuk setelahnya secara\n  default; '
    "pilih 'sebelum' di dropdown Sisipkan bila perlu."
    '\n\nJudul\n  [H4 · N7] = Judul 4 pada daftar penomo'
    'ran 7. Warna dan N yang sama\n  berarti judul-jud'
    'ul berbagi satu daftar. Gunakan Cocokkan judul a'
    'tau Perbaiki judul.\n\nPapan ketik\n  Ctrl+S  Simpa'
    'n        Ctrl+Shift+S  Simpan Sebagai\n  Ctrl+R  '
    'Muat ulang      Ctrl+F  Cari\n  Esc     Batalkan '
    'pilihan paragraf (atau klik area kosong di bawah'
    ' daftar)\n\nCari & lompat\n  Pergi ke… / Ctrl+Shift'
    '+F  cari di kedua panel; panah lompat langsung\n '
    ' Ctrl+Atas/Bawah  judul sebelumnya/berikutnya\n  '
    'Ctrl+Shift+Atas/Bawah  blok kode sebelumnya/beri'
    'kutnya\n  Ctrl+[ / Ctrl+]  naikkan/turunkan judul'
    '\n  Alt+Atas/Bawah  pindahkan paragraf\n  Mode edi'
    't  alihkan untuk mengedit teks di tempat (matika'
    'n untuk menerapkan)\n\nTombol\n  Sisipkan kode     '
    '  tambahkan kode tersorot di lokasi yang dipilih'
    '\n  Teks terstruktur   tambahkan judul/daftar ata'
    'u edit paragraf yang dipilih\n  Pengaturan       '
    '  pengaturan editor, warna pratinjau, urungkan/u'
    'langi, buka hasil, bantuan\n\nSemua ditulis secara'
    ' atomik; cadangan disimpan di backups/.',
    'JSON preset': 'Preset JSON',
    'Language of the code in the box': 'Bahasa kode di kotak',
    'Language switched to %s.': 'Bahasa diganti ke %s.',

    'Latest status message — use Log… for the full se'
    'ssion history':
    'Pesan status terakhir — gunakan Log… untuk riway'
    'at sesi lengkap',
    'Level': 'Level',
    'Likely code block': 'Kemungkinan blok kode',
    'Line numbers + current line': 'Nomor baris + baris saat ini',
    'List level 1–4': 'Level daftar 1–4',
    'Live syntax highlighting': 'Penyorotan sintaks langsung',
    'Load': 'Muat',

    'Load a source file into the code box; language i'
    's detected from its extension':
    'Muat file sumber ke kotak kode; bahasa dideteksi'
    ' dari ekstensinya',
    'Load a style preset': 'Muat preset gaya',
    'Load code': 'Muat kode',
    'Load table': 'Muat tabel',
    'Load table text into code box': 'Muat teks tabel ke kotak kode',

    'Load the clicked code block into the editor; Ins'
    'ert code then replaces it':
    'Muat blok kode yang diklik ke editor; Sisipkan k'
    'ode lalu menggantinya',
    'Load this PDF block into code box': 'Muat blok PDF ini ke kotak kode',
    'Loaded %d elements from %s': '%d elemen dimuat dari %s',
    'Loaded %s (encoding %s)': '%s dimuat (encoding %s)',
    'Loaded %s block %s [%s]: %s': 'Blok %s %s [%s] dimuat: %s',
    'Loaded code from %s': 'Kode dimuat dari %s',

    'Loaded the table text into the code box (the tab'
    'le itself is unchanged).':
    'Teks tabel dimuat ke kotak kode (tabel itu sendi'
    'ri tidak berubah).',
    'Load…': 'Muat…',
    'Log cleared': 'Log dibersihkan',
    'Log…': 'Log…',
    'Make heading rows bold': 'Buat baris judul tebal',
    'Make the preview text larger': 'Perbesar teks pratinjau',
    'Make the preview text smaller': 'Perkecil teks pratinjau',
    'Mark selection as code': 'Tandai pilihan sebagai kode',
    'Markdown': 'Markdown',
    'Markdown source': 'Sumber Markdown',
    'Match case': 'Cocokkan huruf besar/kecil',
    'Match head': 'Cocokkan judul',
    'Match heading': 'Cocokkan judul',
    'Match heading style': 'Ikuti gaya judul',
    'MeikaDocs': 'MeikaDocs',

    'MeikaDocs\nVersion %s\n\nCross-platform editor for '
    'lab reports: highlighted code blocks,\nheadings a'
    'nd lists, table cells, backups and undo/redo.\n\nM'
    'IT License — see LICENSE.':
    'MeikaDocs\nVersi %s\n\nEditor lintas platform untuk'
    ' laporan lab: blok kode tersorot,\njudul dan daft'
    'ar, sel tabel, cadangan dan urungkan/ulangi.\n\nLi'
    'sensi MIT — lihat LICENSE.',


    'Newest first. Restoring keeps a snapshot of the '
    'current file.':
    'Terbaru dulu. Pemulihan menyimpan cuplikan file '
    'saat ini.',
    'Next match (or Enter in Find)': 'Kecocokan berikutnya (atau Enter di Cari)',
    'No .bak file for this document.': 'Tidak ada file .bak untuk dokumen ini.',
    'No backups found for this document.': 'Tidak ada cadangan ditemukan untuk dokumen ini.',

    'No code blocks detected. Scanned pages have no t'
    'ext to read.':
    'Tidak ada blok kode terdeteksi. Halaman hasil pi'
    'ndaian tidak memiliki teks untuk dibaca.',
    'No code blocks found in this file.': 'Tidak ada blok kode ditemukan dalam file ini.',
    'No code to run': 'Tidak ada kode untuk dijalankan',
    'No document loaded.': 'Tidak ada dokumen dimuat.',
    'No document on disk to reload.': 'Tidak ada dokumen di disk untuk dimuat ulang.',
    'No earlier numbered heading found.': 'Tidak ada judul bernomor sebelumnya ditemukan.',
    'No embedded image found in this paragraph.': 'Tidak ada gambar tertanam ditemukan di paragraf ini.',
    'No recent documents': 'Tidak ada dokumen terakhir',
    'No saved document to open.': 'Tidak ada dokumen tersimpan untuk dibuka.',
    'No saved document to write to.': 'Tidak ada dokumen tersimpan untuk ditulis.',

    'No text found. Scanned pages have no text to rea'
    'd.':
    'Tidak ada teks ditemukan. Halaman hasil pindaian'
    ' tidak memiliki teks untuk dibaca.',
    'Normalize': 'Normalisasi',
    'Normalize this block…': 'Normalisasi blok ini…',
    'Not code': 'Bukan kode',
    'Nothing to redo.': 'Tidak ada yang perlu diulangi.',
    'Nothing to undo in this session.': 'Tidak ada yang perlu diurungkan dalam sesi ini.',
    'Numbering': 'Penomoran',

    'Numbering format: None, Keep existing, Continue '
    'previous, or a list style':
    'Format penomoran: Tidak ada, Pertahankan, Lanjut'
    'kan sebelumnya, atau gaya daftar',

    'Open a PDF or Markdown file with "PDF / MD sourc'
    'e…" first.':
    'Buka file PDF atau Markdown dengan "Sumber PDF /'
    ' MD…" terlebih dahulu.',
    'Open result': 'Buka hasil',
    'Open the full session log with Clear and Copy buttons': 'Buka log sesi lengkap dengan tombol Bersihkan dan Salin',
    'Opened %s': 'Dibuka %s',
    'Optional text colour as six hex digits, without #': 'Warna teks opsional sebagai enam digit heks, tanpa #',
    'Overwrite document': 'Timpa dokumen',
    'PDF': 'PDF',
    'PDF / MD source…': 'Sumber PDF / MD…',
    'PDF or Markdown': 'PDF atau Markdown',
    'PDF source': 'Sumber PDF',
    'PDF/MD…': 'PDF/MD…',
    'Page preview': 'Pratinjau halaman',

    'Paragraph #%d marked as %s (until the document c'
    'hanges)':
    'Paragraf #%d ditandai sebagai %s (hingga dokumen'
    ' berubah)',

    'Paragraph style: Normal or a heading style from '
    'the document':
    'Gaya paragraf: Normal atau gaya judul dari dokum'
    'en',
    'Pick…': 'Pilih…',
    'Preview colors': 'Warna pratinjau',
    'Preview error': 'Kesalahan pratinjau',
    'Previous match (or Shift+Enter in Find)': 'Kecocokan sebelumnya (atau Shift+Enter di Cari)',
    'Python source': 'Sumber Python',

    'Python syntax is checked live; other languages a'
    're not checked':
    'Sintaks Python diperiksa langsung; bahasa lain t'
    'idak diperiksa',
    'Quit': 'Keluar',
    'Recent documents': 'Dokumen terakhir',
    'Redo': 'Ulangi',
    'Redone last change': 'Perubahan terakhir diulangi',
    'Refresh': 'Muat ulang',
    'Reloaded %s': 'Dimuat ulang %s',

    'Remove %d line(s) that look like pasted page noi'
    'se?\n\n%s':
    'Hapus %d baris yang tampak seperti noise halaman'
    ' yang ditempel?\n\n%s',
    'Remove noise': 'Hapus noise',
    'Render the document pages through LibreOffice': 'Render halaman dokumen melalui LibreOffice',
    'Rendering pages with LibreOffice…': 'Merender halaman dengan LibreOffice…',
    'Replace': 'Ganti',
    'Replace %d blocks': 'Ganti %d blok',
    'Replace all': 'Ganti semua',
    'Replace block': 'Ganti blok',
    'Replace code block #%d?': 'Ganti blok kode #%d?',
    'Replace text': 'Ganti teks',
    'Replace the current document with its .bak backup?': 'Ganti dokumen saat ini dengan cadangan .bak-nya?',
    'Replace with:': 'Ganti dengan:',
    'Replaced %d code blocks': '%d blok kode diganti',
    'Replaced %d code blocks%s': '%d blok kode diganti%s',
    'Replaced %d text node(s)': '%d node teks diganti',
    'Replaced code block #%d (%d lines)': 'Blok kode #%d diganti (%d baris)',
    'Replaced code block #%d with %d highlighted lines%s': 'Blok kode #%d diganti dengan %d baris tersorot%s',
    'Replaced paragraph #%d': 'Paragraf #%d diganti',
    'Replaced paragraph #%d with inserted content%s': 'Paragraf #%d diganti dengan konten yang disisipkan%s',
    'Replaced table cell paragraph': 'Paragraf sel tabel diganti',
    'Replace…': 'Ganti…',
    'Reset settings': 'Atur ulang pengaturan',
    'Restore': 'Pulihkan',
    'Restore .bak': 'Pulihkan .bak',
    'Restore selected': 'Pulihkan yang dipilih',
    'Restored %s': 'Dipulihkan %s',
    'Restored from %s': 'Dipulihkan dari %s',

    'Restyle or rewrite the paragraph you clicked in '
    'the preview':
    'Ubah gaya atau tulis ulang paragraf yang Anda kl'
    'ik di pratinjau',
    'Run': 'Jalankan',
    'Run code': 'Jalankan kode',
    'Run finished': 'Jalankan selesai',
    'Run output': 'Keluaran jalankan',
    'Run the current Python code in a temporary directory': 'Jalankan kode Python saat ini di direktori sementara',
    'Running code...': 'Menjalankan kode...',
    'Save': 'Simpan',
    'Sandbox (no network, read-only files)': 'Sandbox (tanpa jaringan, berkas hanya-baca)',
    'This runs the code with your full user privileges. Continue?':
    'Kode ini dijalankan dengan hak akses penuh pengguna Anda. Lanjutkan?',
    'Save As': 'Simpan Sebagai',
    'Save As…': 'Simpan sebagai…',
    'Save PDF code blocks to…': 'Simpan blok kode PDF ke…',
    'Save a copy of the current document': 'Simpan salinan dokumen saat ini',

    'Save a copy of the current document to a new fil'
    'e (Ctrl+Shift+S)':
    'Simpan salinan dokumen saat ini ke file baru (Ct'
    'rl+Shift+S)',
    'Save all PDF blocks as files…': 'Simpan semua blok PDF sebagai file…',
    'Save as:': 'Simpan sebagai:',
    'Save blocks': 'Simpan blok',
    'Save result as': 'Simpan hasil sebagai',
    'Save the current result to its output path (Ctrl+S)': 'Simpan hasil saat ini ke jalur keluarannya (Ctrl+S)',
    'Save this style as a JSON preset': 'Simpan gaya ini sebagai preset JSON',
    'Saved %d block(s) to %s': '%d blok disimpan ke %s',
    'Saved %s': 'Disimpan %s',
    'Saved copy to %s; active document is now %s': 'Salinan disimpan ke %s; dokumen aktif sekarang %s',
    'Search paragraph text or type a paragraph number': 'Cari teks paragraf atau ketik nomor paragraf',
    'Select a cell paragraph first.': 'Pilih paragraf sel terlebih dahulu.',
    'Select a heading in the preview first.': 'Pilih judul di pratinjau terlebih dahulu.',
    'Select a row that is a one-column table first.':
    'Pilih baris yang merupakan tabel satu kolom terl'
    'ebih dahulu.',
    'Select all (Ctrl+A)': 'Pilih semua (Ctrl+A)',
    'Session log': 'Log sesi',
    'Settings reset to defaults': 'Pengaturan diatur ulang ke default',

    'Show a PDF or Markdown (README.md) file in the p'
    'review: its code blocks become clickable, double'
    '-click one to load it into the code box. The PDF'
    ' is never changed.':
    'Tampilkan file PDF atau Markdown (README.md) di '
    'pratinjau: blok kodenya dapat diklik, klik dua k'
    'ali untuk memuat ke kotak kode. PDF tidak pernah'
    ' diubah.',
    'Size (pt):': 'Ukuran (pt):',
    'Size:': 'Ukuran:',
    'Start': 'Mulai',
    'Start number for a new list (default 1)': 'Nomor awal untuk daftar baru (default 1)',

    'Structured editing of Word is unavailable while '
    'a PDF source is open.':
    'Pengeditan Word terstruktur tidak tersedia selag'
    'i sumber PDF terbuka.',
    'Structured text': 'Teks terstruktur',
    'Structured text — headings and lists': 'Teks terstruktur — judul dan daftar',
    'Structured text…': 'Teks terstruktur…',
    'Style': 'Gaya',
    'Syntax warning': 'Peringatan sintaks',
    'Table / row / cell / para': 'Tabel / baris / sel / paragraf',
    'Table cell': 'Sel tabel',
    'Text': 'Teks',

    'The blocks were edited across their boundaries. '
    'Keep the block headers intact (Editor settings) '
    'or undo the edits.':
    'Blok telah diedit melintasi batasnya. Pertahanka'
    'n header blok tetap utuh (Pengaturan editor) ata'
    'u urungkan edit.',
    'The code box is empty.': 'Kotak kode kosong.',

    'The code has a syntax error on line %s:\n%s\n\nInse'
    'rt anyway?':
    'Kode memiliki kesalahan sintaks pada baris %s:\n%'
    's\n\nTetap sisipkan?',
    'The image part is missing from the document: %s': 'Bagian gambar hilang dari dokumen: %s',

    'The preview shows a PDF (read-only). Use "Back t'
    'o the Word document" first, then choose where to'
    ' insert.':
    'Pratinjau menampilkan PDF (hanya baca). Gunakan '
    '"Kembali ke dokumen Word" terlebih dahulu, lalu '
    'pilih tempat menyisipkan.',
    'The selected paragraph is not a heading.': 'Paragraf yang dipilih bukan judul.',

    'The selected paragraph is not part of an inserte'
    'd code block.':
    'Paragraf yang dipilih bukan bagian dari blok kod'
    'e yang disisipkan.',
    'Theme:': 'Tema:',
    'This PDF has no code blocks.': 'PDF ini tidak memiliki blok kode.',

    'This block was matched by content score, not by '
    'an explicit code style. Normalize it anyway?':
    'Blok ini cocok berdasarkan skor konten, bukan ga'
    'ya kode eksplisit. Tetap normalisasi?',
    'This document has no table paragraphs.': 'Dokumen ini tidak memiliki paragraf tabel.',
    'This file is empty.': 'File ini kosong.',
    'This replaces code block #%d.\n\n%s': 'Ini menggantikan blok kode #%d.\n\n%s',
    'UI language:': 'Bahasa UI:',
    'Undid: %s': 'Diurungkan: %s',
    'Undo': 'Urungkan',
    'Unify every heading style onto one numbering list': 'Satukan setiap gaya judul ke satu daftar penomoran',

    'Use "Normalize this block…" on a block in the pr'
    'eview first.':
    'Gunakan "Normalisasi blok ini…" pada blok di pra'
    'tinjau terlebih dahulu.',

    "Use the document's Heading style font and size ("
    'e.g. Heading 4 = 13 pt)':
    'Gunakan font dan ukuran gaya Heading dokumen (mi'
    's. Heading 4 = 13 pt)',
    'Where the code in the box came from': 'Asal kode di kotak',
    'Word document': 'Dokumen Word',
    '[%s] CODE BLOCK · %d lines (%sdouble-click to expand)\n': '[%s] BLOK KODE '
    '· %d baris (%sklik dua kali untuk memperluas)\n',
    '[IMAGE]': '[GAMBAR]',
    '[TABLE]': '[TABEL]',
    'likely, ': 'kemungkinan, ',
    'optional hex, no #': 'heks opsional, tanpa #',
    'Search & go to': 'Cari & pergi ke',
    'Go to…': 'Pergi ke…',
    'Search both panes and jump to a result (Ctrl+Shift+F)': 'Cari di kedua panel dan lompat ke hasil (Ctrl+Shift+F)',
    'Document': 'Dokumen',
    'Code box': 'Kotak kode',
    'No matches': 'Tidak ada kecocokan',
    '+%d more': '+%d lagi',
    'Heading %s': 'Judul %s',
    'Code': 'Kode',
    'Table': 'Tabel',
    'Paragraph': 'Paragraf',
    'After': 'Sesudah',
    'Before': 'Sebelum',
    'Show a page badge on the first paragraph of each'
    ' page (from the stored page breaks)':
    'Tampilkan badge halaman di paragraf pertama seti'
    'ap halaman (dari pemisah halaman tersimpan)',
    'Insert image': 'Sisipkan gambar',
    'Insert image…': 'Sisipkan gambar…',
    'Images': 'Gambar',
    'Inserted image.': 'Gambar disisipkan.',
    'The SVG was embedded without a PNG fallback.': 'SVG disematkan tanpa fallback PNG.',
    'Insert text from code box': 'Sisipkan teks dari kotak kode',
    'Inserted %d paragraph(s).': 'Disisipkan %d paragraf.',
    'Set style': 'Atur gaya',
    'Promote heading': 'Naikkan level judul',
    'Demote heading': 'Turunkan level judul',
    'Page break before': 'Pemisah halaman sebelum',
    'Normal': 'Normal',
    'Title': 'Judul',
    'Insert caption': 'Sisipkan keterangan',
    'Select an image paragraph first.': 'Pilih paragraf gambar terlebih dahulu.',
    'Insert table…': 'Sisipkan tabel…',
    'Rows:': 'Baris:',
    'Columns:': 'Kolom:',
    'Header row': 'Baris header',
    'Make image inline': 'Jadikan gambar sebaris',
    'Figure %d': 'Gambar %d',
    'Move paragraph': 'Pindahkan paragraf',
    'Move paragraph up': 'Pindahkan paragraf ke atas',
    'Move paragraph down': 'Pindahkan paragraf ke bawah',
    'Duplicate paragraph': 'Duplikat paragraf',
    '%d words': '%d kata',
    'Insert text': 'Sisipkan teks',
    'Insert blank paragraph': 'Sisipkan paragraf kosong',
    'Plain text cannot be run.': 'Teks biasa tidak dapat dijalankan.',
    'Batch insert works with code blocks only.': 'Sisipan batch hanya untuk blok kode.',
    'Edit the preview text directly; toggle off to ap'
    'ply (Ctrl+Z undoes the applied edit)':
    'Edit teks pratinjau secara langsung; matikan unt'
    'uk menerapkan (Ctrl+Z membatalkan edit yang dite'
    'rapkan)',
    'Editing preview: toggle off to apply changes.': 'Mengedit pratinjau: matikan untuk menerapkan perubahan.',
    'The PDF source is read-only in the preview.': 'Sumber PDF hanya-baca di pratinjau.',
    'Page number': 'Nomor halaman',
    'Edit mode': 'Mode edit',
    'Preview font:': 'Font pratinjau:',
    'Follow document': 'Ikuti dokumen',
    'UI font': 'Font UI',
    'Edit mode key:': 'Tombol Mode edit:',
    'Page number key:': 'Tombol Nomor halaman:',
    'Fold code key:': 'Tombol Lipat kode:',
    'Settings': 'Pengaturan',
    'Settings: Editor settings, Preview colors, Refre'
    'sh, Undo/Redo, Open the result, Restore, Replace'
    ', Help, About':
    'Pengaturan: Pengaturan editor, Warna pratinjau, '
    'Muat ulang, Urungkan/Ulangi, Buka hasil, Pulihka'
    'n, Ganti, Bantuan, Tentang',
    'Insert the code-box text as plain paragraphs at '
    'the selected paragraph':
    'Sisipkan teks kotak kode sebagai paragraf biasa '
    'pada paragraf yang dipilih',
    'Plain text': 'Teks biasa',
    'Working…': 'Memproses…',
    'Unsaved changes': 'Perubahan belum disimpan',
    'The document has unsaved changes. Save them now?':
    'Dokumen memiliki perubahan yang belum disimpan. Simpan sekarang?',
    'Editing preview: unsaved changes': 'Mengedit pratinjau: perubahan belum diterapkan',
    'Discard the preview edits?': 'Buang edit pratinjau?',
    'Set block language': 'Atur bahasa blok',
    'Clear override': 'Hapus penimpaan manual',
    'Select a line inside a code block first.': 'Pilih baris di dalam blok kode terlebih dahulu.',
    'Block language set to %s for this session.': 'Bahasa blok diatur ke %s untuk sesi ini.',
    'Block language override cleared.': 'Penimpaan bahasa blok dihapus.',
    'Block language saved in the document '
    '(use Save to keep it in the file).': 'Bahasa blok disimpan dalam dokumen '
    '(gunakan Simpan agar tetap di berkas).',
    'Block language marker cleared '
    '(use Save to keep it in the file).': 'Penanda bahasa blok dihapus '
    '(gunakan Simpan agar tetap di berkas).',
    'CODE BLOCK · %d lines (likely, double-click to expand)\n': 'BLOK KODE '
    '· %d baris (kemungkinan, klik dua kali untuk membuka)\n',
    'The file changed on disk since you opened it. Overwrite the on-disk '
    'version with your working copy? (No reloads the on-disk version, '
    'discarding working-copy edits.)': 'Berkas berubah di disk sejak Anda '
    'membukanya. Timpa versi di disk dengan salinan kerja Anda? (Tidak '
    'memuat ulang versi di disk, membuang edit salinan kerja.)',
    'Save cancelled.': 'Penyimpanan dibatalkan.',
    'Block language key:': 'Tombol bahasa blok:',
    'This file appears open in LibreOffice or Word (%s). Continue anyway?':
    'Berkas ini tampaknya terbuka di LibreOffice atau Word (%s). '
    'Lanjutkan?',
    'Recover': 'Pulihkan',
    'Recover unsaved changes to %s (from %s)?':
    'Pulihkan perubahan yang belum disimpan pada %s (dari %s)?',
    'Recovered unsaved changes to %s':
    'Perubahan yang belum disimpan pada %s telah dipulihkan',
}

_ZH = {
    ' 1 · Word document ': ' 1 · Word 文档 ',
    ' 2 · Python code — paste here or load a .py file ': ' 2 · Python 代码 — 在此粘贴或加载 .py 文件 ',
    ' 3 · Insertion point — click a paragraph ': ' 3 · 插入点 — 单击段落 ',
    ' 4 · Code style ': ' 4 · 代码样式 ',
    ' 5 · Output ': ' 5 · 输出 ',
    ' Editor ': ' 编辑器 ',
    ' Replace selected cell paragraph ': ' 替换所选单元格段落 ',
    ' Text style ': ' 文本样式 ',
    '(blank paragraph)': '（空段落）',

    'A PDF cannot be changed. Go back to the Word doc'
    'ument to replace a block.': 'PDF 无法修改。返回 Word 文档以替换代码块。',
    'About MeikaDocs': '关于 MeikaDocs',
    'About…': '关于…',
    'Add another paragraph row': '添加另一段落行',
    'Add at least one non-empty row.': '至少添加一行非空内容。',

    'Add headings and numbered lists, or edit the sel'
    'ected paragraph': '添加标题和编号列表，或编辑所选段落',
    'Add row': '添加行',

    'Add rows as new paragraphs at the chosen inserti'
    'on point': '在所选插入点将各行添加为新段落',
    'Added block #%d to the batch (%d blocks).': '已将代码块 #%d 添加到批处理（共 %d 个）。',
    'All files': '所有文件',
    'Apply': '应用',

    "Apply the selected paragraph's style to Ctrl+cli"
    'ck selections': '将所选段落的样式应用到 Ctrl+单击的选择',

    'Apply this edit or these insertions; save from t'
    'he main window': '应用此编辑或插入；在主窗口中保存',
    'Auto (theme)': '自动（主题）',
    'Auto-indent and pairing': '自动缩进与成对补全',
    'BG:': '背景：',
    'Back to document': '返回文档',
    'Back to the Word document': '返回 Word 文档',
    'Back to the document view.': '返回文档视图。',
    'Background hex colour without #': '不带 # 的背景十六进制颜色',
    'Backups': '备份',
    'Batch block headers': '批处理块标题',
    'Batch insert': '批量插入',
    'Body font:': '正文字体：',
    'Bold code blocks': '代码块加粗',
    'Bold folded-block label': '折叠块标签加粗',
    'Bold headings': '标题加粗',
    'Browse…': '浏览…',
    'Cancel': '取消',
    'Cannot display this image.\n%s': '无法显示此图像。\n%s',
    'Cannot read document': '无法读取文档',
    'Choose a Markdown file with code': '选择包含代码的 Markdown 文件',
    'Choose a PDF or Markdown file': '选择 PDF 或 Markdown 文件',
    'Choose a PDF or Markdown file with code': '选择包含代码的 PDF 或 Markdown 文件',
    'Choose a Python file': '选择 Python 文件',
    'Choose a Word document': '选择 Word 文档',
    'Choose a backup first.': '请先选择备份。',
    'Choose a valid Word document first.': '请先选择有效的 Word 文档。',
    'Choose the Save As path': '选择另存为路径',
    'Choose the background colour': '选择背景颜色',
    'Clear': '清除',
    'Clear code box': '清空代码框',
    'Clear recent documents': '清除最近文档',

    'Click a line in the document preview to choose w'
    'here to insert.': '单击文档预览中的行以选择插入位置。',
    'Click a line in the preview to choose where to insert.': '单击预览中的行以选择插入位置。',
    'Click a line inside a code block first.': '请先单击代码块中的行。',
    'Close': '关闭',
    'Close the tool': '关闭工具',
    'Close without applying': '不应用直接关闭',
    'Code background color': '代码背景颜色',
    'Code block edit cancelled.': '代码块编辑已取消。',
    'Code block label colour': '代码块标签颜色',
    'Code block label:': '代码块标签：',
    'Collapse inserted code blocks in this preview only': '仅在此预览中折叠已插入的代码块',
    'Color:': '颜色：',
    'Colour palette for highlighted code': '高亮代码的颜色板',
    'Colour…': '颜色…',

    'Connect the selected heading to the previous hea'
    "ding's list": '将所选标题连接到上一个标题的列表',
    'Context lines:': '上下文行数：',
    'Copied %d characters (column selection).': '已复制 %d 个字符（列选择）。',
    'Copied %s (%d characters).': '已复制 %s（%d 个字符）。',
    'Copied all %d characters from the code box.': '已从代码框复制全部 %d 个字符。',
    'Copied style to %d paragraph(s)': '已将样式复制到 %d 个段落',
    'Copy': '复制',
    'Copy all code': '复制全部代码',
    'Copy block': '复制代码块',
    'Copy paragraph': '复制段落',
    'Copy style': '复制样式',
    'Could not read this Markdown file.\n%s': '无法读取此 Markdown 文件。\n%s',
    'Could not read this PDF.\n%s': '无法读取此 PDF。\n%s',
    'Could not read this file.\n%s': '无法读取此文件。\n%s',
    'Create .bak backup': '创建 .bak 备份',

    'Ctrl+click other paragraphs first, then click Co'
    'py style.': '先 Ctrl+单击其他段落，然后单击复制样式。',
    'Current cursor position': '当前光标位置',
    'Delete saved preferences': '删除已保存的首选项',
    'Delete saved preferences and return to defaults?': '删除已保存的首选项并恢复默认值？',
    'Deselect (Esc)': '取消选择 (Esc)',
    'Document not found: %s': '未找到文档：%s',
    'Done': '完成',
    'Dropped %s': '已丢弃 %s',
    'Each heading style already uses a single list.': '每个标题样式已经使用单个列表。',
    'Edit block': '编辑代码块',
    'Edit block (open in code box)': '编辑代码块（在代码框中打开）',
    'Edit code block': '编辑代码块',
    'Edit or insert code next to a paragraph inside a table': '编辑或在表格内段落旁插入代码',
    'Edit selected paragraph': '编辑所选段落',

    'Edit the paragraph you selected, or insert new p'
    'aragraphs after it. Rows are applied in order.': '编辑所选段落，或在其后插入新段落。各行按顺序应用。',
    'Editing code block #%d — Insert will replace it.': '正在编辑代码块 #%d — 插入将替换它。',
    'Editor settings': '编辑器设置',
    'Editor settings…': '编辑器设置…',
    'Empty the code box (also in the right-click menu)': '清空代码框（右键菜单中也有）',
    'Enable Run code': '启用运行代码',
    'Enable Run code in Editor settings first.': '请先在编辑器设置中启用运行代码。',
    'Enable batch code-block editing': '启用代码块批处理编辑',
    'Enter text to find.': '输入要查找的文本。',
    'Export preset': '导出预设',
    'Export style preset': '导出样式预设',
    'Exported preset to %s': '预设已导出到 %s',

    'Fallback font for headings when not matching the'
    ' document style': '不匹配文档样式时标题的备用字体',
    'Fallback heading size in points': '备用标题字号（磅）',

    'Find the code blocks in a PDF or Markdown file a'
    'nd load one into the code box (source files are '
    'only read)': '在 PDF 或 Markdown 文件中查找代码块，并将一个加载到代码框（源文件只读）',
    'Find:': '查找：',
    'Fix headings': '修复标题',
    'Fix heads': '修复标题',
    'Fixed %d headings (list N%s)': '已修复 %d 个标题（列表 N%s）',
    'Fold code': '折叠代码',
    'Font size in points for body/list rows': '正文/列表行的字号（磅）',
    'Font size in points; Word stores half-points': '字号（磅）；Word 以半磅存储',
    'Font used for body/list rows': '正文/列表行使用的字体',
    'Font used for inserted code': '插入代码使用的字体',
    'Font:': '字体：',
    'Heading #%d now follows heading #%d%s': '标题 #%d 现在跟随标题 #%d%s',
    'Heading font:': '标题字体：',
    'Help / shortcuts': '帮助 / 快捷键',
    'Help — buttons and shortcuts': '帮助 — 按钮与快捷键',
    'Hide blank': '隐藏空白',
    'Hide empty paragraphs in this preview only': '仅在此预览中隐藏空段落',
    'Highlight code blocks in preview': '在预览中高亮代码块',
    'Image preview': '图像预览',
    'Import code from Markdown': '从 Markdown 导入代码',
    'Import code from Markdown…': '从 Markdown 导入代码…',
    'Import code from PDF': '从 PDF 导入代码',
    'Import code from PDF…': '从 PDF 导入代码…',
    'Import preset': '导入预设',
    'Import style preset': '导入样式预设',
    'Imported Markdown block %s [%s]: %s': '已导入 Markdown 代码块 %s [%s]：%s',
    'Imported PDF block %s [%s]: %s': '已导入 PDF 代码块 %s [%s]：%s',
    'Imported preset from %s': '预设已从 %s 导入',
    'Indent size:': '缩进大小：',
    'Inline ghost suggestions (Tab to accept)': '内联幽灵建议（按 Tab 接受）',
    'Insert': '插入',
    'Insert code': '插入代码',
    'Insert code here': '在此插入代码',
    'Insert failed': '插入失败',

    'Insert new content after or before the clicked p'
    'aragraph; choose Replace to overwrite the clicke'
    'd paragraph': '在单击段落之后或之前插入新内容；选择替换以覆盖单击的段落',
    'Insert new paragraphs': '插入新段落',

    'Insert the code box at the chosen paragraph (bef'
    'ore or after)': '将代码框内容插入到所选段落（之前或之后）',

    'Inserted %d highlighted lines after paragraph #%'
    'd\ninto %s%s': '已插入 %d 行高亮代码，位于段落 #%d 之后\n到 %s%s',
    'Inserted %d line(s) in table cell': '已在表格单元格中插入 %d 行',
    'Inserted %d lines into %s': '已插入 %d 行到 %s',

    'Insertion point\n  Click a paragraph in the previ'
    'ew. New content goes after it by\n  default; choo'
    "se 'before' in the Insert dropdown if needed.\n\nH"
    'eadings\n  [H4 · N7] = Heading 4 on numbering lis'
    't 7. Same colour and N\n  means the headings shar'
    'e one list. Use Match heading or Fix headings.\n\n'
    'Keyboard\n  Ctrl+S  Save        Ctrl+Shift+S  Sav'
    'e As\n  Ctrl+R  Refresh      Ctrl+F  Find\n  Esc  '
    '   Deselect the paragraph (or click the empty ar'
    'ea under the list)\n\nSearch & jump\n  Go to… / Ctr'
    'l+Shift+F  search both panes; arrows jump live\n '
    ' Ctrl+Up/Down  previous/next heading\n  Ctrl+Shif'
    't+Up/Down  previous/next code block\n  Ctrl+[ / C'
    'trl+]  promote/demote heading\n  Alt+Up/Down  mov'
    'e paragraph\n  Edit mode  toggle edits text in pl'
    'ace (toggle off applies)\n\nButtons\n  Insert code '
    '      add highlighted code at the chosen locatio'
    'n\n  Structured text   add headings/lists or edit'
    ' the selected paragraph\n  Settings             e'
    'ditor settings, preview colours, undo/redo, open'
    ' result, help\n\nEverything is written atomically;'
    ' backups are kept in backups/.':
    '插入点\n  单击预览中的段落。新内容默认插入到其后；如需插入到前面，\n  请在插入下拉框中选择“'
    '之前”。\n\n标题\n  [H4 · N7] = 编号列表 7 中的标题 4。颜色和 N 相同表示\n'
    '  这些标题共用一个列表。使用“匹配标题”或“修复标题”。\n\n键盘\n  Ctrl+S  保存  '
    '      Ctrl+Shift+S  另存为\n  Ctrl+R  刷新      Ctrl+F'
    '  查找\n  Esc     取消选择段落（或单击列表下方的空白区域）\n\n搜索与跳转\n  转到…'
    ' / Ctrl+Shift+F  搜索两个窗格；方向键实时跳转\n  Ctrl+上/下  上一个/'
    '下一个标题\n  Ctrl+Shift+上/下  上一个/下一个代码块\n  Ctrl+[ / Ct'
    'rl+]  提升/降低标题\n  Alt+上/下  移动段落\n  编辑模式  切换为原位编辑文本（'
    '关闭后应用）\n\n按钮\n  插入代码       在所选位置添加高亮代码\n  结构化文本   添加'
    '标题/列表或编辑所选段落\n  设置             编辑器设置、预览颜色、撤销/重做、打'
    '开结果、帮助\n\n所有内容均原子写入；备份保存在 backups/ 中。',
    'JSON preset': 'JSON 预设',
    'Language of the code in the box': '代码框中代码的语言',
    'Language switched to %s.': '已切换语言为 %s。',

    'Latest status message — use Log… for the full se'
    'ssion history': '最新状态消息 — 使用日志…查看完整会话历史',
    'Level': '级别',
    'Likely code block': '疑似代码块',
    'Line numbers + current line': '行号 + 当前行',
    'List level 1–4': '列表级别 1–4',
    'Live syntax highlighting': '实时语法高亮',
    'Load': '加载',

    'Load a source file into the code box; language i'
    's detected from its extension': '将源文件加载到代码框；语言根据扩展名检测',
    'Load a style preset': '加载样式预设',
    'Load code': '加载代码',
    'Load table': '加载表格',
    'Load table text into code box': '将表格文本加载到代码框',

    'Load the clicked code block into the editor; Ins'
    'ert code then replaces it': '将单击的代码块加载到编辑器；插入代码将替换它',
    'Load this PDF block into code box': '将此 PDF 代码块加载到代码框',
    'Loaded %d elements from %s': '已加载 %d 个元素（来自 %s）',
    'Loaded %s (encoding %s)': '已加载 %s（编码 %s）',
    'Loaded %s block %s [%s]: %s': '已加载 %s 代码块 %s [%s]：%s',
    'Loaded code from %s': '代码已从 %s 加载',

    'Loaded the table text into the code box (the tab'
    'le itself is unchanged).': '表格文本已加载到代码框（表格本身未更改）。',
    'Load…': '加载…',
    'Log cleared': '日志已清除',
    'Log…': '日志…',
    'Make heading rows bold': '将标题行加粗',
    'Make the preview text larger': '放大预览文本',
    'Make the preview text smaller': '缩小预览文本',
    'Mark selection as code': '将所选内容标记为代码',
    'Markdown': 'Markdown',
    'Markdown source': 'Markdown 源文件',
    'Match case': '区分大小写',
    'Match head': '匹配标题',
    'Match heading': '匹配标题',
    'Match heading style': '匹配标题样式',
    'MeikaDocs': 'MeikaDocs',

    'MeikaDocs\nVersion %s\n\nCross-platform editor for '
    'lab reports: highlighted code blocks,\nheadings a'
    'nd lists, table cells, backups and undo/redo.\n\nM'
    'IT License — see LICENSE.':
    'MeikaDocs\n版本 %s\n\n跨平台实验室报告编辑器：高亮代码块、\n标题和列表、表格单元格、'
    '备份以及撤销/重做。\n\nMIT 许可证 — 见 LICENSE。',


    'Newest first. Restoring keeps a snapshot of the '
    'current file.': '最新在前。还原时会保留当前文件的快照。',
    'Next match (or Enter in Find)': '下一个匹配（或查找框中按 Enter）',
    'No .bak file for this document.': '此文档没有 .bak 文件。',
    'No backups found for this document.': '未找到此文档的备份。',

    'No code blocks detected. Scanned pages have no t'
    'ext to read.': '未检测到代码块。扫描页面没有可读文本。',
    'No code blocks found in this file.': '此文件中未找到代码块。',
    'No code to run': '没有可运行的代码',
    'No document loaded.': '未加载文档。',
    'No document on disk to reload.': '磁盘上没有可重新加载的文档。',
    'No earlier numbered heading found.': '未找到更早的编号标题。',
    'No embedded image found in this paragraph.': '此段落中未找到嵌入图像。',
    'No recent documents': '没有最近文档',
    'No saved document to open.': '没有已保存的文档可打开。',
    'No saved document to write to.': '没有已保存的文档可写入。',
    'No text found. Scanned pages have no text to read.': '未找到文本。扫描页面没有可读文本。',
    'Normalize': '规范化',
    'Normalize this block…': '规范化此代码块…',
    'Not code': '非代码',
    'Nothing to redo.': '没有可重做的操作。',
    'Nothing to undo in this session.': '本次会话中没有可撤销的操作。',
    'Numbering': '编号',

    'Numbering format: None, Keep existing, Continue '
    'previous, or a list style': '编号格式：无、保留现有、接续先前或列表样式',

    'Open a PDF or Markdown file with "PDF / MD sourc'
    'e…" first.': '请先用“PDF / MD 源文件…”打开 PDF 或 Markdown 文件。',
    'Open result': '打开结果',
    'Open the full session log with Clear and Copy buttons': '打开带清除和复制按钮的完整会话日志',
    'Opened %s': '已打开 %s',
    'Optional text colour as six hex digits, without #': '可选文本颜色，六位十六进制，不带 #',
    'Overwrite document': '覆盖文档',
    'PDF': 'PDF',
    'PDF / MD source…': 'PDF / MD 源文件…',
    'PDF or Markdown': 'PDF 或 Markdown',
    'PDF source': 'PDF 源文件',
    'PDF/MD…': 'PDF/MD…',
    'Page preview': '页面预览',
    'Paragraph #%d marked as %s (until the document changes)': '段落 #%d 已标记为 %s（直到文档更改）',

    'Paragraph style: Normal or a heading style from '
    'the document': '段落样式：Normal 或文档中的标题样式',
    'Pick…': '选择…',
    'Preview colors': '预览颜色',
    'Preview error': '预览错误',
    'Previous match (or Shift+Enter in Find)': '上一个匹配（或查找框中按 Shift+Enter）',
    'Python source': 'Python 源文件',

    'Python syntax is checked live; other languages a'
    're not checked': '实时检查 Python 语法；不检查其他语言',
    'Quit': '退出',
    'Recent documents': '最近文档',
    'Redo': '重做',
    'Redone last change': '已重做上次更改',
    'Refresh': '刷新',
    'Reloaded %s': '已重新加载 %s',
    'Remove %d line(s) that look like pasted page noise?\n\n%s': '删除 %d 行看起来像粘贴页面杂讯的内容？\n\n%s',
    'Remove noise': '删除杂讯',
    'Render the document pages through LibreOffice': '通过 LibreOffice 渲染文档页面',
    'Rendering pages with LibreOffice…': '正在通过 LibreOffice 渲染页面…',
    'Replace': '替换',
    'Replace %d blocks': '替换 %d 个代码块',
    'Replace all': '全部替换',
    'Replace block': '替换代码块',
    'Replace code block #%d?': '替换代码块 #%d？',
    'Replace text': '替换文本',
    'Replace the current document with its .bak backup?': '用其 .bak 备份替换当前文档？',
    'Replace with:': '替换为：',
    'Replaced %d code blocks': '已替换 %d 个代码块',
    'Replaced %d code blocks%s': '已替换 %d 个代码块%s',
    'Replaced %d text node(s)': '已替换 %d 个文本节点',
    'Replaced code block #%d (%d lines)': '已替换代码块 #%d（%d 行）',
    'Replaced code block #%d with %d highlighted lines%s': '已将代码块 #%d 替换为 %d 行高亮代码%s',
    'Replaced paragraph #%d': '已替换段落 #%d',
    'Replaced paragraph #%d with inserted content%s': '已将段落 #%d 替换为插入的内容%s',
    'Replaced table cell paragraph': '已替换表格单元格段落',
    'Replace…': '替换…',
    'Reset settings': '重置设置',
    'Restore': '还原',
    'Restore .bak': '还原 .bak',
    'Restore selected': '还原所选',
    'Restored %s': '已还原 %s',
    'Restored from %s': '已从 %s 还原',

    'Restyle or rewrite the paragraph you clicked in '
    'the preview': '重新设置样式或重写在预览中单击的段落',
    'Run': '运行',
    'Run code': '运行代码',
    'Run finished': '运行完成',
    'Run output': '运行输出',
    'Run the current Python code in a temporary directory': '在临时目录中运行当前 Python 代码',
    'Running code...': '正在运行代码...',
    'Save': '保存',
    'Save As': '另存为',
    'Save As…': '另存为…',
    'Save PDF code blocks to…': '将 PDF 代码块保存到…',
    'Save a copy of the current document': '将当前文档保存一份副本',

    'Save a copy of the current document to a new fil'
    'e (Ctrl+Shift+S)': '将当前文档另存为新文件 (Ctrl+Shift+S)',
    'Save all PDF blocks as files…': '将所有 PDF 代码块保存为文件…',
    'Save as:': '另存为：',
    'Save blocks': '保存代码块',
    'Save result as': '将结果另存为',
    'Save the current result to its output path (Ctrl+S)': '将当前结果保存到其输出路径 (Ctrl+S)',
    'Save this style as a JSON preset': '将此样式保存为 JSON 预设',
    'Saved %d block(s) to %s': '已将 %d 个代码块保存到 %s',
    'Saved %s': '已保存 %s',
    'Saved copy to %s; active document is now %s': '副本已保存到 %s；当前活动文档为 %s',
    'Sandbox (no network, read-only files)': '沙盒（无网络，只读文件）',
    'This runs the code with your full user privileges. Continue?': '代码将以您的完整用户权限运行。是否继续？',
    'Search paragraph text or type a paragraph number': '搜索段落文本或输入段落编号',
    'Select a cell paragraph first.': '请先选择单元格段落。',
    'Select a heading in the preview first.': '请先在预览中选择标题。',
    'Select a row that is a one-column table first.': '请先选择单列表格行。',
    'Select all (Ctrl+A)': '全选 (Ctrl+A)',
    'Session log': '会话日志',
    'Settings reset to defaults': '设置已重置为默认值',

    'Show a PDF or Markdown (README.md) file in the p'
    'review: its code blocks become clickable, double'
    '-click one to load it into the code box. The PDF'
    ' is never changed.':
    '在预览中显示 PDF 或 Markdown (README.md) 文件：其代码块可单击，双击即'
    '可加载到代码框。PDF 永不更改。',
    'Size (pt):': '大小（磅）：',
    'Size:': '大小：',
    'Start': '开始',
    'Start number for a new list (default 1)': '新列表的起始编号（默认 1）',

    'Structured editing of Word is unavailable while '
    'a PDF source is open.': '打开 PDF 源文件时，无法进行 Word 的结构化编辑。',
    'Structured text': '结构化文本',
    'Structured text — headings and lists': '结构化文本 — 标题和列表',
    'Structured text…': '结构化文本…',
    'Style': '样式',
    'Syntax warning': '语法警告',
    'Table / row / cell / para': '表格 / 行 / 单元格 / 段落',
    'Table cell': '表格单元格',
    'Text': '文本',

    'The blocks were edited across their boundaries. '
    'Keep the block headers intact (Editor settings) '
    'or undo the edits.': '代码块已跨越边界编辑。请保持块标题完整（编辑器设置），或撤销编辑。',
    'The code box is empty.': '代码框为空。',

    'The code has a syntax error on line %s:\n%s\n\nInse'
    'rt anyway?': '代码第 %s 行有语法错误：\n%s\n\n仍要插入？',
    'The image part is missing from the document: %s': '文档中缺少图像部件：%s',

    'The preview shows a PDF (read-only). Use "Back t'
    'o the Word document" first, then choose where to'
    ' insert.': '预览显示的是 PDF（只读）。请先使用“返回 Word 文档”，然后选择插入位置。',
    'The selected paragraph is not a heading.': '所选段落不是标题。',

    'The selected paragraph is not part of an inserte'
    'd code block.': '所选段落不是已插入代码块的一部分。',
    'Theme:': '主题：',
    'This PDF has no code blocks.': '此 PDF 没有代码块。',

    'This block was matched by content score, not by '
    'an explicit code style. Normalize it anyway?': '此代码块按内容得分匹配，而非显式代码样式。仍要规范化吗？',
    'This document has no table paragraphs.': '此文档没有表格段落。',
    'This file is empty.': '此文件为空。',
    'This replaces code block #%d.\n\n%s': '这将替换代码块 #%d。\n\n%s',
    'UI language:': '界面语言：',
    'Undid: %s': '已撤销：%s',
    'Undo': '撤销',
    'Unify every heading style onto one numbering list': '将每个标题样式统一到一个编号列表',

    'Use "Normalize this block…" on a block in the pr'
    'eview first.': '请先对预览中的代码块使用“规范化此代码块…”。',

    "Use the document's Heading style font and size ("
    'e.g. Heading 4 = 13 pt)': '使用文档 Heading 样式的字体和字号（例如 Heading 4 = 13 磅）',
    'Where the code in the box came from': '代码框中代码的来源',
    'Word document': 'Word 文档',
    '[%s] CODE BLOCK · %d lines (%sdouble-click to expand)\n': '[%s] 代码块 · 共 %d 行（%s双击展开）\n',
    '[IMAGE]': '[图像]',
    '[TABLE]': '[表格]',
    'likely, ': '疑似，',
    'optional hex, no #': '可选十六进制，不带 #',
    'Search & go to': '搜索并转到',
    'Go to…': '转到…',
    'Search both panes and jump to a result (Ctrl+Shift+F)': '搜索两个窗格并跳转到结果 (Ctrl+Shift+F)',
    'Document': '文档',
    'Code box': '代码框',
    'No matches': '无匹配',
    '+%d more': '+%d 更多',
    'Heading %s': '标题 %s',
    'Code': '代码',
    'Table': '表格',
    'Paragraph': '段落',
    'After': '之后',
    'Before': '之前',
    'Show a page badge on the first paragraph of each'
    ' page (from the stored page breaks)': '在每页第一段显示页码徽章（来自已存储的分页符）',
    'Insert image': '插入图像',
    'Insert image…': '插入图像…',
    'Images': '图像',
    'Inserted image.': '图像已插入。',
    'The SVG was embedded without a PNG fallback.': 'SVG 已嵌入，但没有 PNG 后备图像。',
    'Insert text from code box': '从代码框插入文本',
    'Inserted %d paragraph(s).': '已插入 %d 个段落。',
    'Set style': '设置样式',
    'Promote heading': '提升标题级别',
    'Demote heading': '降低标题级别',
    'Page break before': '在之前分页',
    'Normal': '正文',
    'Title': '标题',
    'Insert caption': '插入图注',
    'Select an image paragraph first.': '请先选择图像段落。',
    'Insert table…': '插入表格…',
    'Rows:': '行数：',
    'Columns:': '列数：',
    'Header row': '标题行',
    'Make image inline': '使图像成为行内图像',
    'Figure %d': '图 %d',
    'Move paragraph': '移动段落',
    'Move paragraph up': '上移段落',
    'Move paragraph down': '下移段落',
    'Duplicate paragraph': '复制段落',
    '%d words': '%d 个词',
    'Insert text': '插入文本',
    'Insert blank paragraph': '插入空段落',
    'Plain text cannot be run.': '纯文本无法运行。',
    'Batch insert works with code blocks only.': '批量插入仅适用于代码块。',
        'Edit the preview text directly; toggle off to ap'
    'ply (Ctrl+Z undoes the applied edit)': '直接编辑预览文本；关闭后应用（Ctrl+Z 可撤销已应用的编辑）',
    'Editing preview: toggle off to apply changes.': '正在编辑预览：关闭后应用更改。',
    'The PDF source is read-only in the preview.': 'PDF 源文件在预览中为只读。',
    'Page number': '页码',
    'Edit mode': '编辑模式',
    'Preview font:': '预览字体：',
    'Follow document': '跟随文档',
    'UI font': '界面字体',
    'Edit mode key:': '编辑模式快捷键：',
    'Page number key:': '页码快捷键：',
    'Fold code key:': '折叠代码快捷键：',
    'Settings': '设置',
        'Settings: Editor settings, Preview colors, Refre'
    'sh, Undo/Redo, Open the result, Restore, Replace'
    ', Help, About': '设置：编辑器设置、预览颜色、刷新、撤销/重做、打开结果、还原、替换、帮助、关于',
        'Insert the code-box text as plain paragraphs at '
    'the selected paragraph': '将代码框文本作为普通段落插入到所选段落处',
    'Plain text': '纯文本',
    'Working…': '处理中…',
    'Unsaved changes': '未保存的更改',
    'The document has unsaved changes. Save them now?': '文档有未保存的更改。现在保存吗？',
    'Editing preview: unsaved changes': '正在编辑预览：未应用更改',
    'Discard the preview edits?': '放弃预览编辑？',
    'Set block language': '设置代码块语言',
    'Clear override': '清除手动覆盖',
    'Select a line inside a code block first.': '请先选择代码块中的一行。',
    'Block language set to %s for this session.': '已将会代码块语言设置为 %s（仅本次会话）。',
    'Block language override cleared.': '已清除代码块语言覆盖。',
    'Block language saved in the document (use Save to keep it in the file).': '代码块语言已保存到文档中（请使用“保存”保留到文件）。',
    'Block language marker cleared (use Save to keep it in the file).': '代码块语言标记已清除（请使用“保存”保留到文件）。',
    'CODE BLOCK · %d lines (likely, double-click to expand)\n': '代码块 · %d 行（可能是代码，双击展开）\n',
    'The file changed on disk since you opened it. Overwrite the on-disk '
    'version with your working copy? (No reloads the on-disk version, '
    'discarding working-copy edits.)': '文件自打开以来已在磁盘上更改。'
    '要使用工作副本覆盖磁盘上的版本吗？（选择“否”将重新加载磁盘版本，'
    '并放弃工作副本的编辑。）',
    'Save cancelled.': '已取消保存。',
    'Block language key:': '代码块语言快捷键：',
    'This file appears open in LibreOffice or Word (%s). Continue anyway?':
    '此文件似乎已在 LibreOffice 或 Word 中打开（%s）。仍要继续吗？',
    'Recover': '恢复',
    'Recover unsaved changes to %s (from %s)?':
    '恢复 %s 的未保存更改（来自 %s）？',
    'Recovered unsaved changes to %s':
    '已恢复 %s 的未保存更改',
}

CATALOGS = {"id": _ID, "zh_CN": _ZH}


_current = "en"


def set_language(code):
    """Select a UI language (unknown codes fall back to English)."""
    global _current
    _current = code if code in LANGUAGES.values() else "en"
    return _current


def get_language():
    return _current


def language_name(code):
    for name, value in LANGUAGES.items():
        if value == code:
            return name
    return "English"


def language_code(name):
    return LANGUAGES.get(name, "en")


def _(message):
    """Translate a UI message (returns it unchanged when there is no entry)."""
    return CATALOGS.get(_current, {}).get(message, message)


def catalog_keys(code):
    """Source strings translated in ``code`` (for completeness checks)."""
    return set(CATALOGS.get(code, {}))
