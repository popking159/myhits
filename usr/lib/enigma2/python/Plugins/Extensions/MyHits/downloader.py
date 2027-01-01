import hashlib
import json
import os
import random
import ssl
import subprocess
import time
from urllib.parse import quote, unquote, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .config import (
    CACHE_DIR,
    CACHE_TTL_DEFAULT,
    SOCKET_TIMEOUT,
    USER_AGENTS_FILE,
    config,
    ensure_storage_dirs,
    get_cover_art_dir,
    get_singers_dir,
)

_PAGE_CACHE = {}
_PARSE_CACHE = {
    "singers": {},
    "albums": {},
    "album_image": {},
    "songs": {},
    "song_stream": {},
    "singer_image": {},
    "image_file": {},
    "categories": {},
}


def safe_url(url):
    if not url:
        return ""
    url = url.strip()
    try:
        parts = urlsplit(url)
        path = quote(unquote(parts.path))
        query = quote(unquote(parts.query), safe='=&?%/:')
        fragment = quote(unquote(parts.fragment), safe='=&?%/:')
        return urlunsplit((parts.scheme, parts.netloc, path, query, fragment))
    except Exception:
        return url


class UserAgentManager:
    _cached_uas = []
    _last_mtime = 0

    @classmethod
    def get_user_agent(cls):
        try:
            if os.path.exists(USER_AGENTS_FILE):
                mtime = os.path.getmtime(USER_AGENTS_FILE)
                if mtime != cls._last_mtime or not cls._cached_uas:
                    with open(USER_AGENTS_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        if isinstance(data, list) and data:
                            cls._cached_uas = [str(x).strip()
                                               for x in data if str(x).strip()]
                            cls._last_mtime = mtime
        except Exception:
            pass

        if cls._cached_uas:
            return random.choice(cls._cached_uas)
        return "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"


def ensure_cache_dir():
    if not os.path.isdir(CACHE_DIR):
        try:
            os.makedirs(CACHE_DIR)
        except Exception:
            pass


def fetch_url(url, force=False):
    if not url:
        return ""
    url = safe_url(url)
    now = int(time.time())
    try:
        ttl = int(config.plugins.myhits.cache_ttl.value)
    except Exception:
        ttl = CACHE_TTL_DEFAULT

    if not force:
        cached = _PAGE_CACHE.get(url)
        if cached and (now - cached[0] < ttl):
            return cached[1]

    ensure_cache_dir()
    cache_key = hashlib.md5(url.encode("utf-8")).hexdigest() + ".cache"
    cache_path = os.path.join(CACHE_DIR, cache_key)

    if not force and os.path.exists(cache_path):
        try:
            mtime = int(os.path.getmtime(cache_path))
            if now - mtime < ttl:
                with open(cache_path, "r", encoding="utf-8") as handle:
                    data = handle.read()
                _PAGE_CACHE[url] = (now, data)
                return data
        except Exception:
            pass

    headers = {
        "User-Agent": UserAgentManager.get_user_agent(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Connection": "close",
    }
    req = Request(url, headers=headers)
    context = ssl.create_default_context()
    try:
        with urlopen(req, timeout=SOCKET_TIMEOUT, context=context) as response:
            data = response.read()
    except Exception:
        time.sleep(0.5)
        with urlopen(req, timeout=SOCKET_TIMEOUT, context=context) as response:
            data = response.read()

    try:
        html = data.decode("utf-8", "ignore")
    except Exception:
        html = data.decode("latin-1", "ignore")

    _PAGE_CACHE[url] = (now, html)
    try:
        with open(cache_path, "w", encoding="utf-8") as handle:
            handle.write(html)
    except Exception:
        pass
    return html


def download_binary(url):
    url = safe_url(url)
    headers = {
        "User-Agent": UserAgentManager.get_user_agent(),
        "Connection": "close",
    }
    req = Request(url, headers=headers)
    context = ssl.create_default_context()
    with urlopen(req, timeout=SOCKET_TIMEOUT, context=context) as response:
        return response.read()


def download_stream_to_file(stream_url, filepath, callback_progress=None, is_cancelled=lambda: False):
    stream_url = safe_url(stream_url)
    headers = {
        "User-Agent": UserAgentManager.get_user_agent(),
        "Connection": "close",
    }
    req = Request(stream_url, headers=headers)
    context = ssl.create_default_context()
    with urlopen(req, timeout=SOCKET_TIMEOUT, context=context) as response:
        try:
            total_bytes = int(response.headers.get(
                "Content-Length", "0") or "0")
        except Exception:
            total_bytes = 0

        downloaded = 0
        with open(filepath, "wb") as f:
            while not is_cancelled():
                chunk = response.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if callback_progress:
                    callback_progress(downloaded, total_bytes)

    if is_cancelled() and os.path.exists(filepath):
        try:
            os.remove(filepath)
        except Exception:
            pass
        return False
    return True


def getAudioBitrate(url):
    for param in ['stream=bit_rate', 'format=bit_rate']:
        try:
            cmd = [
                'ffprobe', '-v', 'error', '-select_streams', 'a:0',
                '-show_entries', param, '-of', 'default=noprint_wrappers=1:nokey=1', url
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, timeout=5)
            if res.returncode == 0:
                val = res.stdout.decode('utf-8').strip()
                if val and val != 'N/A':
                    return int(val) // 1000
        except Exception:
            pass
    return None


def _download_and_prepare_image(image_url, target_dir):
    if not image_url:
        return ""
    ensure_storage_dirs()
    key = hashlib.md5((image_url or "").encode("utf-8")).hexdigest()

    for ext in (".jpg", ".jpeg", ".png"):
        p = os.path.join(target_dir, key + ext)
        if os.path.exists(p):
            return p

    try:
        data = download_binary(image_url)
        ext = ".img"
        if data.startswith(b"\x89PNG"):
            ext = ".png"
        elif data.startswith(b"\xff\xd8"):
            ext = ".jpg"
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            ext = ".webp"

        raw_path = os.path.join(target_dir, key + ext)
        if not os.path.exists(raw_path):
            with open(raw_path, "wb") as f:
                f.write(data)

        final_path = raw_path
        if ext in (".webp", ".img"):
            jpg_path = os.path.join(target_dir, key + ".jpg")
            if not os.path.exists(jpg_path):
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", raw_path, jpg_path],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15
                    )
                except Exception:
                    pass
            if os.path.exists(jpg_path):
                final_path = jpg_path

        return final_path if os.path.exists(final_path) else ""
    except Exception:
        return ""


def get_local_singer_image_file(image_url):
    cache_key = "singer:" + (image_url or "")
    if not image_url:
        return ""
    if cache_key in _PARSE_CACHE["image_file"] and os.path.exists(_PARSE_CACHE["image_file"][cache_key]):
        return _PARSE_CACHE["image_file"][cache_key]

    path = _download_and_prepare_image(image_url, get_singers_dir())
    if path:
        _PARSE_CACHE["image_file"][cache_key] = path
    return path


def get_local_cover_art_file(image_url):
    cache_key = "cover:" + (image_url or "")
    if not image_url:
        return ""
    if cache_key in _PARSE_CACHE["image_file"] and os.path.exists(_PARSE_CACHE["image_file"][cache_key]):
        return _PARSE_CACHE["image_file"][cache_key]

    path = _download_and_prepare_image(image_url, get_cover_art_dir())
    if path:
        _PARSE_CACHE["image_file"][cache_key] = path
    return path


def clear_cache():
    _PAGE_CACHE.clear()
    for bucket in _PARSE_CACHE.values():
        bucket.clear()
    if os.path.isdir(CACHE_DIR):
        for name in os.listdir(CACHE_DIR):
            try:
                os.remove(os.path.join(CACHE_DIR, name))
            except Exception:
                pass


def generate_cd_frames(source_image, target_dir, num_frames=12, is_cancelled=lambda: False):
    """Generates a sequence of rotated PNGs for the CD animation."""
    if not os.path.exists(target_dir):
        try:
            os.makedirs(target_dir)
        except Exception:
            pass

    frames = []
    for i in range(num_frames):
        if is_cancelled():
            break  # Instantly abort ffmpeg processing if user closed the player

        frame_path = os.path.join(target_dir, "frame_%02d.png" % i)
        frames.append(frame_path)

        if not os.path.exists(frame_path):
            angle = (360 / num_frames) * i
            cmd = [
                "ffmpeg", "-y", "-i", source_image,
                "-vf", "scale=300:300,format=rgba,rotate=%f*PI/180:ow=300:oh=300:c=0x00000000" % angle,
                "-vframes", "1",
                frame_path
            ]
            try:
                subprocess.run(cmd, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=10)
            except Exception:
                pass

    if frames and not os.path.exists(frames[0]):
        return [source_image]

    return frames


def extract_local_cover(local_path):
    """ Extracts embedded ID3 cover art from local audio files using ffmpeg. """
    cache_key = "local_cover_" + \
        hashlib.md5(local_path.encode("utf-8")).hexdigest()
    cover_path = os.path.join(get_cover_art_dir(), cache_key + ".jpg")

    # Return immediately if we already extracted it previously
    if os.path.exists(cover_path) and os.path.getsize(cover_path) > 0:
        return cover_path

    try:
        # Pass 1: Try direct stream copy (fastest for standard embedded JPEGs)
        cmd = ["ffmpeg", "-y", "-i", local_path,
               "-an", "-vcodec", "copy", cover_path]
        subprocess.run(cmd, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=5)

        # Pass 2: If direct copy fails, force re-encoding to mjpeg
        if not os.path.exists(cover_path) or os.path.getsize(cover_path) == 0:
            cmd = ["ffmpeg", "-y", "-i", local_path,
                   "-an", "-c:v", "mjpeg", cover_path]
            subprocess.run(cmd, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5)

    except Exception:
        pass

    return cover_path if (os.path.exists(cover_path) and os.path.getsize(cover_path) > 0) else ""
