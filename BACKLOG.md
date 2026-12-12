# Backlog

## Dua jalur masuk (ide, belum dikerjakan)

Skill ini perlu dua cara untuk mulai:

1. **Grid baru dari AI (dari nol).** Dari nama brand, bentuk yang diinginkan, atau kata kunci
   ("bulat", "tegas", "modular"), AI mengusulkan 2 sampai 3 rantai ukuran dengan dasar grid
   berbeda (Fibonacci lingkaran, kotak modular, garis dan sudut). Pengguna memilih salah satu.
   Semua ukuran ditentukan dulu, baru bentuknya digambar di atas grid itu.
2. **Grid dari logo yang sudah ada.** Logo diukur (`measure_image.py`), tiap ukuran dicocokkan
   ke token grid terdekat, dan selisihnya ditampilkan dalam persen. Logo dipakai sebagai ide,
   ukurannya tidak dibawa langsung. Mode `trace` hanya untuk salinan persis.

Yang dibutuhkan:
- `scripts/snap_logo.py`: pencocokan ukuran ke grid dan tabel selisih.
- `references/from-prompt.md` dan `references/from-logo.md`.
- Langkah 1 di SKILL.md dipecah menjadi dua jalur itu.

## Catatan lain
- Commit pertama repo memakai email pribadi sebagai author. Belum ditulis ulang.
