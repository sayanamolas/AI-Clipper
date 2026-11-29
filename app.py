#!/usr/bin/env python3
"""Web UI:  python app.py  ->  http://127.0.0.1:5000   (local use; no auth built in)"""
import os
import threading
import traceback
import uuid
from pathlib import Path

from flask import Flask, abort, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

import pipeline
import uploader

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 ** 3
ROOT = Path("jobs")
ROOT.mkdir(exist_ok=True)
JOBS, LOCK = {}, threading.Lock()   # one render at a time


def worker(jid, src, url, opts):
    job, d = JOBS[jid], ROOT / jid
    log = job["log"].append
    try:
        with LOCK:
            job["status"] = "running"
            if url:
                log("Downloading video...")
                src, _ = pipeline.download(url, d)
            job["clips"] = pipeline.run_pipeline(src, d / "clips", opts, log)
        job["status"] = "done"
    except Exception as e:
        traceback.print_exc()
        job["status"], job["error"] = "error", str(e)


@app.post("/api/jobs")
def create_job():
    f = request.form
    jid = uuid.uuid4().hex[:8]
    d = ROOT / jid
    d.mkdir()
    src, url = None, (f.get("url") or "").strip() or None
    up = request.files.get("file")
    if up and up.filename:
        src = d / ("source" + Path(secure_filename(up.filename)).suffix)
        up.save(src)
    elif not url:
        return jsonify(error="Provide a file or a URL"), 400
    opts = dict(clips=int(f.get("clips", 5)), min=int(f.get("min", 20)),
                max=int(f.get("max", 60)), provider=f.get("provider", "anthropic"),
                model=f.get("model") or None, track=f.get("track", "auto"),
                whisper=f.get("whisper", "small"), captions=f.get("captions") == "on",
                horizontal=f.get("horizontal") == "on")
    JOBS[jid] = dict(status="queued", log=[], clips=[], error=None)
    threading.Thread(target=worker, args=(jid, src, url, opts), daemon=True).start()
    return jsonify(id=jid)


@app.get("/api/jobs/<jid>")
def job_status(jid):
    j = JOBS.get(jid) or abort(404)
    return jsonify(status=j["status"], log=j["log"], clips=j["clips"], error=j["error"])


@app.get("/files/<jid>/<name>")
def files(jid, name):
    if jid not in JOBS:
        abort(404)
    return send_from_directory((ROOT / jid / "clips").resolve(), name)


@app.post("/api/jobs/<jid>/upload")
def upload(jid):
    job, body = JOBS.get(jid) or abort(404), request.get_json()
    clip = next((c for c in job["clips"] if c["file"] == body.get("file")), None) or abort(404)
    path = ROOT / jid / "clips" / clip["file"]
    caption = f"{clip['title']}\n\n{clip.get('description', '')}\n{' '.join(clip['hashtags'])}"
    try:
        p = body.get("platform")
        if p == "youtube":
            res = uploader.upload_youtube(path, clip["title"], caption,
                                          privacy=body.get("privacy", "private"))
        elif p == "tiktok":
            res = uploader.upload_tiktok(path, caption)
        elif p == "instagram":
            res = uploader.upload_instagram_reel(
                f"{os.environ['PUBLIC_BASE_URL'].rstrip('/')}/files/{jid}/{clip['file']}", caption)
        else:
            return jsonify(ok=False, error="Unknown platform"), 400
        return jsonify(ok=True, result=res)
    except Exception as e:
        return jsonify(ok=False, error=f"{type(e).__name__}: {e}"), 500


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Clipper</title>
<style>
:root{--bg:#fff;--fg:#1a1a1a;--card:#f4f4f6;--mut:#666;--acc:#5b3df5;--bd:#ddd}
@media(prefers-color-scheme:dark){:root{--bg:#121214;--fg:#eee;--card:#1d1d21;--mut:#9a9aa5;--bd:#333}}
*{box-sizing:border-box}body{margin:0;font:15px system-ui,sans-serif;background:var(--bg);color:var(--fg)}
main{max-width:1000px;margin:auto;padding:24px}h1{margin:0 0 4px}.sub{color:var(--mut);margin:0 0 20px}
form,.clip{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:10px 0}
label{display:flex;flex-direction:column;font-size:12px;color:var(--mut);gap:4px}
input,select{padding:8px;border-radius:8px;border:1px solid var(--bd);background:var(--bg);color:var(--fg);font:inherit}
label.chk{flex-direction:row;align-items:center;gap:8px;color:var(--fg);font-size:14px}
button{background:var(--acc);color:#fff;border:0;border-radius:8px;padding:9px 14px;font:inherit;cursor:pointer}
button.sec{background:transparent;color:var(--fg);border:1px solid var(--bd)}button:disabled{opacity:.5}
pre{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;max-height:180px;overflow:auto;font-size:12px;white-space:pre-wrap}
#clips{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:14px;margin-top:16px}
video{width:100%;border-radius:8px;background:#000;aspect-ratio:9/16;object-fit:cover}
.clip h3{margin:10px 0 4px;font-size:15px}.meta{color:var(--mut);font-size:12px;margin:2px 0}
.btns{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}.btns button,.btns a{font-size:12px;padding:6px 9px}
a.b{border:1px solid var(--bd);border-radius:8px;color:var(--fg);text-decoration:none}
</style></head><body><main>
<h1>AI Clipper</h1><p class="sub">Long video in, captioned vertical clips out.</p>
<form id="f">
<div class="row"><label>Video file<input type="file" name="file" accept="video/*"></label>
<label>…or video URL (only content you have rights to)<input type="url" name="url" placeholder="https://"></label></div>
<div class="row">
<label>Clips<input type="number" name="clips" value="5" min="1" max="20"></label>
<label>Min seconds<input type="number" name="min" value="20"></label>
<label>Max seconds<input type="number" name="max" value="60"></label>
<label>Highlight AI<select name="provider"><option value="anthropic">Claude (API key)</option><option value="ollama">Local (Ollama)</option></select></label>
<label>Model (optional)<input name="model" placeholder="default"></label>
<label>Whisper size<select name="whisper"><option>tiny</option><option>base</option><option selected>small</option><option>medium</option><option>large-v3</option></select></label>
<label>Framing<select name="track"><option value="auto">Auto: follow speaker</option><option value="center">Center crop</option></select></label>
</div>
<div class="row"><label class="chk"><input type="checkbox" name="captions" checked> Burn-in captions</label>
<label class="chk"><input type="checkbox" name="horizontal"> Keep horizontal (no 9:16)</label></div>
<button id="go">Create clips</button></form>
<pre id="log" hidden></pre><div id="clips"></div>
<script>
const $=s=>document.querySelector(s);let jid=null,timer=null,shown=0;
$("#f").onsubmit=async e=>{e.preventDefault();$("#go").disabled=true;$("#clips").innerHTML="";shown=0;
 const r=await fetch("/api/jobs",{method:"POST",body:new FormData(e.target)});const j=await r.json();
 if(!r.ok){alert(j.error);$("#go").disabled=false;return}
 jid=j.id;$("#log").hidden=false;$("#log").textContent="";timer=setInterval(poll,2000)};
async function poll(){const j=await (await fetch("/api/jobs/"+jid)).json();
 $("#log").textContent=j.log.join("\n")+(j.error?"\nERROR: "+j.error:"");$("#log").scrollTop=1e9;
 if(j.status=="done"||j.status=="error"){clearInterval(timer);$("#go").disabled=false;
  if(j.status=="done")render(j.clips)}}
function el(t,p={},kids=[]){const n=Object.assign(document.createElement(t),p);kids.forEach(k=>n.append(k));return n}
function render(clips){const box=$("#clips");box.innerHTML="";clips.forEach(c=>{
 const u="/files/"+jid+"/";const v=el("video",{controls:true,preload:"metadata",src:u+c.file,poster:u+c.thumb});
 const st=el("div",{className:"meta"});st.textContent=`Score ${c.score}`+(c.energy_score!=null?` (AI ${c.llm_score}, energy ${c.energy_score})`:"")+` · ${Math.round(c.end-c.start)}s`;
 const btns=el("div",{className:"btns"},[el("a",{className:"b",href:u+c.file,download:c.file,textContent:"Download"})]);
 ["youtube","tiktok","instagram"].forEach(p=>{const b=el("button",{className:"sec",textContent:"→ "+p});
  b.onclick=async()=>{b.disabled=true;b.textContent="Uploading…";
   const r=await fetch(`/api/jobs/${jid}/upload`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({file:c.file,platform:p})});
   const j=await r.json();b.disabled=false;b.textContent=j.ok?"✓ "+p:"→ "+p;alert(j.ok?j.result:j.error)};btns.append(b)});
 const card=el("div",{className:"clip"},[v,el("h3",{textContent:c.title}),st,
  el("div",{className:"meta",textContent:c.reason||""}),el("div",{className:"meta",textContent:(c.description||"")+" "+(c.hashtags||[]).join(" ")}),btns]);
 box.append(card)})}
</script></main></body></html>"""


@app.get("/")
def index():
    return PAGE


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
