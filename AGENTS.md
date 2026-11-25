# Local run notes for agents

How to process new iCourse lectures on this machine (Windows, RTX 5060). Fork details are in `FORK.md`; user docs in `README.md`.

## Rules

- Do not edit upstream files (`README.md`, `FORK.md`, `src/`, `scripts/`, `tests/`) unless asked. Side work goes in `temp/` or the git-excluded `asr-eval-2026-11-14/`.
- Keep `git status` clean. Use `.git/info/exclude`, not `.gitignore`, for local-only files.
- Before committing Python, lint only the files this fork created, so upstream files keep their own style and merge cleanly. List them with `git diff --name-only --diff-filter=A main...HEAD -- '*.py'`, then run the tools in `.venv/Scripts/`: `ruff format`, `ruff check`, `pylint` (tests may keep missing docstrings and private-member access), `mypy --ignore-missing-imports --explicit-package-bases` (errors reported in upstream files are not ours to fix), `pyscn check`, and `python -m pytest -q tests` (pytest is only in `.venv`).
- Commits: minimal Conventional Commits (`type(scope): summary`).
- Never send email and never print secrets from `.env`.
- Chat style: plain text, no dashes, no "not X but Y".

## 1. Environment

- `.env` is not loaded by the scripts. Load it in every shell: `set -a && source .env && set +a`.
- Python: `.venv-cuda/Scripts/python.exe` (has sherpa-onnx CUDA, rapidocr, markdown-it-py) for every lecture command below; `python` in this file means that interpreter. Set `PYTHONIOENCODING=utf-8`. Tests use `.venv/Scripts/python.exe -m pytest`.
- Never type course IDs, lecture dates or model paths into commands or this file. Courses come from `COURSE_IDS` in `.env`; lectures come from `--list`; the model from `ASR_MODEL_DIR`. If a doc and `.env` disagree, `.env` wins.
- Lectures never to process (for example an exam recording) go in `SKIP_SUB_IDS` in `.env` (comma-separated sub_ids). `run_lectures` drops them.
- Summaries use the provider chosen in `.env` (the Claude subscription when `USE_CLAUDE_SUBSCRIPTION=1`). The `aclose(): asynchronous generator is already running` message in the log is harmless.
- If parallel runs fail with `OAuth session expired and could not be refreshed`, the processes probably raced on a token refresh. Confirm ASR and OCR were stored (`python -m scripts.summarize_pending --status` lists lectures waiting only for a summary). Make one tiny `_ask` call from `src/ai/claude_sdk.py` to refresh the token, then summarize again with a few seconds between starts (`summarize_pending`, or `temp/hydro/summ_one.py <sub_id>` for one lecture).

## 2. Login (QR scan needed)

The saved session is `temp/icourse_session.json` and expires after a few days. Login needs a QR scan in the Fudan app, so the user must be ready first.

Check this before running any iCourse command, including `--list`. With an expired session, `--list` and `run_lectures` start the QR flow on their own, block for about 2 minutes, then fail with `QR code was not scanned in time`.

| Session file age (`ls -la temp/icourse_session.json`) | Do this |
|---|---|
| Missing, or modified more than 2 days ago | Assume expired. Ask the user to be ready for a scan first, then log in (steps below). |
| Modified within 2 days | Run `--list`. If its log shows a `[QR]` line, stop it and log in. |

1. Ask the user to be ready. The QR is valid about 30 s and refreshes for about 2 minutes.
2. Start `python -u -m scripts.icourse_login > temp/login.log` in the background (with `.env` loaded).
3. Wait until `temp/login.log` has a `[QR]` line, then send `temp/qr.jpg` with SendUserFile.
4. Success ends with `Session saved; run_lectures will reuse it.`

## 3. List and run

With no course arguments, `run_lectures` uses every course in `COURSE_IDS`. List what is new (no processing):

```bash
python -u -m scripts.run_lectures --list
```

Default run: `scripts/run_lanes.sh` starts `CUDA_LANES` GPU lanes plus `CPU_LANES` CPU lanes (default 3 + 3, tuned for this machine; override in `.env`). Each lane gets its own `--shard I/N` of the lectures (split by sub_id) and runs them one after another. Extra args go to every lane. Logs: `temp/run/lane-<i>-<provider>.log`.

```bash
bash scripts/run_lanes.sh               # ASR + OCR + summary
bash scripts/run_lanes.sh --no-summary  # ASR + OCR only
```

- Pass course IDs or `COURSE_ID:YYYY-MM-DD` only when the user names specific lectures. Lectures whose transcript and OCR are already stored are reused, so stopping and restarting a run loses only the lectures in progress.
- On CUDA lanes the loader picks the full-precision `model.onnx` when the model folder also has `model.int8.onnx`; CPU lanes use int8. Check that `nvidia-smi` shows GPU use. The `[CPU]` tag in progress lines is the CPU monitor, not the provider.
- Slide OCR runs on the CPU in every lane. GPU OCR was tried on 2026-11-26 and does not work: `onnxruntime-gpu` clashes with the onnxruntime that sherpa-onnx bundles in the same process (1.23 cannot start CUDA after sherpa ran; 1.24 starts but drops pages). Keep the CPU `onnxruntime` package.
- The lanes are pinned to `MAX_CPU_PCT` (default 80) of the logical cores, so the machine stays under 95% with other apps open. At 3 + 3 the lanes fill that share; the GPU averages 10 to 30% with 6.5 of 8 GB VRAM, and VRAM caps the CUDA lanes at 3.
- If `.venv-cuda` ever has `onnxruntime-gpu` installed, CUDA lanes segfault after their first slide OCR. Keep the CPU `onnxruntime`.
- Speeds measured 2026-11-26 with SenseVoice, 900 s of speech, 8 threads, while two other ASR jobs loaded the CPU: CUDA fp32 50x realtime, CUDA int8 21x, CPU int8 25x, CPU fp32 15x. For an ETA, use the run's own progress lines.
- FireRedASR2 AED (`ASR_BACKEND=firered-aed` with `ASR_MODEL_DIR` set to the FireRed folder in `models/`) gives cleaner Mandarin but is several times slower. Use it only when the user asks.

Notes:

- A lecture with `No video URL found ... skipping` has no recording published yet. Retry later.
- Stage 1 only (queue the summary for later): add `--no-summary`, then `python -m scripts.summarize_pending` (`--status` lists the queue).
- Output Markdown lands in `temp/summaries/<DATE> <course>.md`.
- `[SKIP] <id>: no matching lecture with playback` means nothing new matched that selector. Check that every ID in `COURSE_IDS` shows up in the listing, as a pick or a SKIP.
- Comparing a second summary model: `temp/hydro/capture_run.py` wraps `run_lectures` and saves the exact system and user prompt to `$HYDRO_PROMPT_OUT` (JSON), so another model can get the same input. `temp/hydro/run_agy.py` sends that JSON to the Antigravity CLI (`agy`; `agy models` lists ids). Long prompts must go through stdin as `{"event":"user","message":{"content":...}}` with `--input-format stream-json --output-format stream-json --print=`. `agy` silently cuts a stdin message beyond roughly 300 KB, so for bigger inputs write a file into its working folder and tell it to read it. `temp/hydro/judge.py` grades two summaries blind (Opus via the Claude SDK by default, or `agy:<model>`, in a fixed or random A/B order).

## 4. File the Markdown

Move each file into `temp/summaries/<course>/` keeping the name `YYYY-MM-DD <course>.md`.

## 5. Convert to PDF

```bash
python -m scripts.md_to_pdf "temp/summaries/<course>/<DATE> <course>.md" --out-dir "temp/pdf/<course>"
```

Needs Chrome or Edge and internet (StackEdit CSS, KaTeX, Prism load from CDNs). Short-name PDFs stay in `temp/pdf/<course>/`.

## 6. Copy PDFs outside the workspace

List the folder one level above the repo (`ls ..`). If exactly one folder name ends with the course name (for example `CS30031操作系统`), copy the PDF there with `cp -n` so nothing is overwritten. If none matches, do not create one: rename the PDF in `temp/pdf/<course>/` to the name below and report that path.

Filename: `YYYY-MM-DD Wk<N> <course> <topic>.pdf`, for example `2026-11-12 Wk10 操作系统 动态内存分配、垃圾回收与内存调试.pdf`.

- Week number: Wk1 is the week (Monday to Sunday) of the term's first lecture. Check the existing `Wk` files for that course (outside folder or `temp/pdf/<course>/`) and follow their numbering.
- Topic: a short phrase taken from the summary's section headings (skip the `【课程事项提醒】` heading). Tell the user it is your wording and offer to rename.
- No `[AI 总结]` tag in the name.
- Tell the user the PDFs were not opened for a visual check unless you did open them.

## 7. Report

Send the PDFs with SendUserFile, list the final paths, and name any lecture still waiting for a recording.
