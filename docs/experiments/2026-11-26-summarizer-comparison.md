# Summarizer comparison: Opus 5.5 vs Gemini 4 Hydrogen and Neon (2026-11-26)

## Result

Keep Claude Opus 5.5 (effort high) as the pipeline summarizer.

Opus won 9 of the 10 blind pairwise judge runs. Its single loss, on the cloud native lecture against Neon, reversed when the presentation order was swapped, so that pair counts as a tie. The Gemini summaries were temporary and do not appear in any published PDF.

## Setup

| Item | Value |
|---|---|
| Lectures | 云原生软件技术 (cloud native) and 人工智能前沿探索实践 (AI frontier, topic: AI security and adversarial attacks), both 2026-11-23 |
| Prompt size | 61,605 chars (cloud), 65,558 chars (ai) |
| ASR / OCR | SenseVoice on CPU / rapidocr |
| Baseline | Claude Opus 5.5, effort high, Claude subscription via the Agent SDK |
| Candidates | `gemini-4-hydrogen-xhigh`, `gemini-4-neon-xhigh`, both through the Antigravity CLI (`agy`) |

A third new lecture (NLP, 2026-11-25) had no recording yet and was left out.

### Same input for every model

1. `temp/hydro/capture_run.py` wraps `scripts.run_lectures` and saves the exact system prompt and user prompt that the Opus summarizer receives to `temp/hydro/prompts/{cloud,ai}.json`.
2. `temp/hydro/run_agy.py` passes that JSON to `agy`.

Because `agy` has no system-prompt flag, the system prompt is placed at the top of the single user message. The Gemini models also run inside Antigravity's agent harness, which adds about 13k tokens of its own system prompt and tools. Opus does not carry that overhead, leaving an asymmetry in the comparison. Input token counts of 45k to 52k confirm that the full transcript reached the model.

## Output length

The prompt asks for roughly input/7 chars, or about 8,800 for cloud and 9,365 for ai.

| Model | cloud (chars) | ai (chars) | Time (cloud / ai) |
|---|---|---|---|
| Opus 5.5 High | 18,542 | 18,345 | |
| Hydrogen XHigh | 21,360 | 23,742 | 149 s / 235 s |
| Neon XHigh | 24,861 | 30,887 | 293 s / 307 s |

Every model overshot that target. Opus came in at about 2x, while Neon reached 2.8x to 3.3x.

## Judging

`temp/hydro/judge.py` runs a blind pairwise comparison. The judge receives the writing rules, the full transcript plus OCR, and two notes labeled A and B. It scores each note from 1 to 10 on accuracy, coverage, structure and readability, adherence to the writing rules, and depth, then finishes with `VERDICT A`, `B`, or `TIE`.

| Judge | Model | How it ran |
|---|---|---|
| Opus | `claude-opus-5-5`, effort high | Claude Code bundled with Claude Desktop (`cli_path`) |
| Neon | `gemini-4-neon-xhigh` | `agy` |

### Pitfall: agy truncates long stdin

`agy` silently truncates very long stdin messages. The judge input was about 400 KB and lost its final 64 to 76 KB, so Neon never saw note B and refused to judge. The fix was to write the materials to `input.md` in `agy`'s working directory and tell the model to read that file. The truncated runs are kept in `temp/hydro/out/neon-truncated/`.

## Results

| Pair | Judge | Order | cloud | ai |
|---|---|---|---|---|
| Opus vs Hydrogen | Opus | random (Opus shown as A both times) | Opus | Opus |
| Opus vs Hydrogen | Neon | Opus first | Opus | Opus |
| Opus vs Hydrogen | Neon | Hydrogen first | Opus | Opus |
| Opus vs Neon | Neon | Opus first | Neon (40 vs 39 of 50) | Opus |
| Opus vs Neon | Neon | Neon first | Opus | Opus |

Opus won 9 of the 10 runs. In the cloud Opus vs Neon pair, whichever note appeared second won both times, so that pair counts as a tie.

### Why the judges preferred Opus

Both judges gave the same reasons: Opus stayed closer to what the lecture covered, tracked the target length more closely, and had a cleaner structure for revision.

On the AI lecture, Hydrogen:

- Wrote "80,000 points", contradicting its own figure of 0.067% of 1.2e7 (about 8,000).
- Credited "9 defenses broken" to AutoAttack, whereas the slide places it under 2018.
- Rewrote Carlini's background.
- Put Chinese inside LaTeX (for example, `$15\text{ 米}$`), which the writing rules forbid.
- Added material the lecture did not cover, such as catastrophic forgetting and formal verification.

On the cloud lecture, Hydrogen came in at about 2x the target length, used inflated wording, and included unsupported claims such as "对业务库性能影响极小", "生产中最常用且体验极佳", and a reference to Postel's Law.

### Where Gemini did better

- More slide detail and course logistics: Hydrogen caught that the Lab 2 presentation moved to next week.
- Hydrogen corrected a mislabeled slide citation to Duan et al., CVPR 2020.
- Neon explained concepts in more depth, scoring 9 vs 8 on depth for the cloud lecture.

## A judge error, and the fix to the Opus notes

The Opus judge faulted Hydrogen for writing the lidar range as "十余米至几十米", stating that the recording gave "一百多米". A Neon judge then pointed out that the Opus summary itself wrote "一百多米".

Checking the transcript shows "1十0多米 ... 就你就响了10多米". The lecturer's point is that lidar only sees a short range, so at 60 km/h the car brakes too late, which fits "十多米". The Opus notes were corrected to 十多米 and the PDF was rebuilt.

Lesson: judges make factual mistakes too. Check disputed claims against the transcript.

## Bias checks

| Bias | Check | Finding |
|---|---|---|
| Self-preference | Opus judging Opus was a concern, so Neon (same Gemini family as Hydrogen) judged as well | Neon picked Opus in all 4 Hydrogen runs and did not prefer its own Neon summaries on the AI lecture |
| Position | Neon ran both orders | Appeared only in the cloud Opus vs Neon pair |
| Length | Compared verdicts with note length | The longer notes lost |

With a sample of 2 lectures, the result is a strong lean toward Opus, short of proof.

## Reproduce

The scripts live in `temp/hydro/`. Because `temp/` is git-ignored, they exist only on the local machine.

```bash
# 1. Capture the exact Opus prompt (set HYDRO_PROMPT_OUT first)
python -m temp.hydro.capture_run <course_id>

# 2. Summarize with an agy model
python temp/hydro/run_agy.py <prompt.json> <out.md> --model <agy model id>

# 3. Judge a pair
python -m temp.hydro.judge <prompt.json> <opus.md> <other.md> <out.md> \
  [claude-opus-5-5|agy:<model>] [opus-first|<other>-first|random] [other name]
```

Outputs from this run are in `temp/hydro/out/`.
