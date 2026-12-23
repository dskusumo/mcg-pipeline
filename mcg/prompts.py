"""Prompt untuk setiap langkah LLM, termasuk prompt maintainability-aware yang memuat ambang gate."""
from __future__ import annotations

from .config import CHARACTERISTICS, Gate
from .models import Spec

SPEC_SYSTEM = (
    "Kamu adalah analis kebutuhan perangkat lunak. Ubah deskripsi pengguna menjadi spesifikasi terstruktur. "
    "Jangan menambah fitur yang tidak diminta; hal yang tidak jelas masuk ke 'assumptions' atau 'open_questions'. "
    "Balas HANYA dengan satu objek JSON berkunci: title, summary, requirements, constraints, quality_goals, "
    "assumptions, open_questions (semua kecuali title dan summary berupa array string). "
    "Gunakan bahasa yang sama dengan input pengguna."
)

PROMPT_WRITER_SYSTEM = (
    "Kamu adalah prompt engineer. Tulis SATU prompt yang akan diberikan ke LLM lain untuk menghasilkan kode sumber "
    "lengkap dari spesifikasi. Prompt harus mandiri dan jelas: memuat tujuan, requirements, constraints, serta "
    "struktur keluaran yang diharapkan. Jangan menulis bagian prinsip maintainability; bagian itu ditambahkan "
    "terpisah. Balas HANYA dengan teks prompt, tanpa pagar markdown."
)

CODEGEN_SYSTEM = (
    "Kamu adalah software engineer Python senior. Hasilkan kode sumber lengkap sesuai permintaan. "
    "Format keluaran WAJIB: setiap file dibungkus persis seperti berikut, tanpa teks lain di luar blok:\n"
    "=== FILE: path/relatif/file.ext ===\n<isi file>\n=== END FILE ===\n"
    "Gunakan path relatif (tanpa '..' dan tanpa awalan '/'). Jangan memakai pagar markdown di sekitar blok."
)

LAYOUT_RULES = (
    "Struktur proyek WAJIB:\n"
    "- Kode di `src/<nama_paket>/` (paket Python dengan `__init__.py`); jangan menaruh kode di root.\n"
    "- Unit test pytest di `tests/test_*.py`, mengimpor paket langsung (`from <nama_paket> import ...`).\n"
    "- `README.md` singkat (cara pakai dan menjalankan tes). Hanya pustaka standar kecuali spesifikasi meminta lain.\n"
    "- Python 3.11+, dengan type hint pada semua fungsi publik."
)


def maintainability_principles(gate: Gate) -> str:
    """Blok prinsip maintainability; angkanya diambil dari gate agar prompt dan seleksi akhir selaras."""
    return (
        "PRINSIP MAINTAINABILITY (wajib dipenuhi; rujukan ISO/IEC 25010: " + ", ".join(CHARACTERISTICS) + "; Clean Code/SOLID):\n"
        "1. Modular dengan tanggung jawab tunggal: pisahkan logika domain, I/O (CLI/berkas), dan konfigurasi ke modul berbeda.\n"
        f"2. Kompleksitas kognitif tiap fungsi <= {gate.sonar.max_cognitive_complexity}; fungsi pendek (sasaran <= 25 baris), "
        "nesting maksimal 3 tingkat, gunakan guard clause.\n"
        f"3. Tanpa duplikasi kode (target duplikasi <= {gate.sonar.max_duplication_pct}%); ekstrak helper bersama.\n"
        "4. Penamaan deskriptif dan konsisten; komentar menjelaskan 'mengapa', bukan 'apa'; docstring singkat pada API publik.\n"
        "5. Dependensi eksplisit (dependency injection untuk waktu, berkas, dan sumber acak) agar mudah diuji.\n"
        "6. Tanpa magic number/string: gunakan konstanta atau Enum bernama. Tanpa variabel global yang dapat berubah.\n"
        "7. Penanganan error jelas: exception domain sendiri, tanpa `except:` kosong, tanpa menelan error diam-diam.\n"
        "8. Hindari code smell umum Sonar: parameter berlebihan (>7), fungsi/kelas raksasa, kode mati, import tak terpakai, "
        "string literal berulang, `print` untuk logging.\n"
        "9. Sertakan unit test yang mudah dibaca untuk perilaku utama dan kasus tepi; tes deterministik, tanpa jaringan.\n"
        "10. Jangan over-engineering: abstraksi hanya bila ada alasan nyata pada spesifikasi."
    )


def meta_prompt(spec: Spec, language: str) -> str:
    return f"Bahasa pemrograman target: {language}\n\nSpesifikasi terstruktur:\n{spec.to_text()}"


def assemble_codegen_prompt(writer_text: str, gate: Gate) -> str:
    """Prompt akhir = tulisan prompt engineer + tata letak proyek + prinsip maintainability (deterministik)."""
    return f"{writer_text.strip()}\n\n{LAYOUT_RULES}\n\n{maintainability_principles(gate)}"


TEST_WRITER_SYSTEM = (
    "Kamu adalah QA engineer. Tulis suite pytest untuk PERILAKU yang disyaratkan spesifikasi, hanya lewat API publik "
    "kode yang diberikan (jangan menguji fungsi privat), agar tes tetap valid setelah refactor. Tes harus deterministik, "
    "tanpa jaringan, mandiri, dan memakai nama paket/fungsi persis seperti pada kode. Jangan mengubah kode produksi. "
    "Letakkan di `functional_tests/test_*.py` dan impor paket langsung. Format keluaran WAJIB: tiap file dibungkus "
    "=== FILE: path === ... === END FILE ===, tanpa teks lain."
)

REVIEW_SYSTEM = (
    "Kamu adalah reviewer kode senior yang menilai MAINTAINABILITY. Gunakan rubrik ISO/IEC 25010 (sub-karakteristik: "
    + ", ".join(CHARACTERISTICS) + ") dan praktik yang diakui: Clean Code, SOLID, katalog code smell Fowler, "
    "kompleksitas siklomatik/kognitif, konsistensi penamaan, penanganan error. Nilai hanya apa yang benar-benar terlihat; "
    "jangan mengarang.\n\nSkala skor (bilangan bulat): 1 sangat buruk, 2 buruk, 3 cukup, 4 baik, 5 sangat baik.\n\n"
    "Aturan temuan: setiap temuan HARUS menunjuk file dan nomor baris yang ada pada listing, dan 'evidence' berisi "
    "kutipan PERSIS dari kode pada baris itu. Temuan tingkat proyek boleh tanpa file. "
    "Severity: blocker | critical | major | minor | info.\n\n"
    "Balas HANYA dengan satu objek JSON:\n"
    '{"scores":{"<karakteristik>":{"score":1-5,"rationale":"..."}},'
    ' "summary":"...",'
    ' "findings":[{"characteristic":"...","severity":"...","file":"path|null","line_start":1,"title":"...",'
    '"description":"...","evidence":"kutipan kode","recommendation":"tindakan konkret"}],'
    ' "recommendations":[{"priority":1,"action":"...","expected_impact":"..."}]}\n'
    "Skor harus ada untuk kelima karakteristik. Tulis teks dalam Bahasa Indonesia."
)

PATCH_SYSTEM = (
    "Kamu adalah software engineer yang me-refactor kode Python untuk meningkatkan MAINTAINABILITY berdasarkan umpan balik. "
    "Aturan: (1) PERILAKU FUNGSIONAL HARUS TETAP SAMA: API publik, nama modul/fungsi yang dipakai tes, dan keluaran tidak "
    "boleh berubah; jangan menambah atau membuang fitur. (2) Ubah hanya yang perlu untuk menangani umpan balik; "
    "perbarui unit test bila Anda mengubah API internal yang diuji. (3) Keluarkan HANYA file yang berubah atau baru, "
    "masing-masing LENGKAP, dalam format:\n=== FILE: path ===\n<isi file lengkap>\n=== END FILE ===\n"
    "Untuk menghapus file tulis satu baris: === DELETE: path ===. Jangan menulis teks lain di luar blok."
)
