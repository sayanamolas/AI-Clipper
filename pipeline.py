"""Core pipeline: download -> transcribe -> audio energy -> LLM highlights -> render."""
import json
import math
import re
import subprocess
from pathlib import Path

import llm
import signals
import tracker

DEFAULTS = dict(clips=5, min=20, max=60, whisper="small", provider="anthropic",
                model=None, track="auto", horizontal=False, captions=True,
                caption_group=3, energy=True, keep_ass=False)


def run(cmd, **kw):
    subprocess.run(cmd, check=True, **kw)


def probe_dims(video):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)])
    w, h = out.decode().strip().split(",")[:2]
    return int(w), int(h)


def fmt_ts(sec):
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "clip"


# ---------- download (only use on content you own or have permission to clip) ----------
def download(url, dest_dir):
    import yt_dlp
    Path(dest_dir).mkdir(parents=True, exist_ok=True)
    opts = {"outtmpl": str(Path(dest_dir) / "source.%(ext)s"), "quiet": True,
            "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4"}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
        return Path(y.prepare_filename(info)).with_suffix(".mp4"), info.get("title")


# ---------- transcription ----------
def transcribe(video, model_size, workdir):
    from faster_whisper import WhisperModel
    audio = Path(workdir) / "audio.wav"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
         "-vn", "-ac", "1", "-ar", "16000", str(audio)])
    model = WhisperModel(model_size, compute_type="auto")
    segments, _ = model.transcribe(str(audio), word_timestamps=True, vad_filter=True)
    segs, words = [], []
    for s in segments:
        segs.append({"start": s.start, "end": s.end, "text": s.text.strip()})
        for w in s.words or []:
            words.append({"start": w.start, "end": w.end, "word": w.word.strip()})
    audio.unlink(missing_ok=True)
    return segs, words


# ---------- highlights ----------
PROMPT = """You are an expert short-form video editor (TikTok, Reels, Shorts).
Below is a timestamped transcript{energy_note}. Pick the {n} best self-contained clips.

Rules:
- Each clip must be between {min_s} and {max_s} seconds.
- Start with a strong hook (bold claim, question, or surprising statement).
- It must make sense without the rest of the video and end at a natural stopping point.
- Clips must not overlap. Use the timestamps (seconds) from the transcript.

Return ONLY a JSON array, no other text, in this shape:
[{{"start": 12.5, "end": 58.0, "title": "Short punchy title", "score": 0-100,
   "reason": "why it works", "description": "1-2 sentence social caption",
   "hashtags": ["#tag1", "#tag2", "#tag3"]}}]

TRANSCRIPT:
{transcript}
"""


def find_highlights(segs, flags, o, log):
    total = segs[-1]["end"]
    win, overlap = 900, 60                      # 15-minute windows, 1-minute overlap
    windows, s = [], 0.0
    while True:
        e = min(s + win, total)
        windows.append((s, e))
        if e >= total:
            break
        s = e - overlap
    found = []
    for i, (ws, we) in enumerate(windows, 1):
        lines = [("[%.1f]%s %s" % (g["start"], " [HIGH-ENERGY]" if f else "", g["text"]))
                 for g, f in zip(segs, flags) if ws <= g["start"] < we]
        if not lines:
            continue
        n_w = max(1, math.ceil(o["clips"] * (we - ws) / total) + (1 if len(windows) > 1 else 0))
        prompt = PROMPT.format(
            n=n_w, min_s=o["min"], max_s=o["max"], transcript="\n".join(lines),
            energy_note=" (lines marked [HIGH-ENERGY] had louder, more animated audio)"
            if any(flags) else "")
        try:
            reply = llm.complete(prompt, o["provider"], o["model"])
            found += llm.json_array(reply)
        except Exception as ex:
            log(f"  window {i}/{len(windows)} failed: {ex}")
    good = []
    for c in found:
        try:
            c["start"], c["end"] = float(c["start"]), min(float(c["end"]), total)
            c["score"] = float(c.get("score", 50))
            c["title"] = str(c.get("title", "clip"))
        except (KeyError, ValueError, TypeError):
            continue
        if c["start"] >= 0 and o["min"] - 5 <= c["end"] - c["start"] <= o["max"] + 10:
            good.append(c)
    good.sort(key=lambda c: -c["score"])
    picked = []
    for c in good:                              # greedy non-overlapping selection
        if all(c["end"] <= p["start"] or c["start"] >= p["end"] for p in picked):
            picked.append(c)
        if len(picked) == o["clips"]:
            break
    if not picked:
        raise RuntimeError("The model returned no usable clips.")
    return picked


def snap_to_words(clip, words):
    if words:
        clip["start"] = min(words, key=lambda w: abs(w["start"] - clip["start"]))["start"]
        clip["end"] = min(words, key=lambda w: abs(w["end"] - clip["end"]))["end"] + 0.15
    return clip


# ---------- captions ----------
ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Default,Arial,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,6,2,2,60,60,520,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""


def ass_time(t):
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def build_ass(words, start, end, path, group=3, highlight="&H0000E5FF"):
    ws = [w for w in words if w["start"] >= start - 0.05 and w["end"] <= end + 0.2]
    lines = [ASS_HEADER]
    for g in range(0, len(ws), group):
        chunk = ws[g:g + group]
        for i, w in enumerate(chunk):
            t0 = w["start"] - start
            t1 = (chunk[i + 1]["start"] if i + 1 < len(chunk) else w["end"]) - start
            text = " ".join(
                (f"{{\\c{highlight}}}{x['word'].upper()}{{\\c&H00FFFFFF}}" if j == i
                 else x["word"].upper()) for j, x in enumerate(chunk))
            lines.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Default,,0,0,0,,{text}\n")
    Path(path).write_text("".join(lines), encoding="utf-8")


# ---------- render ----------
def render_clip(video, clip, words, out_path, o, dims, log=print):
    src_w, src_h = dims
    start, end = clip["start"], clip["end"]
    vf = []
    if not o["horizontal"]:
        crop_w = min(src_w, int(src_h * 9 / 16) // 2 * 2)
        xexpr = None
        if o["track"] == "auto":
            try:
                xexpr = tracker.crop_x_expr(video, start, end, src_w, src_h, crop_w)
            except Exception as ex:
                log(f"  tracking failed, centering instead: {ex}")
        xexpr = xexpr or str(int((src_w - crop_w) / 2))
        vf += [f"crop={crop_w}:{src_h}:'{xexpr}':0", "scale=1080:1920"]
    ass_name = None
    if o["captions"]:
        ass_name = out_path.with_suffix(".ass").name
        build_ass(words, start, end, out_path.with_suffix(".ass"), o["caption_group"])
        vf.append(f"ass={ass_name}")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.2f}",
           "-i", str(Path(video).resolve()), "-t", f"{end - start:.2f}"]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac",
            "-b:a", "160k", "-movflags", "+faststart", out_path.name]
    run(cmd, cwd=out_path.parent)
    if ass_name and not o["keep_ass"]:
        out_path.with_suffix(".ass").unlink(missing_ok=True)
    thumb = out_path.with_suffix(".jpg")
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", out_path.name,
         "-frames:v", "1", thumb.name], cwd=out_path.parent)


def run_pipeline(video, out_dir, opts=None, log=print):
    o = {**DEFAULTS, **(opts or {})}
    video, out = Path(video), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "transcript.json"
    if cache.exists():
        data = json.loads(cache.read_text())
        segs, words = data["segments"], data["words"]
        log("Using cached transcript.")
    else:
        log("Transcribing (first run downloads the Whisper model)...")
        segs, words = transcribe(video, o["whisper"], out)
        cache.write_text(json.dumps({"segments": segs, "words": words}))
    if not segs:
        raise RuntimeError("No speech detected in this video.")
    prof = None
    if o["energy"]:
        log("Analyzing audio energy...")
        prof = signals.energy_profile(video)
    flags = signals.flag_segments(segs, prof) if prof is not None else [False] * len(segs)
    log(f"Finding highlights with {o['provider']}...")
    clips = [snap_to_words(c, words) for c in find_highlights(segs, flags, o, log)]
    for c in clips:                             # blend LLM judgment with audio energy
        c["llm_score"] = c["score"]
        if prof is not None:
            c["energy_score"] = round(signals.clip_energy_pct(prof, c["start"], c["end"]))
            c["score"] = round(0.8 * c["llm_score"] + 0.2 * c["energy_score"])
    clips.sort(key=lambda c: -c["score"])
    dims = probe_dims(video)
    for i, c in enumerate(clips, 1):
        name = f"{i:02d}_{slugify(c['title'])}.mp4"
        log(f"Rendering {i}/{len(clips)}: {fmt_ts(c['start'])}-{fmt_ts(c['end'])} {c['title']}")
        render_clip(video, c, words, out / name, o, dims, log)
        c["file"], c["thumb"] = name, name.replace(".mp4", ".jpg")
        c["hashtags"] = [h if h.startswith("#") else f"#{h}" for h in c.get("hashtags", [])]
    (out / "clips.json").write_text(json.dumps(clips, indent=2))
    log(f"Done: {len(clips)} clips in {out}/")
    return clips
