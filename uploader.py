"""Publish clips. YouTube is fully supported; TikTok and Instagram need approved API apps."""
import os
import time
from pathlib import Path

import requests


# ---------------- YouTube Shorts ----------------
def upload_youtube(path, title, description="", tags=None, privacy="private",
                   secrets="client_secret.json", token="youtube_token.json"):
    """First run opens a browser for OAuth. Get client_secret.json from Google Cloud
    Console (YouTube Data API v3 -> OAuth client ID -> Desktop app)."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    scopes = ["https://www.googleapis.com/auth/youtube.upload"]
    creds = Credentials.from_authorized_user_file(token, scopes) if Path(token).exists() else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            creds = InstalledAppFlow.from_client_secrets_file(secrets, scopes).run_local_server(port=0)
        Path(token).write_text(creds.to_json())
    yt = build("youtube", "v3", credentials=creds)
    body = {"snippet": {"title": title[:95] + " #Shorts", "description": description[:4900],
                        "tags": tags or [], "categoryId": "22"},
            "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}}
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(path), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return f"https://youtube.com/shorts/{resp['id']}"


# ---------------- TikTok (Content Posting API) ----------------
def upload_tiktok(path, caption, token=None, privacy="SELF_ONLY"):
    """Needs TIKTOK_ACCESS_TOKEN with the video.publish scope. Unaudited apps can only
    post private (SELF_ONLY) videos. Untested against the live API: check TikTok's docs."""
    token = token or os.environ["TIKTOK_ACCESS_TOKEN"]
    data = Path(path).read_bytes()
    if len(data) > 64 * 1024 * 1024:
        raise ValueError("Clip over 64 MB: needs chunked upload")
    r = requests.post(
        "https://open.tiktokapis.com/v2/post/publish/video/init/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
        json={"post_info": {"title": caption[:2200], "privacy_level": privacy},
              "source_info": {"source": "FILE_UPLOAD", "video_size": len(data),
                              "chunk_size": len(data), "total_chunk_count": 1}})
    r.raise_for_status()
    d = r.json()["data"]
    up = requests.put(d["upload_url"], data=data, headers={
        "Content-Type": "video/mp4",
        "Content-Range": f"bytes 0-{len(data) - 1}/{len(data)}"})
    up.raise_for_status()
    return f"TikTok publish_id {d['publish_id']}"


# ---------------- Instagram Reels (Graph API) ----------------
def upload_instagram_reel(video_url, caption, user_id=None, token=None):
    """Needs a Business/Creator account, IG_USER_ID, IG_ACCESS_TOKEN, and the video at a
    PUBLIC https URL (set PUBLIC_BASE_URL when running the web app, e.g. via a tunnel).
    Untested against the live API: check Meta's docs."""
    user_id = user_id or os.environ["IG_USER_ID"]
    token = token or os.environ["IG_ACCESS_TOKEN"]
    g = "https://graph.facebook.com/v21.0"
    r = requests.post(f"{g}/{user_id}/media", data={
        "media_type": "REELS", "video_url": video_url, "caption": caption[:2200],
        "access_token": token})
    r.raise_for_status()
    cid = r.json()["id"]
    for _ in range(60):
        st = requests.get(f"{g}/{cid}", params={"fields": "status_code", "access_token": token}).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError("Instagram failed to process the video")
        time.sleep(5)
    p = requests.post(f"{g}/{user_id}/media_publish", data={"creation_id": cid, "access_token": token})
    p.raise_for_status()
    return f"Instagram media {p.json()['id']}"
