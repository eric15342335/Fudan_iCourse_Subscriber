# 本地运行（本 fork 用法）

这个 fork 基于 [LeafCreeper/Fudan_iCourse_Subscriber](https://github.com/LeafCreeper/Fudan_iCourse_Subscriber)。原项目靠 GitHub Actions 定时跑完发邮件；这里改成了在自己电脑上跑，用本机 CPU 或显卡做语音识别，可以用 Claude 订阅写总结，结果保存成 Markdown 和 PDF，不发邮件。

原项目的 `main.py` 和 Actions 流程都没动，下面写的功能大多只在 `scripts/` 里的脚本中生效。和上游同步的方法看 [FORK.md](FORK.md)。

## 和原项目的区别

| 功能 | 原项目 | 本 fork |
| --- | --- | --- |
| 运行位置 | GitHub Actions，每天定时 | 自己电脑，手动运行 |
| 登录二次验证 | TOTP 动态口令 | 用复旦 App 扫码，登录状态能存几天，期间不用再扫 |
| 网络 | 走 WebVPN | 默认走 WebVPN；在校园网内可以设 `USE_WEBVPN=0` 直连 |
| 语音识别 | CPU | CPU 或 NVIDIA 显卡（CUDA），支持多条流水线并行，也可选 FireRedASR2 模型 |
| 总结 | API Key（ModelScope、DeepSeek、Gemini） | 同样支持，也可以用 Claude 订阅 |
| 输出 | 邮件 | `temp/summaries/` 下的 Markdown，能转成 PDF |

## 准备工作

1. 装 Python 依赖：`pip install -r requirements.txt`。要用 Claude 订阅写总结，再装 `requirements-claude.txt`；要转 PDF，再装 `requirements-pdf.txt`。
2. 去 [sherpa-onnx asr-models](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) 下载语音识别模型和 `silero_vad.onnx`，默认用的是 SenseVoice。解压后放在仓库根目录，或者用 `ASR_MODEL_DIR` 和 `SILERO_VAD_PATH` 指定位置（相对路径从仓库根目录算起）。SenseVoice 的模型包里同时有 `model.onnx` 和 `model.int8.onnx`，CPU 和 CUDA 流水线共用这一份就行。
3. 在仓库根目录新建 `.env`，至少填上 `StuId`、`UISPsw` 和 `COURSE_IDS`。脚本不会自动读 `.env`，每次跑之前先在 shell 里加载：`set -a && source .env && set +a`（Git Bash）。

## 扫码登录

```bash
python -m scripts.icourse_login
```
登录走到二次验证时，程序会把二维码存成 `temp/qr.jpg` 并把路径打出来，你用复旦 App 扫一下就行。二维码大约 30 秒失效，程序会自动换新的，2 分钟内没扫码就会停止。登录成功后，状态会存在 `temp/icourse_session.json`，后面几天再跑都会直接复用，不用重新扫。这个文件相当于你的登录凭据，不要发给别人，也不要提交到仓库。

## 处理新课

先看一眼有哪些新课待处理，这一步不会真的跑：

```bash
python -u -m scripts.run_lectures --list
```
处理全部新课（语音识别 + PPT 识别 + 总结）：

```bash
python -u -m scripts.run_lectures
```
* 只想跑某门课或某一节，用 `python -m scripts.run_lectures <课程ID>` 或 `<课程ID>:<YYYY-MM-DD>`。
* 总结会写到 `temp/summaries/<日期> <课程名>.md`。
* 转写过的课次会直接复用，中途停掉再跑，只会重做当时正在处理的那几节。
* 不想处理的课次（比如考试录像），把 sub_id 写进 `.env` 的 `SKIP_SUB_IDS`，多个用逗号隔开。`--list` 的输出里能看到每节课的 sub_id。
* 有些课的 PPT 识别效果很差，把课程 ID 写进 `NO_OCR_COURSE_IDS`（多个用逗号隔开），总结时就会只用语音转写。

### 先转写，之后再总结

总结额度不够时，你可以先只做语音识别和 PPT 识别，等额度恢复再补总结：

```bash
python -u -m scripts.run_lectures --no-summary
python -m scripts.summarize_pending --status   # 查看还在排队的课次
python -m scripts.summarize_pending            # 补做总结
```
`summarize_pending` 不需要登录 iCourse，也不需要语音模型。连续两节失败（通常是额度用完了）就会停下来，剩下的课次继续排队。

### 显卡加速和多条流水线

如果你要用 NVIDIA 显卡跑 CUDA，单建一个虚拟环境安装 `requirements-cuda.txt`（它会替换 CPU 版的 sherpa-onnx）。不要在这个环境里装 `onnxruntime-gpu`，否则会和 sherpa-onnx 自带的 onnxruntime 冲突。

```bash
bash scripts/run_lanes.sh               # 识别 + 总结
bash scripts/run_lanes.sh --no-summary  # 只做识别
```
`run_lanes.sh` 会同时起 `CUDA_LANES` 条 CUDA 流水线和 `CPU_LANES` 条 CPU 流水线（默认各 3 条），各自处理一部分课次，日志存在 `temp/run/`。所有流水线加起来最多占 `MAX_CPU_PCT`% 的 CPU 核心（默认 80）。默认值是按 RTX 5060 8 GB 调的，换别的机器需要自己调整。

2026-11-26 在这台机器上用 SenseVoice 测过速度（同时还有其他识别任务在跑）：CUDA 全精度约 50 倍实时，CUDA int8 约 21 倍，CPU int8 约 25 倍，CPU 全精度约 15 倍。CUDA 流水线会自动选全精度模型，CPU 流水线用 int8。

### 其他语音模型

设置 `ASR_BACKEND=firered-aed`，再把 `ASR_MODEL_DIR` 指向 FireRedASR2 AED 模型目录，普通话识别会更准，但速度慢好几倍。

## 用 Claude 订阅写总结

装好 `requirements-claude.txt` 后，先跑一次 `claude login` 登录，再在 `.env` 里设上 `USE_CLAUDE_SUBSCRIPTION=1`。总结的推理强度用 `SUMMARY_EFFORT` 调，可选 low、medium、high、xhigh、max，默认是 high。这个选项只供个人使用，设置后会忽略 `ANTHROPIC_API_KEY`。

## 转成 PDF

```bash
python -m scripts.md_to_pdf "temp/summaries/<文件>.md" --out-dir temp/pdf
```
电脑上需要装有 Chrome 或 Edge，而且转换时得联网，排版样式、公式和代码高亮都是从 CDN 加载的。

## 其他脚本

* `python -m scripts.summarize_local "<视频文件>" --title <课程名>`：总结你手上的录像，结果写到 `temp/summaries/`。
* `python -m scripts.export_slides <sub_id>`：把某节课的 PPT 截图导出成 PDF。
* `python -m scripts.bench_asr data/audio/<sub_id>.raw --provider cuda`：拿处理过的课次音频测语音识别速度。

## 校园网直连

如果你当前网络能直接访问 `icourse.fudan.edu.cn` 和 `id.fudan.edu.cn`，设一下 `USE_WEBVPN=0` 就不用经过 WebVPN 了。
