#!/usr/bin/env python3
"""CLI:  python clipper.py video.mp4 --clips 5 --upload youtube
        python clipper.py https://youtu.be/XXXX --provider ollama"""
import argparse
from pathlib import Path

import pipeline
import uploader


def main():
    p = argparse.ArgumentParser(description="AI video clipper")
    p.add_argument("source", help="video file or URL")
    p.add_argument("--out", default="clips")
    p.add_argument("--clips", type=int, default=5)
    p.add_argument("--min", type=int, default=20)
    p.add_argument("--max", type=int, default=60)
    p.add_argument("--whisper", default="small")
    p.add_argument("--provider", choices=["anthropic", "ollama"], default="anthropic")
    p.add_argument("--model", default=None)
    p.add_argument("--track", choices=["auto", "center"], default="auto",
                   help="auto = scene-aware active-speaker framing")
    p.add_argument("--horizontal", action="store_true")
    p.add_argument("--no-captions", action="store_true")
    p.add_argument("--no-energy", action="store_true")
    p.add_argument("--upload", choices=["youtube", "tiktok", "instagram"])
    p.add_argument("--privacy", default="private", help="YouTube: private/unlisted/public")
    a = p.parse_args()

    src = a.source
    if src.startswith(("http://", "https://")):
        print("Downloading...")
        src, _ = pipeline.download(src, Path(a.out))
    clips = pipeline.run_pipeline(src, a.out, dict(
        clips=a.clips, min=a.min, max=a.max, whisper=a.whisper, provider=a.provider,
        model=a.model, track=a.track, horizontal=a.horizontal,
        captions=not a.no_captions, energy=not a.no_energy))

    if a.upload:
        for c in clips:
            path = Path(a.out) / c["file"]
            caption = f"{c['title']}\n\n{c.get('description', '')}\n{' '.join(c['hashtags'])}"
            print(f"Uploading {c['file']} to {a.upload}...")
            if a.upload == "youtube":
                print(" ", uploader.upload_youtube(path, c["title"], caption, privacy=a.privacy))
            elif a.upload == "tiktok":
                print(" ", uploader.upload_tiktok(path, caption))
            else:
                print("  Instagram needs a public URL; use the web app with PUBLIC_BASE_URL set.")


if __name__ == "__main__":
    main()
