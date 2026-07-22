import os
import re
import uuid
import logging
import requests
from bs4 import BeautifulSoup
import yt_dlp

from config import DOWNLOAD_DIR

logger = logging.getLogger(__name__)


def _unique_path(ext: str) -> str:
    return os.path.join(DOWNLOAD_DIR, f"{uuid.uuid4().hex}.{ext}")


def download_youtube(url: str) -> dict:
    result = {"video": None, "audio": None, "title": None}

    video_path_template = _unique_path("mp4").replace(".mp4", "") + ".%(ext)s"

    format_options = [
        {"format": "bv*+ba/b"},
        {"format": "best"},
        {"format": "best", "extractor_args": {"youtube": {"player_client": ["android"]}}},
        {"format": "best", "extractor_args": {"youtube": {"player_client": ["ios"]}}},
        {"format": "worst"},
    ]
    last_error = None
    info = None

    for opt in format_options:
        ydl_opts_video = {
            "format": opt["format"],
            "outtmpl": video_path_template,
            "merge_output_format": "mp4",
            "quiet": True,
            "no_warnings": True,
        }
        if "extractor_args" in opt:
            ydl_opts_video["extractor_args"] = opt["extractor_args"]
        try:
            with yt_dlp.YoutubeDL(ydl_opts_video) as ydl:
                info = ydl.extract_info(url, download=True)
                result["title"] = info.get("title")
                final_path = ydl.prepare_filename(info)
                if not final_path.endswith(".mp4"):
                    final_path = os.path.splitext(final_path)[0] + ".mp4"
                if os.path.exists(final_path):
                    result["video"] = final_path
                    break
        except yt_dlp.utils.DownloadError as e:
            last_error = e
            continue

    if not result["video"] and last_error:
        raise last_error

    audio_path_template = _unique_path("mp3").replace(".mp3", "") + ".%(ext)s"
    ydl_opts_audio = {
        "format": "bestaudio/best",
        "outtmpl": audio_path_template,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
        "quiet": True,
        "no_warnings": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts_audio) as ydl:
        info = ydl.extract_info(url, download=True)
        base = ydl.prepare_filename(info)
        mp3_path = os.path.splitext(base)[0] + ".mp3"
        if os.path.exists(mp3_path):
            result["audio"] = mp3_path

    return result


def download_tiktok(url: str) -> dict:
    result = {"video": None, "title": None}
    out_template = _unique_path("mp4").replace(".mp4", "") + ".%(ext)s"

    ydl_opts = {
        "format": "best",
        "outtmpl": out_template,
        "quiet": True,
        "no_warnings": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        result["title"] = info.get("title")
        final_path = ydl.prepare_filename(info)
        if os.path.exists(final_path):
            result["video"] = final_path

    return result


def _load_cookies_dict(cookies_file: str) -> dict:
    cookies = {}
    try:
        with open(cookies_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split("\t")
                if len(parts) >= 7:
                    name = parts[5]
                    value = parts[6]
                    cookies[name] = value
    except Exception as e:
        logger.warning(f"Cookie faylni o'qishda xato: {e}")
    return cookies


def _download_instagram_image_fallback(url: str, cookies_file: str | None = None) -> dict:
    result = {"files": [], "title": None}

    match = re.search(r"instagram\.com/(?:p|reel)/([A-Za-z0-9_-]+)", url)
    if not match:
        return result

    shortcode = match.group(1)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        )
    }

    cookies = {}
    if cookies_file and os.path.exists(cookies_file):
        cookies = _load_cookies_dict(cookies_file)

    image_url = None
    title_text = None

    try:
        resp = requests.get(url, headers=headers, cookies=cookies, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            image_url = og_image["content"]
        og_title = soup.find("meta", property="og:title")
        if og_title:
            title_text = og_title.get("content")
    except requests.exceptions.RequestException:
        pass

    if not image_url:
        embed_url = f"https://www.instagram.com/p/{shortcode}/embed/captioned/"
        try:
            resp = requests.get(embed_url, headers=headers, cookies=cookies, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            img_tag = soup.find("img", class_="EmbeddedMediaImage")
            if img_tag and img_tag.get("src"):
                image_url = img_tag["src"]
            else:
                og_image = soup.find("meta", property="og:image")
                if og_image and og_image.get("content"):
                    image_url = og_image["content"]

            caption_tag = soup.find(class_="Caption")
            if caption_tag:
                title_text = caption_tag.get_text(strip=True)[:200]
        except requests.exceptions.RequestException:
            pass

    if not image_url:
        return result

    img_resp = requests.get(image_url, headers=headers, cookies=cookies, timeout=15)
    img_resp.raise_for_status()

    path = _unique_path("jpg")
    with open(path, "wb") as f:
        f.write(img_resp.content)

    result["files"].append(path)
    result["title"] = title_text

    return result


def download_instagram(url: str, cookies_file: str | None = None) -> dict:
    result = {"files": [], "title": None}
    out_template = _unique_path("mp4").replace(".mp4", "") + ".%(ext)s"

    ydl_opts = {
        "format": "best",
        "outtmpl": out_template,
        "quiet": True,
        "no_warnings": True,
    }
    if cookies_file and os.path.exists(cookies_file):
        ydl_opts["cookiefile"] = cookies_file

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            result["title"] = info.get("title")

            if "entries" in info and info["entries"]:
                for entry in info["entries"]:
                    path = ydl.prepare_filename(entry)
                    if os.path.exists(path):
                        result["files"].append(path)
            else:
                path = ydl.prepare_filename(info)
                if os.path.exists(path):
                    result["files"].append(path)

    except yt_dlp.utils.DownloadError:
        fallback_result = _download_instagram_image_fallback(url, cookies_file=cookies_file)
        if fallback_result["files"]:
            return fallback_result
        raise

    return result


def download_pinterest(url: str) -> dict:
    result = {"image": None}

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    og_image = soup.find("meta", property="og:image")

    if not og_image or not og_image.get("content"):
        return result

    image_url = og_image["content"]

    img_resp = None
    last_error = None
    for attempt in range(3):
        try:
            img_resp = requests.get(image_url, headers=headers, timeout=30)
            img_resp.raise_for_status()
            break
        except requests.exceptions.RequestException as e:
            last_error = e
            img_resp = None
            continue

    if img_resp is None:
        raise last_error

    path = _unique_path("jpg")
    with open(path, "wb") as f:
        f.write(img_resp.content)

    result["image"] = path
    return result


def cleanup_files(*paths: str):
    for p in paths:
        try:
            if p and os.path.exists(p):
                os.remove(p)
        except Exception as e:
            logger.warning(f"Faylni o'chirishda xato: {p} - {e}")
