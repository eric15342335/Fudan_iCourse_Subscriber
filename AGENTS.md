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
- Python: `.venv-cuda/Scripts/python.exe` (has sherpa-onnx CUDA, rapidocr, markdown-it-py). Set `PYTHONIOENCODING=utf-8`.
- Courses (`COURSE_IDS`): 39777, 40755 软件设计, 40309 操作系统, 37744 云原生软件技术, 37700 人工智能前沿探索实践, 38985.
- Summaries use the Claude subscription (`USE_CLAUDE_SUBSCRIPTION=1`). The `aclose(): asynchronous generator is already running` message in the log is harmless.
- If parallel runs fail with `OAuth session expired and could not be refreshed`, the processes probably raced on a token refresh. ASR and OCR are already in the DB. Make one tiny `_ask` call from `src/ai/claude_sdk.py` to refresh the token, then summarize again with a few seconds between starts (`summarize_pending`, or `temp/hydro/summ_one.py <sub_id>` for one lecture).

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

List what is new (no processing):

```bash
python -u -m scripts.run_lectures --list 39777 40755 40309 37744 37700 38985
```

Default: SenseVoice, concurrency 2, one CPU lane and one CUDA lane. Each lane runs its lectures one after another; the two lanes run at the same time and share the saved session. `.env` already sets `ASR_BACKEND=sensevoice`, the int8 model and 8 threads, so the CPU lane needs no extra env. The CUDA lane must also set `ASR_PROVIDER=cuda` and the fp32 model folder:

```bash
# CPU lane (int8 model from .env)
for L in 40755:2026-11-13 40309:2026-11-12; do
  python -u -m scripts.run_lectures "$L" > "temp/run/cpu-${L/:/_}.log" 2>&1
done &
# CUDA lane (full precision)
for L in 37744:2026-11-11 37700:2026-11-10; do
  ASR_PROVIDER=cuda ASR_MODEL_DIR=models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17-fp32 \
    python -u -m scripts.run_lectures "$L" > "temp/run/cuda-${L/:/_}.log" 2>&1
done &
```

- The CUDA lane needs the `-fp32` folder: it holds only `model.onnx` (hard links into the main SenseVoice folder). The main folder also has `model.int8.onnx`, which the loader picks first, and int8 is slow on CUDA.
- Check the CUDA lane log: the load line should name the `-fp32` folder and `nvidia-smi` should show GPU use. The `[CPU]` tag in progress lines is the CPU monitor, not the provider.
- Speeds, 900 s of speech, 8 threads (2026-11-26, two other ASR jobs loading the CPU): CUDA fp32 50x realtime, CUDA int8 21x, CPU int8 25x, CPU fp32 15x. Earlier, without load, CPU int8 ran about 30x to 58x.
- FireRedASR2 AED (`ASR_BACKEND=firered-aed`, `models/sherpa-onnx-fire-red-asr2-zh_en-2026-02-26`, CUDA, about 8x realtime) gives cleaner Mandarin. Use it only when the user asks.

Notes:

- A lecture with `No video URL found ... skipping` has no recording published yet. Its slides are registered; retry later.
- Stage 1 only (queue the summary for later): add `--no-summary`, then `python -m scripts.summarize_pending`.
- Output Markdown lands in `temp/summaries/<DATE> <course>.md`.
- `[SKIP] <id>: no matching lecture with playback` in `--list` means that course has nothing new.
- Comparing a second summary model: `temp/hydro/capture_run.py` wraps `run_lectures` and saves the exact system and user prompt to `$HYDRO_PROMPT_OUT` (JSON), so another model can get the same input. `temp/hydro/run_agy.py` sends that JSON to the Antigravity CLI (`agy`; `agy models` lists ids). Long prompts must go through stdin as `{"event":"user","message":{"content":...}}` with `--input-format stream-json --output-format stream-json --print=`. `agy` silently cuts a stdin message beyond roughly 300 KB, so for bigger inputs write a file into its working folder and tell it to read it. `temp/hydro/judge.py` grades two summaries blind (Opus via the Claude SDK by default, or `agy:<model>`, in a fixed or random A/B order).

## 4. File the Markdown

Move each file into `temp/summaries/<course>/` keeping the name `YYYY-MM-DD <course>.md`.

## 5. Convert to PDF

```bash
python -m scripts.md_to_pdf "temp/summaries/<course>/<DATE> <course>.md" --out-dir "temp/pdf/<course>"
```

Needs Chrome or Edge and internet (StackEdit CSS, KaTeX, Prism load from CDNs). Short-name PDFs stay in `temp/pdf/<course>/`.

## 6. Copy PDFs outside the workspace

Copy each PDF into the course folder one level above the repo (`D:\PersonalData\Repositories\personal-repo\`), with `cp -n` so nothing is overwritten:

| Course | Folder |
|---|---|
| 操作系统 | `CS30031操作系统` |
| 云原生软件技术 | `CS30074云原生软件技术` |
| 软件设计 | `CS30075软件设计` |
| 自然语言处理与大语言模型 | `CS40008自然语言处理与大语言模型` |
| 人工智能前沿探索实践 | `CS40025人工智能前沿探索实践` |
| 并行计算与性能优化 | `CS40033并行计算与性能优化` |

Filename: `YYYY-MM-DD Wk<N> <course> <topic>.pdf`, for example `2026-11-12 Wk10 操作系统 动态内存分配、垃圾回收与内存调试.pdf`.

- Week number: Wk1 is the week of 2026-09-07. Check the last file in the folder and follow its numbering.
- Topic: a short phrase taken from the summary's section headings (skip the `【课程事项提醒】` heading). Tell the user it is your wording and offer to rename.
- No `[AI 总结]` tag in the name.
- Tell the user the PDFs were not opened for a visual check unless you did open them.

## 7. Report

Send the PDFs with SendUserFile, list the final paths, and name any lecture still waiting for a recording.
