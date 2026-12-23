# Rencana: MCG Pipeline (Maintainable Code Generation)

Tujuan: menerima kebutuhan dalam bahasa natural, menghasilkan program Python lewat prompt
*maintainability-aware*, lalu memperbaikinya berulang memakai review AI + SonarQube sampai lolos gate.

## Keputusan yang sudah disepakati
| Hal | Keputusan |
|---|---|
| Bahasa target | Python |
| SonarQube | **Asli**: SonarQube Community (Docker) + sonar-scanner-cli. Tersedia juga impor JSON manual |
| LLM | Otomatis lewat `claude -p` (Claude Code CLI); bisa diganti dengan klien lain |
| Gate | Lihat `gate.toml` |

## Alur (satu jalur, bukan eksperimen A/B)
0. Kebutuhan  →  1. Spec terstruktur (disetujui manusia)  →  2. Prompt maintainability-aware (ditampilkan)
→  3. Generate kode v1  →  4. Tes fungsional (dibekukan dari spec)
→  loop (maks 3 iterasi): 5. Review AI → 6. SonarQube → 7. Gate → bila gagal: Refactor (patch) → versi berikutnya
→  8. Seleksi akhir: versi lolos terbaik → persetujuan manusia → Approved / Rejected.

## Modul
| Modul | Tanggung jawab |
|---|---|
| `config.py` | konstanta dan `Gate` (dibaca dari `gate.toml`) |
| `models.py` | dataclass: Spec, Finding, AIReview, SonarReport, TestResult, GateResult |
| `parsing.py` | parse blok `=== FILE ===`, ekstrak JSON, listing bernomor baris |
| `llm.py` | antarmuka `LLM`, `ClaudeCLI`, `ScriptedLLM` (untuk tes) |
| `workspace.py` | penyimpanan run: spec, prompt, versi kode, laporan per versi |
| `prompts.py` | spec, meta-prompt, dan prompt maintainability-aware (memuat ambang gate) |
| `codegen.py` | generate kode, generate tes fungsional |
| `testrun.py` | menjalankan pytest + coverage terhadap satu versi |
| `review.py` | review AI (ISO/IEC 25010), validasi temuan terhadap kode |
| `sonar.py` | server SonarQube, scanner, API issues/measures, impor JSON |
| `refactor.py` | menyusun umpan balik (review + Sonar + tes gagal) dan menerapkan patch |
| `gate.py` | evaluasi gate dan pemilihan versi akhir |
| `report.py` | laporan Markdown dan ekspor versi terpilih |
| `pipeline.py` | orkestrasi langkah dan loop otomatis |
| `cli.py` | perintah `python -m mcg ...` |

## Gate (final)
Tes 100% lulus (wajib) · Sonar: 0 Blocker, 0 Critical, rating maintainability ≤ B, duplikasi ≤ 3%,
tanpa issue kompleksitas kognitif > 15 (rule `python:S3776`) · Review AI: rata-rata ≥ 4,0, tiap karakteristik ≥ 3,
0 temuan blocker valid · Persetujuan manusia (wajib). Pemenang: technical debt Sonar terendah.

## Verifikasi
Tes unit untuk pipeline sendiri (LLM disimulasikan), lalu satu run end-to-end nyata dengan
SonarQube asli pada contoh kebutuhan.
