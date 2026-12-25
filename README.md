# MCG Pipeline

Kebutuhan (bahasa natural) -> spec -> prompt maintainability-aware -> kode Python -> tes fungsional beku
-> loop [review AI + SonarQube asli -> gate -> refactor] -> seleksi akhir -> persetujuan manusia.
Rencana dan keputusan desain: `PLAN.md`. Ambang gate: `gate.toml`.

## Prasyarat
- Python 3.11+, `pip install -r requirements.txt`
- CLI `claude` (dipakai sebagai LLM, `claude -p`)
- Docker; SonarQube: `docker run -d --name sonarqube -p 9000:9000 sonarqube:community`
  (bila Elasticsearch gagal start: tambahkan `-e SONAR_SEARCH_JAVAADDITIONALOPTS=-Dnode.store.allow_mmap=false`)
- Opsional: `MCG_SONAR_PASSWORD`, `MCG_SONAR_TOKEN`, `MCG_MODEL`

## Pemakaian
```bash
python -m mcg new insiden --text "kebutuhan ..."     # atau --file kebutuhan.txt
python -m mcg auto insiden            # tanya persetujuan spec; tambah --yes untuk otomatis
python -m mcg resume insiden          # lanjutkan loop bila terhenti
python -m mcg assess insiden 2 --sonar-issues issues.json --sonar-measures measures.json   # Sonar eksternal
python -m mcg approve insiden 1       # persetujuan manusia -> status APPROVED, kode di runs/insiden/final/
python -m mcg report insiden          # REPORT.md
```
Hasil per run di `runs/<nama>/`: `spec.json`, `prompt.txt`, `vN/` (kode, tes, review, sonar, gate, feedback), `REPORT.md`.

## Tes
`python -m pytest` (LLM dan Sonar disimulasikan).

## Memilih model LLM
Default memakai Claude (`claude -p`). Opsi lain lewat API HTTP; kunci dibaca dari variabel lingkungan (tidak pernah disimpan):

| `--provider` | Variabel kunci | Model default (ubah dengan `--model`) |
|---|---|---|
| `claude` | (memakai CLI `claude`) | default CLI |
| `gpt` | `OPENAI_API_KEY` | `gpt-5` |
| `gemini` | `GEMINI_API_KEY` atau `GOOGLE_API_KEY` | `gemini-2.5-pro` |
| `deepseek` | `DEEPSEEK_API_KEY` | `deepseek-chat` |

```bash
export OPENAI_API_KEY=...        # jangan di-commit
python -m mcg --provider gpt --model gpt-5 new insiden --file kebutuhan.txt
python -m mcg --provider gpt --reviewer-provider gemini auto insiden --yes
```
- `--reviewer-provider/--reviewer-model`: review AI memakai model berbeda dari penulis kode, mengurangi bias menilai karya sendiri.
- Jawaban terpotong disambung otomatis; atur batas dengan `--max-output-tokens`.
- Alamat dasar dapat diganti (proxy/gateway) lewat `MCG_GPT_BASE_URL`, `MCG_GEMINI_BASE_URL`, `MCG_DEEPSEEK_BASE_URL`.
- Ulangi flag yang sama saat memakai `resume`/`assess`. Model yang dipakai dicatat di `REPORT.md`.
- Isi kebutuhan dan kode dikirim ke penyedia yang Anda pilih; pastikan sesuai kebijakan data Anda.

## Versi web (`web/`)
Artefak Claude: halaman statis yang memakai kemampuan `sample` (Claude) dan `downloads`, dengan tes pytest dan analisis statis
berjalan di browser lewat Pyodide. Tanpa SonarQube otomatis (browser tidak bisa menghubungi server lain); hasil SonarQube asli
dapat diimpor sebagai JSON. Semua keluaran LLM dapat diunduh sebagai `.txt`, dan jawaban terpotong disambung otomatis.
Layani folder `web/` dengan server statis; fitur Claude hanya aktif bila dibuka sebagai artefak di claude.ai.
