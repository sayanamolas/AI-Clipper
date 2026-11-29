# AI-Clipper
Turn long videos into captioned vertical clips with Whisper, an LLM and ffmpeg.
<div align="center">

# AI Clipper

**Turn long videos into captioned, vertical short-form clips, automatically.**

Transcribe with Whisper · pick highlights with an LLM · reframe to 9:16 · burn in word-by-word captions · publish.

![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![ffmpeg](https://img.shields.io/badge/requires-ffmpeg-orange)
![Status](https://img.shields.io/badge/status-beta-yellow)

</div>

<!-- Add a screenshot or GIF of the web UI here:
![AI Clipper web UI](docs/screenshot.png)
-->

---

## Table of contents

- [Features](#features)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Usage](#usage)
- [Configuration](#configuration)
- [Publishing to platforms](#publishing-to-platforms)
- [Project structure](#project-structure)
- [Output format](#output-format)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Responsible use](#responsible-use)
- [License](#license)

---

## Features

- **Automatic transcription** using [faster-whisper](https://github.com/SYSTRAN/faster-whisper), with word-level timestamps. Runs locally.
- **AI highlight detection.** An LLM reads the transcript and picks self-contained, hook-driven moments. It also writes a title, caption and hashtags for each clip.
- **Audio-energy scoring.** Loud, animated moments are flagged for the LLM, and the final clip score blends AI judgment (80%) with audio energy (20%).
- **Works on long videos.** Transcripts are analyzed in overlapping 15-minute windows, then merged without overlapping clips.
- **Vertical reframing (9:16)** with scene-aware active-speaker tracking, or a simple center crop.
- **Animated captions.** Word-by-word highlighted subtitles burned into the video.
- **Choice of AI backend.** Use the Claude API, or a free local model through [Ollama](https://ollama.com).
- **Two interfaces.** A command-line tool and a local web UI with preview and download.
- **Optional publishing** to YouTube Shorts, TikTok and Instagram Reels.
- **Caching.** The transcript is saved, so re-runs skip the slowest step.

## How it works

```mermaid
flowchart LR
    A[Video file or URL] --> B[Whisper transcription]
    A --> C[Audio energy analysis]
    B --> D[LLM highlight selection]
    C --> D
    D --> E[Snap cuts to word boundaries]
    E --> F[Scene-aware 9:16 reframing]
    F --> G[Burn-in captions with ffmpeg]
    G --> H[Clips + metadata]
    H --> I[Optional upload]
```

**Framing (`--track auto`).** For each clip the tool detects shot cuts, samples faces every 0.5 s with OpenCV, and (when several faces are visible) follows the face with the most mouth movement. Each framing is held for at least 1.2 s to avoid jitter. When no face is found it falls back to a center crop.

## Requirements

| Requirement | Notes |
|---|---|
| Python 3.9+ | |
| [ffmpeg](https://ffmpeg.org/download.html) | Must be available on your `PATH` |
| An LLM backend | **Either** an [Anthropic API key](https://console.anthropic.com) **or** [Ollama](https://ollama.com) installed locally |
| ~2 GB disk | For the Whisper model and working files (more for long videos) |
| NVIDIA GPU | Optional. Speeds up transcription considerably |

## Installation

```bash
git clone https://github.com/YOUR-USERNAME/ai-clipper.git
cd ai-clipper

# (recommended) create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

Install ffmpeg:

```bash
# macOS
brew install ffmpeg
# Ubuntu / Debian
sudo apt install ffmpeg
# Windows (PowerShell)
winget install Gyan.FFmpeg
```

Set up an AI backend (pick one):

```bash
# Option 1: Claude API
export ANTHROPIC_API_KEY=your_key            # Windows PowerShell: $env:ANTHROPIC_API_KEY="your_key"

# Option 2: free local model
ollama pull llama3.1:8b
```

## Quick start

**Web UI**

```bash
python app.py
```

Open <http://127.0.0.1:5000>, upload a video, and click **Create clips**.

**Command line**

```bash
python clipper.py my_video.mp4 --clips 5
```

Clips are written to `./clips/`.

## Usage

```bash
python clipper.py <video-file-or-url> [options]
```

| Option | Default | Description |
|---|---|---|
| `--out DIR` | `clips` | Output folder |
| `--clips N` | `5` | Number of clips to produce |
| `--min SEC` | `20` | Minimum clip length in seconds |
| `--max SEC` | `60` | Maximum clip length in seconds |
| `--whisper SIZE` | `small` | `tiny`, `base`, `small`, `medium` or `large-v3` (larger is slower but more accurate) |
| `--provider NAME` | `anthropic` | `anthropic` or `ollama` |
| `--model NAME` | provider default | Model name (e.g. `llama3.2:3b` for Ollama) |
| `--track MODE` | `auto` | `auto` (follow speaker) or `center` |
| `--horizontal` | off | Keep the original aspect ratio |
| `--no-captions` | off | Do not burn in captions |
| `--no-energy` | off | Skip audio-energy scoring |
| `--upload TARGET` | none | `youtube`, `tiktok` or `instagram` |
| `--privacy LEVEL` | `private` | YouTube privacy: `private`, `unlisted` or `public` |

**Examples**

```bash
# Ten clips between 30 and 90 seconds, higher-accuracy transcription
python clipper.py podcast.mp4 --clips 10 --min 30 --max 90 --whisper medium

# Fully local: no API key needed
python clipper.py talk.mp4 --provider ollama --model llama3.1:8b

# Keep horizontal, no captions
python clipper.py demo.mp4 --horizontal --no-captions

# Generate clips and upload them to YouTube as private Shorts
python clipper.py interview.mp4 --upload youtube --privacy private
```

## Configuration

Settings are read from environment variables:

| Variable | Used for |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API (`--provider anthropic`) |
| `OLLAMA_HOST` | Ollama server address (default `http://localhost:11434`) |
| `TIKTOK_ACCESS_TOKEN` | TikTok upload |
| `IG_USER_ID`, `IG_ACCESS_TOKEN` | Instagram Reels upload |
| `PUBLIC_BASE_URL` | Public HTTPS address of the web app (Instagram needs a public video URL) |

Never commit keys or tokens to Git. `.gitignore` already excludes `.env`, `client_secret.json` and `youtube_token.json`.

## Publishing to platforms

| Platform | Status | Setup |
|---|---|---|
| **YouTube Shorts** | Supported | In Google Cloud, enable *YouTube Data API v3*, create an **OAuth client ID (Desktop app)**, and save it as `client_secret.json` in the project folder. The first upload opens a browser to authorize. New API projects may need a Google audit before videos can be public, and daily quota is limited. |
| **TikTok** | Experimental | Requires an approved TikTok developer app with the `video.publish` scope. Unaudited apps can only post private videos. |
| **Instagram Reels** | Experimental | Requires a Business or Creator account, and the video served from a public HTTPS URL. |

> The TikTok and Instagram integrations follow the official documentation but have **not** been tested against the live APIs. Review the platform docs and test with a private account first.

## Project structure

```
ai-clipper/
├── app.py            # Flask web UI (local use)
├── clipper.py        # Command-line interface
├── pipeline.py       # Core pipeline: transcribe → highlights → render
├── tracker.py        # Scene-aware active-speaker reframing
├── signals.py        # Audio-energy analysis
├── llm.py            # Claude / Ollama provider layer
├── uploader.py       # YouTube, TikTok, Instagram publishing
├── requirements.txt
├── LICENSE
└── README.md
```

## Output format

For each run the output folder contains:

```
clips/
├── 01_clip-title.mp4      # rendered clip
├── 01_clip-title.jpg      # thumbnail
├── ...
├── clips.json             # metadata for every clip
└── transcript.json        # cached transcript (re-used on re-runs)
```

Example `clips.json` entry:

```json
{
  "start": 124.3,
  "end": 171.8,
  "title": "Why most startups fail early",
  "score": 87,
  "llm_score": 90,
  "energy_score": 74,
  "reason": "Strong opening claim, complete story arc, ends on a clear takeaway.",
  "description": "The mistake that quietly kills most early-stage startups.",
  "hashtags": ["#startups", "#founders", "#business"],
  "file": "01_why-most-startups-fail-early.mp4"
}
```

## Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| `ffmpeg: command not found` | ffmpeg is not installed or not on `PATH`. Install it, then **reopen your terminal**. |
| `python` is not recognized | Use `py` (Windows) or `python3` (macOS/Linux), or reinstall Python with "Add to PATH" ticked. |
| `anthropic.AuthenticationError` | `ANTHROPIC_API_KEY` is missing or wrong. Set it in the same terminal you run the tool from. |
| Connection error with Ollama | Ollama is not running, or the model is not pulled. Run `ollama pull llama3.1:8b`. |
| "The model returned no usable clips" | The AI reply was not valid or fell outside your `--min`/`--max` range. Widen the range, or try a stronger model. |
| "No speech detected" | The video has no clear spoken audio. This tool selects clips from speech. |
| CUDA / cuDNN error during transcription | GPU libraries are missing. Use a CPU environment, or install the matching CUDA libraries. |
| Slow transcription | Use `--whisper base`, or run on a machine with an NVIDIA GPU. |
| URL download fails | Update the downloader: `pip install -U yt-dlp`. |

## Limitations

- Clip selection works from the **transcript**, so music-only or silent videos are not supported.
- Speaker tracking is a lightweight heuristic (face detection plus mouth movement). Panel or split-screen layouts may need `--track center`.
- Local LLMs (Ollama) generally pick weaker highlights than larger hosted models.
- The web UI has **no authentication** and processes one video at a time. It is intended for local use. Do not expose it to the public internet as-is.
- Captions are English-oriented by default styling; other languages transcribe, but caption fonts may need adjusting.

## Roadmap

- [ ] Caption style presets (fonts, colors, positions)
- [ ] Optional hook-title overlay at the start of each clip
- [ ] Speaker diarization for more accurate active-speaker framing
- [ ] Authentication and job queue for hosted deployments
- [ ] Docker image
- [ ] Automated tests and CI

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

## Responsible use

Only clip, download and publish videos that you own or have permission to use. You are responsible for complying with copyright law and with the terms of service of every platform you download from or publish to. The URL-download feature is provided for content you have rights to.

## License

Released under the [MIT License](LICENSE).

## Acknowledgments

Built on [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [FFmpeg](https://ffmpeg.org), [OpenCV](https://opencv.org), [Flask](https://flask.palletsprojects.com), [yt-dlp](https://github.com/yt-dlp/yt-dlp), and the [Anthropic API](https://docs.anthropic.com) / [Ollama](https://ollama.com).
