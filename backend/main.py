import urllib.parse
import urllib.request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import yt_dlp

app = FastAPI(title="Video Downloader API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class VideoRequest(BaseModel):
    url: str


@app.post("/api/extract")
def extract_video(req: VideoRequest):
    url = req.url.strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="الرابط غير صالح.")

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"تعذر استخراج الفيديو: {str(e)}")

    formats = []
    for f in info.get("formats", []):
        f_url = f.get("url")
        vcodec = f.get("vcodec")
        acodec = f.get("acodec")
        if not f_url or vcodec == "none":
            continue
        ext = f.get("ext", "mp4")
        height = f.get("height")
        quality = f"{height}p" if height else (f.get("format_note") or ext)
        has_audio = acodec != "none"
        formats.append({
            "quality": quality,
            "ext": ext,
            "has_audio": has_audio,
            "url": f_url,
        })

    formats.sort(
        key=lambda x: (
            x["has_audio"],
            int(x["quality"].replace("p", "")) if x["quality"].endswith("p") else 0,
        ),
        reverse=True,
    )

    return {
        "title": info.get("title") or "فيديو جاهز",
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "formats": formats[:8],
    }


@app.get("/api/download")
def download_video(url: str, title: str = "video", ext: str = "mp4"):
    decoded_url = urllib.parse.unquote(url)
    if not decoded_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="رابط التحميل غير صالح.")

    safe_name = "".join(c for c in title if c.isalnum() or c in (" ", "-", "_")).strip() or "video"
    filename = f"{safe_name}.{ext}"

    req = urllib.request.Request(
        decoded_url,
        headers={
            "User-Agent": "Mozilla/5.0",
        },
    )

    try:
        upstream = urllib.request.urlopen(req, timeout=60)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"تعذر تنزيل الملف: {str(e)}")

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
    }
    return StreamingResponse(upstream, media_type="application/octet-stream", headers=headers)