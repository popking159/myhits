import re
from html import unescape
from urllib.parse import urljoin, urlsplit

from .config import clean_text
from .downloader import _PARSE_CACHE, fetch_url


def strip_tags(html):
    text = re.sub(r"<[^>]+>", " ", html or "")
    return clean_text(unescape(text))


def find_first(pattern, text, flags=0):
    match = re.search(pattern, text or "", flags)
    return match.group(1) if match else ""


def format_album_name(name):
    match = re.search(r"(\d{4})$", name)
    if match:
        year = match.group(1)
        return "%s (%s)" % (name[:-len(year)].rstrip(), year)
    return name


class BaseProvider:
    name = ""
    url = ""
    last_albums_url = ""
    last_songs_url = ""
    categories_url = ""

    def get_singers(self, url=None):
        target_url = url or self.url
        if target_url in _PARSE_CACHE["singers"]:
            return list(_PARSE_CACHE["singers"][target_url])
        html = fetch_url(target_url)
        items = []
        pattern = re.compile(
            r'<div[^>]+class="[^"]*country-singers[^"]*"[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            re.DOTALL | re.IGNORECASE
        )
        seen = set()
        for href, title_html in pattern.findall(html):
            name = re.sub(r"^اغاني\s*", "", strip_tags(title_html)).strip()
            full_url = urljoin(target_url, href)
            key = (name, full_url)
            if name and key not in seen:
                seen.add(key)
                items.append({"name": name, "url": full_url})
        _PARSE_CACHE["singers"][target_url] = list(items)
        return items

    def get_albums(self, singer_url):
        clean_url = singer_url.split('#')[0]
        if clean_url in _PARSE_CACHE["albums"]:
            return list(_PARSE_CACHE["albums"][clean_url])
        html = fetch_url(clean_url)
        block = find_first(
            r'<div[^>]+class="[^"]*singer-albums[^"]*"[^>]*>(.*?)</div>\s*</div>',
            html, re.DOTALL | re.IGNORECASE
        )

        items = [{"name": "Singel", "url": clean_url + "#singles"}]
        if block:
            pattern = re.compile(
                r'<li[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL | re.IGNORECASE)
            for href, title_html in pattern.findall(block):
                name = format_album_name(strip_tags(title_html))
                name = re.sub(r"^ألبوم\s*", "", name).strip()
                full_url = urljoin(clean_url, href)
                if name and "/song/" not in href and "/listen/" not in href:
                    items.append({"name": name, "url": full_url})

        _PARSE_CACHE["albums"][clean_url] = list(items)
        return items

    def get_last_albums(self, url=None):
        target_url = url or getattr(self, "last_albums_url", None) or self.url
        if target_url in _PARSE_CACHE["albums"]:
            return list(_PARSE_CACHE["albums"][target_url])
        html = fetch_url(target_url)
        items = []
        pattern = re.compile(
            r'<div[^>]+class="[^"]*country-singers[^"]*"[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
            re.DOTALL | re.IGNORECASE
        )
        seen = set()
        for href, title_html in pattern.findall(html):
            name = format_album_name(strip_tags(title_html))
            name = re.sub(r"^ألبوم\s*", "", name).strip()
            full_url = urljoin(target_url, href)
            if name and full_url not in seen and "cat" not in href and "singers" not in href and href != "#":
                seen.add(full_url)
                items.append({"name": name, "url": full_url})
        _PARSE_CACHE["albums"][target_url] = list(items)
        return items

    def get_last_songs(self, url=None):
        target_url = url or getattr(self, "last_songs_url", None) or self.url
        if target_url in _PARSE_CACHE["songs"]:
            return list(_PARSE_CACHE["songs"][target_url])
        html = fetch_url(target_url)
        items = []
        pattern = re.compile(
            r'<li[^>]+class="[^"]*col-md-6[^"]*"[^>]*>.*?<div[^>]+class="[^"]*pull-right[^"]*"[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?<div[^>]+class="[^"]*pull-left[^"]*"[^>]*>.*?<a[^>]+href="[^"]+"[^>]*>(.*?)</a>',
            re.DOTALL | re.IGNORECASE
        )
        seen = set()
        for song_href, song_title, singer_title in pattern.findall(html):
            song_name = strip_tags(song_title)
            singer_name = strip_tags(singer_title)
            full_name = "%s - %s" % (song_name, singer_name)
            full_url = urljoin(target_url, song_href)
            if song_name and full_url not in seen and song_href != "#":
                seen.add(full_url)
                items.append({"name": full_name, "url": full_url})
        _PARSE_CACHE["songs"][target_url] = list(items)
        return items

    def get_album_image(self, album_url):
        clean_url = album_url.split('#')[0]
        if album_url in _PARSE_CACHE["album_image"]:
            return _PARSE_CACHE["album_image"][album_url]
        html = fetch_url(clean_url)
        image = find_first(
            r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html, re.IGNORECASE)
        if not image:
            image = find_first(
                r'<meta[^>]+name="twitter:image"[^>]+content="([^"]+)"', html, re.IGNORECASE)
        image = urljoin(clean_url, image) if image else ""
        _PARSE_CACHE["album_image"][album_url] = image
        return image

    def get_songs(self, album_url):
        clean_url = album_url.split('#')[0]
        if album_url in _PARSE_CACHE["songs"]:
            return list(_PARSE_CACHE["songs"][album_url])

        html = fetch_url(clean_url)
        if "#singles" in album_url:
            block = find_first(
                r'<div[^>]+class="[^"]*singer-songs[^"]*"[^>]*>(.*?)</ul>', html, re.DOTALL | re.IGNORECASE)
        else:
            block = find_first(
                r'<div[^>]+class="[^"]*single-album[^"]*"[^>]*>.*?<h2>.*?اغاني البوم.*?</h2>(.*?)</ul>',
                html, re.DOTALL | re.IGNORECASE
            ) or find_first(
                r'<div[^>]+class="[^"]*single-album[^"]*"[^>]*>(.*?)</ul>',
                html, re.DOTALL | re.IGNORECASE
            )
        if not block:
            block = html

        items = []
        pattern = re.compile(
            r'<li[^>]*>.*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.DOTALL | re.IGNORECASE)
        for href, title_html in pattern.findall(block):
            name = strip_tags(title_html)
            full_url = urljoin(clean_url, href)
            if name and ("/song/" in href or "/listen/" in href):
                items.append({"name": name, "url": full_url})

        _PARSE_CACHE["songs"][album_url] = list(items)
        return items

    def get_song_stream_url(self, song_url):
        if song_url in _PARSE_CACHE["song_stream"]:
            return _PARSE_CACHE["song_stream"][song_url]
        html = fetch_url(song_url)
        stream = find_first(r'<audio[^>]+src="([^"]+)"', html, re.DOTALL | re.IGNORECASE)
        if not stream:
            stream = find_first(r'<source[^>]+src="([^"]+)"', html, re.DOTALL | re.IGNORECASE)
        stream = urljoin(song_url, stream) if stream else ""
        _PARSE_CACHE["song_stream"][song_url] = stream
        return stream

    def get_singer_image(self, singer_url):
        cache = _PARSE_CACHE["singer_image"]
        if singer_url in cache:
            return cache[singer_url]
        html = fetch_url(singer_url)
        image = find_first(
            r'<div[^>]+class="[^"]*artist-card[^"]*"[^>]*>.*?<img[^>]+src="([^"]+)"', html, re.DOTALL | re.IGNORECASE)
        if not image:
            image = find_first(
                r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html, re.IGNORECASE)
        if not image:
            image = find_first(
                r'<meta[^>]+name="twitter:image"[^>]+content="([^"]+)"', html, re.IGNORECASE)
        image = urljoin(singer_url, image) if image else ""
        cache[singer_url] = image
        return image

    def get_categories(self):
        cat_url = getattr(self, "categories_url", None) or self.url
        if "categories" not in _PARSE_CACHE:
            _PARSE_CACHE["categories"] = {}
        if cat_url in _PARSE_CACHE["categories"]:
            return list(_PARSE_CACHE["categories"][cat_url])
        html = fetch_url(cat_url)
        cats = []
        ul_match = re.search(r'<ul class="categoriesList">(.*?)</ul>', html, re.DOTALL)
        if ul_match:
            for m in re.finditer(r'<a href="([^"]+)">(.*?)</a>', ul_match.group(1)):
                name = clean_text(strip_tags(m.group(2)))
                c_url = urljoin(cat_url, m.group(1))
                if name:
                    cats.append({"name": name, "url": c_url})
        _PARSE_CACHE["categories"][cat_url] = list(cats)
        return cats


class AlbumatySite(BaseProvider):
    name = "Albumaty"
    url = "https://www.albumaty.com/cat/1.html"
    last_albums_url = "https://www.albumaty.com/lastalbums.html"
    last_songs_url = "https://www.albumaty.com/nowlastsongsnow.html"
    categories_url = "https://www.albumaty.com/n/"


class MrMazikaSite(BaseProvider):
    name = "MrMazika"
    url = "https://www.mrmazika.com/cat/1.html"
    last_albums_url = "https://www.mrmazika.com/lastalbums.html"
    last_songs_url = "https://www.mrmazika.com/lastsongs.html"
    categories_url = "https://www.mrmazika.com/"


def get_provider_by_name(name):
    for p in SITE_PROVIDERS:
        if p.name.lower() == (name or "").lower():
            return p
    return SITE_PROVIDERS[0] if SITE_PROVIDERS else None


def get_provider_for_url(url, default=None):
    if not url:
        return default or (SITE_PROVIDERS[0] if SITE_PROVIDERS else None)
    for p in SITE_PROVIDERS:
        if p.url:
            host = urlsplit(p.url).netloc
            if host and host in url:
                return p
    return default or (SITE_PROVIDERS[0] if SITE_PROVIDERS else None)


SITE_PROVIDERS = [AlbumatySite(), MrMazikaSite()]
