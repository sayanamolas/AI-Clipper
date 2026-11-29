"""Scene-aware, multi-speaker reframing for 9:16 crops.

For each clip we:
  1. detect hard cuts with ffmpeg,
  2. sample faces every 0.5s with OpenCV,
  3. with several faces, pick the one whose mouth region moves most (active speaker),
  4. hold each framing for a minimum dwell time so the crop never jitters,
  5. emit an ffmpeg expression that jumps the crop to the right person over time.
"""
import os
import re
import subprocess
import urllib.request
from pathlib import Path

STEP = 0.5
MAX_KEYS = 14


def detect_cuts(video, start, end, thresh=0.35):
    cmd = ["ffmpeg", "-hide_banner", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}",
           "-i", str(video), "-vf", f"select='gt(scene,{thresh})',showinfo",
           "-an", "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return [float(m) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]


CASCADE_URL = ("https://raw.githubusercontent.com/opencv/opencv/4.x/data/"
               "haarcascades/haarcascade_frontalface_default.xml")


def load_cascade():
    """Use OpenCV's bundled face model, or download it once if this build lacks it."""
    import cv2
    path = Path(getattr(getattr(cv2, "data", None), "haarcascades", "")) / "haarcascade_frontalface_default.xml"
    if not path.exists():
        path = Path.home() / ".cache" / "ai-clipper" / "haarcascade_frontalface_default.xml"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(CASCADE_URL, path)
    cascade = cv2.CascadeClassifier(str(path))
    if cascade.empty():
        raise RuntimeError(f"Could not load face model at {path}")
    return cascade


def sample_targets(video, start, end):
    """[(t, face_center_x or None)] relative to clip start."""
    import cv2

    cascade = load_cascade()
    cap = cv2.VideoCapture(str(video))
    out, prev, t = [], None, 0.0
    while t < end - start:
        cap.set(cv2.CAP_PROP_POS_MSEC, (start + t) * 1000)
        ok1, f1 = cap.read()
        for _ in range(3):
            cap.grab()
        ok2, f2 = cap.read()
        if not ok1:
            out.append((t, prev))
            t += STEP
            continue
        g1 = cv2.GaussianBlur(cv2.cvtColor(f1, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        faces = cascade.detectMultiScale(
            g1, 1.2, 5, minSize=(max(60, g1.shape[0] // 12),) * 2)
        x = prev
        if len(faces) == 1:
            fx, _, fw, _ = faces[0]
            x = fx + fw / 2
        elif len(faces) > 1:
            best, best_score = None, -1.0
            g2 = cv2.GaussianBlur(cv2.cvtColor(f2, cv2.COLOR_BGR2GRAY), (5, 5), 0) if ok2 else g1
            for fx, fy, fw, fh in faces:
                y0 = fy + int(fh * 0.6)  # lower face = mouth region
                score = float(abs(g1[y0:fy + fh, fx:fx + fw].astype(int)
                                  - g2[y0:fy + fh, fx:fx + fw].astype(int)).mean())
                if score > best_score:
                    best, best_score = fx + fw / 2, score
            # barely any motion anywhere -> keep the current speaker
            x = best if best_score > 1.0 or prev is None else prev
        prev = x
        out.append((t, x))
        t += STEP
    cap.release()
    return out


def plan_keys(samples, cuts, crop_w, dwell):
    shift = 0.18 * crop_w
    cur, cand, cand_t, keys = None, None, None, []
    for t, x in samples:
        if x is None:
            continue
        cut = next((c for c in cuts if t - STEP < c <= t), None)
        if cur is None:
            cur = x
            keys.append((0.0, cur))
        elif cut is not None:                      # new shot: re-frame immediately
            cand = None
            if abs(x - cur) > shift:
                cur = x
                keys.append((cut, cur))
        elif abs(x - cur) > shift:                 # speaker/position changed: require dwell
            if cand is None or abs(x - cand) > shift:
                cand, cand_t = x, t
            elif t - cand_t >= dwell:
                cur = cand
                keys.append((cand_t, cur))
                cand = None
        else:
            cand = None
    return keys


def crop_x_expr(video, start, end, src_w, src_h, crop_w):
    """ffmpeg expression for the crop's left edge, or None if no face was found."""
    samples = sample_targets(video, start, end)
    if not any(x is not None for _, x in samples):
        return None
    cuts = detect_cuts(video, start, end)
    dwell, keys = 1.2, []
    while True:
        keys = plan_keys(samples, cuts, crop_w, dwell)
        if len(keys) <= MAX_KEYS:
            break
        dwell *= 1.5
    lefts = [(t, int(min(max(x - crop_w / 2, 0), src_w - crop_w))) for t, x in keys]
    expr = str(lefts[-1][1])
    for i in range(len(lefts) - 2, -1, -1):
        expr = f"if(lt(t,{lefts[i + 1][0]:.2f}),{lefts[i][1]},{expr})"
    return expr
