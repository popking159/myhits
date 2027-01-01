import json
import os
import re

from Components.config import ConfigSelection, ConfigSubsection, ConfigText, config

SOCKET_TIMEOUT = 20
BOUQUETS_TV_FILE = "/etc/enigma2/bouquets.tv"
ENIGMA2_DIR = "/etc/enigma2"
CACHE_DIR = "/tmp/myhits_cache"
CACHE_TTL_DEFAULT = 12 * 60 * 60

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(PLUGIN_DIR, "img")
FONT_DIR = os.path.join(PLUGIN_DIR, "font")
USER_AGENTS_FILE = os.path.join(PLUGIN_DIR, "user_agents.json")

if not hasattr(config.plugins, "myhits"):
    config.plugins.myhits = ConfigSubsection()

config.plugins.myhits.player = ConfigSelection(
    default="5002", choices=[("5002", "5002 (FFmpeg / ServiceApp)")]
)
config.plugins.myhits.cache_ttl = ConfigSelection(
    default="43200",
    choices=[("3600", "1 hour"), ("21600", "6 hours"),
             ("43200", "12 hours"), ("86400", "24 hours")]
)
config.plugins.myhits.storage_path = ConfigText(
    default="/tmp/MyHits", fixed_size=False)
config.plugins.myhits.fetch_links = ConfigSelection(
    default="off", choices=[("on", "ON"), ("off", "OFF")])
config.plugins.myhits.cd_speed = ConfigSelection(
    default="150",
    choices=[
        ("50", "Very Fast (50ms)"),
        ("100", "Fast (100ms)"),
        ("150", "Normal (150ms)"),
        ("300", "Slow (300ms)"),
        ("500", "Very Slow (500ms)"),
        ("1000", "Extremely Slow (1s)")
    ]
)

config.plugins.myhits.local_folder = ConfigText(
    default="/media/hdd", fixed_size=False)
config.plugins.myhits.font = ConfigSelection(
    default="Almarai",
    choices=[
        ("Almarai", "Almarai"),
        ("NeoSans", "Neo Sans Arabic"),
        ("JfFlat", "JF Flat")
    ]
)


def detect_external_storage():
    current = config.plugins.myhits.storage_path.value
    if not current or current.startswith("/tmp") or not os.path.isdir(os.path.dirname(current)):
        detected_path = "/tmp/MyHits"
        for dev in ["hdd", "usb", "mmc"]:
            mount_point = "/media/%s" % dev
            if os.path.isdir(mount_point) and os.access(mount_point, os.W_OK):
                detected_path = os.path.join(mount_point, "MyHits")
                break
        if config.plugins.myhits.storage_path.value != detected_path:
            config.plugins.myhits.storage_path.value = detected_path
            try:
                config.plugins.myhits.storage_path.save()
            except Exception:
                pass


def ensure_storage_dirs():
    detect_external_storage()
    root = config.plugins.myhits.storage_path.value
    paths = [root, os.path.join(root, "singers"),
             os.path.join(root, "cover_art")]
    for p in paths:
        try:
            if not os.path.isdir(p):
                os.makedirs(p)
        except Exception:
            pass
    return root


def get_singers_dir():
    return os.path.join(ensure_storage_dirs(), "singers")


def get_cover_art_dir():
    return os.path.join(ensure_storage_dirs(), "cover_art")


def clean_text(text):
    return " ".join((text or "").replace("\xa0", " ").split()).strip()


def sanitize_filename(txt):
    txt = re.sub(r'[\\/*?:"<>|\s]+', '_', txt)
    return re.sub(r'_+', '_', txt).strip('_').lower()


def get_favorites_file():
    return os.path.join(ensure_storage_dirs(), "favorites.json")


def load_favorites():
    filepath = get_favorites_file()
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"singers": [], "albums": [], "songs": []}


def save_favorites(favs):
    filepath = get_favorites_file()
    try:
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(favs, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def toggle_favorite(item_type, item):
    favs = load_favorites()
    lst = favs.get(item_type, [])
    url = item.get("url")

    existing = [x for x in lst if x.get("url") == url]
    if existing:
        lst = [x for x in lst if x.get("url") != url]
        added = False
    else:
        lst.append(item)
        added = True

    favs[item_type] = lst
    save_favorites(favs)
    return added


def is_favorite(item_type, item):
    favs = load_favorites()
    url = item.get("url")
    for x in favs.get(item_type, []):
        if x.get("url") == url:
            return True
    return False


def update_fetched_songs_records(singer, album, songs, album_image_url="", singer_image_url=""):
    target_dir = ensure_storage_dirs()
    filepath = os.path.join(target_dir, "fetched_songs.txt")
    entries = []
    existing_map = {}

    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split("|||")

                    a_img, sing_img = "", ""
                    if len(parts) == 7:
                        s_name, song_name, url, a_url, sing_url, a_img, sing_img = parts
                    elif len(parts) == 5:
                        s_name, song_name, url, a_url, sing_url = parts
                    else:
                        old_parts = line.split(":", 2)
                        if len(old_parts) == 3:
                            s_name, song_name, url = old_parts[0].strip(
                            ), old_parts[1].strip(), old_parts[2].strip()
                            a_url, sing_url = "", ""
                        else:
                            continue

                    s_name, song_name = clean_text(
                        s_name), clean_text(song_name)
                    key = (s_name.lower(), song_name.lower())
                    existing_map[key] = len(entries)
                    entries.append({
                        "singer": s_name, "song": song_name, "url": url,
                        "album_url": a_url, "singer_url": sing_url,
                        "album_image_url": a_img, "singer_image_url": sing_img
                    })
        except Exception:
            pass

    s_name = clean_text(singer.get("name", "Unknown")).replace("|||", "-")
    singer_url, album_url = singer.get("url", ""), album.get("url", "")

    updated_count = 0
    for s in songs:
        song_name = clean_text(s.get("name", "Unknown")).replace("|||", "-")
        song_url = s.get("url", "")
        if not song_url:
            continue

        key = (s_name.lower(), song_name.lower())
        item = {
            "singer": s_name, "song": song_name, "url": song_url,
            "album_url": album_url, "singer_url": singer_url,
            "album_image_url": album_image_url, "singer_image_url": singer_image_url
        }

        if key in existing_map:
            idx = existing_map[key]
            if not album_image_url and entries[idx].get("album_image_url"):
                item["album_image_url"] = entries[idx]["album_image_url"]
            if not singer_image_url and entries[idx].get("singer_image_url"):
                item["singer_image_url"] = entries[idx]["singer_image_url"]
            entries[idx] = item
        else:
            existing_map[key] = len(entries)
            entries.append(item)
        updated_count += 1

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            for item in entries:
                f.write("%s|||%s|||%s|||%s|||%s|||%s|||%s\n" % (
                    item["singer"], item["song"], item["url"],
                    item["album_url"], item["singer_url"],
                    item["album_image_url"], item["singer_image_url"]
                ))
        return updated_count
    except Exception:
        return 0
