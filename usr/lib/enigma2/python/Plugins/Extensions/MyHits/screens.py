import hashlib
import math
import os
import random
import re  # <-- Add this
import threading

from Components.ActionMap import ActionMap
from Components.config import getConfigListEntry
from Components.ConfigList import ConfigListScreen
from Components.Label import Label
from Components.MenuList import MenuList
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen

from .bouquets import add_service_to_singer_bouquet, build_stream_reference
from .config import (
    IMG_DIR,
    clean_text,
    config,
    detect_external_storage,
    ensure_storage_dirs,
    is_favorite,
    load_favorites,
    sanitize_filename,
    toggle_favorite,
    update_fetched_songs_records,
)
from .downloader import (
    clear_cache,
    download_stream_to_file,
    fetch_url,  # <-- Add this
    generate_cd_frames,
    get_cover_art_dir,
    get_local_cover_art_file,
    get_local_singer_image_file,
    getAudioBitrate,
    extract_local_cover,
)
from .plugin import PLUGIN_NAME, PLUGIN_VERSION
from .provider import SITE_PROVIDERS, get_provider_for_url
from .skins import (
    RES_SUFFIX,
    SKIN_ALBUM_SCREEN,
    SKIN_BROWSER,
    SKIN_DOWNLOAD_MANAGER,
    SKIN_FOLDER_SELECT,
    SKIN_PLAYER,
    SKIN_SETTINGS,
    SKIN_SONG_SCREEN,
    SKIN_SONG_SELECTION,
    get_selected_font,
    scale_int,
    scale_skin,
)
from .update import PluginUpdater

# --- Pre-define optional imports to satisfy Linters ---
VirtualKeyBoard = None
try:
    from Screens.VirtualKeyBoard import VirtualKeyBoard
except Exception:
    pass

ChoiceBox = None
try:
    from Screens.ChoiceBox import ChoiceBox
except Exception:
    pass

MultiContentEntryText = None
MultiContentEntryPixmapAlphaTest = None
try:
    from Components.MultiContent import (
        MultiContentEntryPixmapAlphaTest,
        MultiContentEntryText,
    )
except Exception:
    pass

Pixmap = None
try:
    from Components.Pixmap import Pixmap
except Exception:
    pass

ProgressBar = None
try:
    from Components.ProgressBar import ProgressBar
except Exception:
    pass

FileList = None
StaticText = None
try:
    from Components.FileList import FileList
    from Components.Sources.StaticText import StaticText
except Exception:
    pass

ServiceEventTracker = None
try:
    from Components.ServiceEventTracker import ServiceEventTracker
except Exception:
    pass

iPlayableService = None
eTimer = None
gFont = None
loadJPG = None
loadPNG = None
eListboxPythonMultiContent = None
RT_HALIGN_LEFT = 0
RT_HALIGN_RIGHT = 2
RT_VALIGN_CENTER = 0
RT_HALIGN_CENTER = 1
RT_WRAP = 0
try:
    from enigma import (  # type: ignore
        RT_HALIGN_LEFT,
        RT_HALIGN_RIGHT,
        RT_VALIGN_CENTER,
        RT_WRAP,
        eListboxPythonMultiContent,
        ePoint,
        eSize,
        eTimer,
        gFont,
        iPlayableService,
        loadJPG,
        loadPNG,
    )
except Exception:
    pass


def set_pixmap_from_file_cached(pixmap_widget, path, cache_dict):
    if pixmap_widget is None or not path or not os.path.exists(path):
        return False
    try:
        if path in cache_dict:
            ptr = cache_dict[path]
        else:
            pixmap_widget.instance.setScale(1)
            ptr = loadPNG(path) if path.lower().endswith(
                ".png") else loadJPG(path)
            if ptr is not None:
                cache_dict[path] = ptr

        if ptr is not None:
            pixmap_widget.instance.setPixmap(ptr)
            pixmap_widget.show()
            return True
    except Exception:
        pass
    return False


def set_pixmap_from_file(pixmap_widget, path):
    if pixmap_widget is None or not path or not os.path.exists(path):
        return False
    try:
        pixmap_widget.instance.setScale(1)
        ptr = loadPNG(path) if path.lower().endswith(".png") else loadJPG(path)
        if ptr is not None:
            pixmap_widget.instance.setPixmap(ptr)
            pixmap_widget.show()
            return True
    except Exception:
        pass
    return False


def clear_pixmap(pixmap_widget):
    try:
        if pixmap_widget is not None:
            pixmap_widget.hide()
    except Exception:
        pass


# =========================================================================
# PLAYER SCREEN
# =========================================================================


class MyhitsPlayerScreen(Screen):
    def __init__(self, session, provider, singer, album, queue, start_index=0):
        self.skin = scale_skin(SKIN_PLAYER)
        Screen.__init__(self, session)
        self.provider = provider
        self.singer = singer
        self.album = album
        self.queue = queue or []
        self.current_index = max(
            0, min(start_index, len(self.queue) - 1)) if self.queue else 0
        self.old_service = None
        self.user_stopped = False
        self.is_closed = False

        self.timer = None
        self.next_timer = None
        self.active_caching = None
        self._bitrate_value = None

        self.cd_timer = None
        self.cd_frames = []
        self.cd_frame_index = 0
        self.cd_pixmap_cache = {}
        self.is_playing = False
        self.is_paused = False

        self.eq_timer = None
        self.eq_phase = 0.0

        self.repeat_mode = 0

        self["title_label"] = Label("")
        self["artist_label"] = Label("")
        self["status"] = Label("Starting playback...")
        self["position_label"] = Label("Position: 00:00")
        self["duration_label"] = Label("Duration: --:--")
        self["bitrate_label"] = Label("Bitrate: -- kb/s")

        self["key_red"] = Label("Stop")
        self["key_green"] = Label("Play/Pause")
        self["key_yellow"] = Label("Next")
        self["key_blue"] = Label("Repeat")

        self["repeat_label"] = Label("Repeat: Off")
        self["hint_label"] = Label(
            "Keys: Left/Right=Prev/Next, OK=Pause, Menu=Queue")

        self["cd_art"] = Pixmap() if Pixmap is not None else Label("")
        clear_pixmap(self["cd_art"])

        for i in range(20):
            self["eq_bar_%d" % i] = Label("")

        if ProgressBar is not None:
            self["progress"] = ProgressBar()
            self["progress"].setRange((0, 1000))
            self["progress"].setValue(0)
        else:
            self["progress"] = Label("")

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "MediaPlayerActions",
                "DirectionActions", "SetupActions"],
            {
                "cancel": self.keyStop, "red": self.keyStop, "stop": self.keyStop,
                "green": self.keyPauseResume, "yellow": self.keyNext, "blue": self.keyRepeat,
                "right": self.keyNext, "left": self.keyPrev,
                "ok": self.keyPauseResume, "play": self.keyPlay, "pause": self.keyPause,
                "menu": self.keyQueue,
            }, -1
        )

        self.onFirstExecBegin.append(self.startPlayback)
        self.onClose.append(self._onClose)

        if ServiceEventTracker is not None and iPlayableService is not None:
            self.__event_tracker = ServiceEventTracker(
                screen=self,
                eventmap={
                    iPlayableService.evStart: self.evStart,
                    iPlayableService.evEOF: self.evEOF,
                    iPlayableService.evStopped: self.evStopped,
                },
            )

        if eTimer is not None:
            self.timer = eTimer()
            self.cd_timer = eTimer()
            self.eq_timer = eTimer()
            try:
                self.timer.timeout.connect(self.updateProgress)
                self.cd_timer.timeout.connect(self.animateCD)
                self.eq_timer.timeout.connect(self.animateEQ)
            except Exception:
                self.timer.callback.append(self.updateProgress)
                self.cd_timer.callback.append(self.animateCD)
                self.eq_timer.callback.append(self.animateEQ)

    def startPlayback(self):
        if not self.queue:
            self.session.open(MessageBox, "Queue is empty.",
                              MessageBox.TYPE_ERROR)
            self.close()
            return
        try:
            self.old_service = self.session.nav.getCurrentlyPlayingServiceReference()
        except Exception:
            self.old_service = None
        self.playCurrentSong()

    def _current_song(self):
        if 0 <= self.current_index < len(self.queue):
            return self.queue[self.current_index]
        return None

    def _fmt_time(self, ms_val):
        if ms_val is None or ms_val < 0:
            return "--:--"
        secs = int(ms_val / 90000) if ms_val > 10000 else int(ms_val)
        return "%02d:%02d" % (secs // 60, secs % 60)

    def playCurrentSong(self):
        song = self._current_song()
        if not song:
            self.session.open(MessageBox, "No song selected.",
                              MessageBox.TYPE_ERROR)
            self.close()
            return

        try:
            self.is_playing = False
            self.is_paused = False
            self._stopEQ()

            self.cd_frames = []
            self.cd_pixmap_cache.clear()
            clear_pixmap(self["cd_art"])

            if song.get("is_local"):
                stream_url = song.get("url")
            else:
                stream_url = song.get("stream_url") or (self.provider.get_song_stream_url(
                    song.get("url", "")) if self.provider else "")
            song["stream_url"] = stream_url
            if not stream_url:
                self.session.open(
                    MessageBox, "No playable stream found.", MessageBox.TYPE_ERROR)
                return

            song_singer = song.get("singer", self.singer)
            song_album = song.get("album", self.album)

            self["title_label"].setText(song.get("name", "Song"))
            self["artist_label"].setText(
                "%s / %s" % (song_singer.get("name", ""), song_album.get("name", "")))
            self["status"].setText("Loading %d/%d" %
                                   (self.current_index + 1, len(self.queue)))
            self["position_label"].setText("Position: 00:00")
            self["duration_label"].setText("Duration: --:--")

            storage_root = ensure_storage_dirs()
            s_name = sanitize_filename(clean_text(
                song_singer.get("name", "unknown")))
            a_name = sanitize_filename(clean_text(
                song_album.get("name", "unknown")))
            m_name = sanitize_filename(clean_text(song.get("name", "unknown")))
            filename = "%s_%s_%s.mp3" % (s_name, a_name, m_name)
            if len(filename) > 200:
                base, ext = os.path.splitext(filename)
                filename = base[:196] + ext

            cache_filepath = os.path.join(storage_root, filename)
            play_url = stream_url

            if os.path.exists(cache_filepath) and os.path.getsize(cache_filepath) > 0:
                play_url = cache_filepath
                self["bitrate_label"].setText("Bitrate: Local")
                self._bitrate_value = None
            else:
                self["bitrate_label"].setText("Bitrate: probing...")
                self._bitrate_value = None
                threading.Thread(target=self._probeBitrateWorker, args=(
                    stream_url,), daemon=True).start()
                threading.Thread(target=self._cache_song_worker, args=(
                    stream_url, cache_filepath), daemon=True).start()

            threading.Thread(target=self._prepare_cd_art_worker,
                             args=(song_album,), daemon=True).start()

            if ProgressBar is not None:
                self["progress"].setValue(0)

            ref = build_stream_reference(song.get("name", "Song"), play_url)
            self.session.nav.playService(ref)

            if self.timer is not None:
                try:
                    self.timer.start(1000)
                except Exception:
                    self.timer.start(1000, False)

        except Exception as err:
            self.session.open(MessageBox, "Playback failed:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def _cache_song_worker(self, stream_url, filepath):
        try:
            self.active_caching = stream_url
            part_path = filepath + ".part"
            success = download_stream_to_file(
                stream_url, part_path,
                is_cancelled=lambda: self.is_closed or self.active_caching != stream_url
            )
            if success and os.path.exists(part_path):
                os.rename(part_path, filepath)
        except Exception:
            pass

    def _prepare_cd_art_worker(self, album_dict):
        try:
            base_img = None
            song = self._current_song()
            is_local = song.get("is_local", False) if song else False

            # Extract Local ID3 Cover Art
            if is_local:
                extracted = extract_local_cover(song["url"])
                if extracted and os.path.exists(extracted):
                    base_img = extracted

            # If not local or no embedded cover found, fallback to online/standard art
            if not base_img:
                image_url = album_dict.get("image_url", "").strip()
                album_url = album_dict.get("url", "").strip()

                if not image_url and album_url and self.provider:
                    image_url = self.provider.get_album_image(album_url)

                if image_url:
                    base_img = get_local_cover_art_file(image_url.strip())

            if not base_img or not os.path.exists(base_img):
                from .skins import RES_SUFFIX
                base_img = os.path.join(IMG_DIR, "cd%s.png" % RES_SUFFIX)

            if not os.path.exists(base_img) or self.is_closed:
                return

            # Generate rotating frames
            cache_key = hashlib.md5((song.get("url", "") if is_local else (
                image_url or album_url or "default_cd")).encode()).hexdigest()
            cache_folder = "cd_frames_" + cache_key
            frames_dir = os.path.join(get_cover_art_dir(), cache_folder)

            frames = generate_cd_frames(
                base_img, frames_dir, num_frames=12, is_cancelled=lambda: self.is_closed)

            if not self.is_closed:
                self.cd_frames = frames
                self.cd_frame_index = 0
        except Exception:
            pass

    def animateCD(self):
        if self.is_closed or not self.cd_frames or self["cd_art"].instance is None:
            return
        if self.is_playing and len(self.cd_frames) > 1:
            self.cd_frame_index = (
                self.cd_frame_index + 1) % len(self.cd_frames)
        frame_to_show = self.cd_frames[self.cd_frame_index]
        set_pixmap_from_file_cached(
            self["cd_art"], frame_to_show, self.cd_pixmap_cache)

    def animateEQ(self):
        if self.is_closed or not self.is_playing:
            return
        self.eq_phase += 0.4
        for i in range(20):
            bar = self["eq_bar_%d" % i]
            if bar.instance:
                wave = math.sin(self.eq_phase + (i * 0.5)) * 0.5 + 0.5
                noise = random.uniform(0.2, 1.0)
                envelope = math.sin(math.pi * i / 19.0)
                height = int(350 * wave * noise * envelope) + 10
                bar.instance.resize(eSize(scale_int(30), scale_int(height)))
                bar.instance.move(
                    ePoint(scale_int(140 + i * 50), scale_int(550 - height)))

    def _stopEQ(self):
        if self.is_closed:
            return
        if self.eq_timer is not None:
            try:
                self.eq_timer.stop()
            except Exception:
                pass
        for i in range(20):
            bar = self["eq_bar_%d" % i]
            if bar.instance:
                bar.instance.resize(eSize(scale_int(30), scale_int(10)))
                bar.instance.move(
                    ePoint(scale_int(140 + i * 50), scale_int(540)))

    def _probeBitrateWorker(self, stream_url):
        self._bitrate_value = getAudioBitrate(stream_url)

    def updateProgress(self):
        if self.is_closed:
            return
        service = self.session.nav.getCurrentService()
        if not service:
            return

        pos_text, len_text = "--:--", "--:--"
        pct = 0
        try:
            seek = service.seek()
            if seek:
                pos = seek.getPlayPosition()
                length = seek.getLength()
                pos_val = pos[1] if (pos and len(
                    pos) > 1 and pos[0] == 0) else -1
                len_val = length[1] if (length and len(
                    length) > 1 and length[0] == 0) else -1
                pos_text = self._fmt_time(pos_val)
                len_text = self._fmt_time(len_val)
                if pos_val >= 0 and len_val > 0:
                    pct = int((float(pos_val) / float(len_val)) * 1000.0)
        except Exception:
            pass

        if self._bitrate_value is not None:
            self["bitrate_label"].setText(
                "%d kb/s" % int(self._bitrate_value) if self._bitrate_value > 0 else "-- kb/s")

        self["position_label"].setText("Position: %s" % pos_text)
        self["duration_label"].setText("Duration: %s" % len_text)

        if ProgressBar is not None:
            try:
                self["progress"].setValue(max(0, min(1000, pct)))
            except Exception:
                pass

    def evStart(self):
        self.is_playing = True
        self.is_paused = False
        self["status"].setText("Playing %d/%d" %
                               (self.current_index + 1, len(self.queue)))
        if self.cd_timer is not None:
            try:
                speed = int(config.plugins.myhits.cd_speed.value)
            except Exception:
                speed = 150
            try:
                self.cd_timer.start(speed, False)
            except Exception:
                pass

        if self.eq_timer is not None:
            try:
                self.eq_timer.start(100, False)
            except Exception:
                pass

    def evEOF(self):
        self.is_playing = False
        self.is_paused = False
        self._stopEQ()

        try:
            self.session.nav.stopService()
        except Exception:
            pass

        if eTimer is not None:
            self.next_timer = eTimer()
            try:
                self.next_timer.timeout.connect(self._onNextTimer)
            except Exception:
                self.next_timer.callback.append(self._onNextTimer)
            self.next_timer.start(500, True)
        else:
            self._onNextTimer()

    def _onNextTimer(self):
        if self.is_closed:
            return
        if self.repeat_mode == 1:
            self.playCurrentSong()
        elif self.current_index + 1 < len(self.queue):
            self.current_index += 1
            self.playCurrentSong()
        elif self.repeat_mode == 2:
            self.current_index = 0
            self.playCurrentSong()
        else:
            self["status"].setText("Finished")

    def evStopped(self):
        self.is_playing = False
        self._stopEQ()
        self["status"].setText("Stopped")

    def keyRepeat(self):
        self.repeat_mode = (self.repeat_mode + 1) % 3
        modes = ["Repeat: Off", "Repeat: Song", "Repeat: Album"]
        self["repeat_label"].setText(modes[self.repeat_mode])

    def keyPauseResume(self):
        if not self.queue or self.is_closed:
            return
        if self["status"].getText() == "Finished":
            self.current_index = 0
            self.playCurrentSong()
            return

        service = self.session.nav.getCurrentService()
        if not service:
            return
        pauseable = service.pause()
        if not pauseable:
            return

        if self.is_paused:
            pauseable.unpause()
            self.is_paused = False
            self.is_playing = True
            self["status"].setText("Playing %d/%d" %
                                   (self.current_index + 1, len(self.queue)))
            if self.cd_timer is not None:
                try:
                    speed = int(config.plugins.myhits.cd_speed.value)
                except Exception:
                    speed = 150
                try:
                    self.cd_timer.start(speed, False)
                except Exception:
                    pass
            if self.eq_timer is not None:
                try:
                    self.eq_timer.start(100, False)
                except Exception:
                    pass
        else:
            pauseable.pause()
            self.is_paused = True
            self.is_playing = False
            self["status"].setText("Paused")
            self._stopEQ()
            if self.cd_timer is not None:
                try:
                    self.cd_timer.stop()
                except Exception:
                    pass

    def keyPlay(self):
        if self.is_paused:
            self.keyPauseResume()

    def keyPause(self):
        if not self.is_paused:
            self.keyPauseResume()

    def keyInfo(self):
        self["status"].setText("Playing via Enigma2 ServiceApp")

    def keyQueue(self):
        song = self._current_song()
        cur_name = song.get("name", "Song") if song else "-"
        self["status"].setText("Queue %d/%d: %s" %
                               (self.current_index + 1, len(self.queue), cur_name))

    def keyNext(self):
        if self.current_index + 1 < len(self.queue):
            self.current_index += 1
            self.playCurrentSong()
        elif self.repeat_mode == 2:
            self.current_index = 0
            self.playCurrentSong()
        else:
            self["status"].setText("End of queue")

    def keyPrev(self):
        if self.current_index > 0:
            self.current_index -= 1
            self.playCurrentSong()
        elif self.repeat_mode == 2:
            self.current_index = len(self.queue) - 1
            self.playCurrentSong()
        else:
            self["status"].setText("Start of queue")

    def _restoreOldService(self):
        if self.old_service is not None:
            try:
                self.session.nav.playService(self.old_service)
            except Exception:
                pass

    def keyStop(self):
        self.user_stopped = True
        self.is_playing = False
        self.is_closed = True
        self.active_caching = None

        for t in [self.timer, self.cd_timer, self.eq_timer, self.next_timer]:
            if t is not None:
                try:
                    t.stop()
                except Exception:
                    pass

        self.cd_pixmap_cache.clear()

        try:
            self.session.nav.stopService()
        except Exception:
            pass
        self._restoreOldService()
        self.close()

    def _onClose(self):
        self.is_playing = False
        self.is_closed = True
        self.active_caching = None

        for t in [self.timer, self.cd_timer, self.eq_timer, self.next_timer]:
            if t is not None:
                try:
                    t.stop()
                except Exception:
                    pass

        self.cd_pixmap_cache.clear()
        if not self.user_stopped:
            self._restoreOldService()


# =========================================================================
# BROWSER BASE (MULTICONTENT UI + ALMARAI RIGHT ALIGN)
# =========================================================================
class MyhitsBrowserBase(Screen):
    def __init__(self, session, title, items=None, status=""):
        self.skin = scale_skin(SKIN_BROWSER)
        Screen.__init__(self, session)

        base_img_dir = "/usr/lib/enigma2/python/Plugins/Extensions/MyHits/img/"
        self.star_icon = loadPNG("%sstar%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.dots_icon = loadPNG("%sdots%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.play_icon = loadPNG("%splay_btn%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.folder_icon = loadPNG("%sfolder%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None

        if not hasattr(self, "item_type"):
            self.item_type = None

        self["plugin_info"] = Label("%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))
        self["page_info"] = Label("")
        self["title"] = Label(title)
        self["status"] = Label(status)

        self["key_red"] = Label("Back")
        self["key_green"] = Label("Open")
        self["key_yellow"] = Label("Search")
        self["key_blue"] = Label("")
        self["key_menu"] = Label("")

        if eListboxPythonMultiContent is not None:
            self["list"] = MenuList(
                [], enableWrapAround=True, content=eListboxPythonMultiContent)
        else:
            self["list"] = MenuList([])

        try:
            if gFont is not None:
                font_name = get_selected_font()
                self["list"].l.setFont(0, gFont(font_name, scale_int(30)))
                self["list"].l.setItemHeight(scale_int(60))
        except Exception:
            pass

        if hasattr(self["list"], "onSelectionChanged"):
            self["list"].onSelectionChanged.append(self.updatePageInfo)

        self.all_items = items or []
        self.filtered_items = list(self.all_items)
        self.search_term = ""

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "MenuActions"],
            {
                "ok": self.keyOK, "green": self.keyGreen,
                "cancel": self.close, "red": self.keyRed,
                "yellow": self.keySearch, "blue": self.keyBlue,
                "menu": self.keyMenu,
            }, -1
        )
        self.updateList()

    def keyGreen(self): self.keyOK()
    def keyRed(self): self.close()

    def updatePageInfo(self):
        total_items = len(self.filtered_items)
        if total_items == 0:
            self["page_info"].setText("Page 0 of 0")
            return

        items_per_page = 7
        total_pages = int(math.ceil(total_items / float(items_per_page)))
        idx = self["list"].getSelectionIndex()
        current_page = (idx // items_per_page) + 1
        self["page_info"].setText("Page %d of %d" %
                                  (current_page, total_pages))

    def enableMenu(self, enabled, label="Menu"):
        self["key_menu"].setText(label if enabled else "")

    def setItems(self, items):
        self.all_items = items or []
        self.applyFilter(self.search_term)

    def _build_row(self, item):
        if eListboxPythonMultiContent is None:
            return item.get("name", "Unknown")

        item_h = scale_int(60)
        is_fav = False
        if getattr(self, "item_type", None):
            is_fav = is_favorite(self.item_type, item)

        res = [item]
        display_name = item.get("display_name", item.get("name", "Unknown"))

        # Left aligned Icons (Star / Dots)
        if self.item_type in ("singers", "albums", "songs", "fetched", "fav_singers", "fav_albums", "fav_songs"):
            left_icon = self.star_icon if (
                is_fav and self.star_icon) else getattr(self, 'dots_icon', None)
            if left_icon:
                res.append(MultiContentEntryPixmapAlphaTest(
                    pos=(scale_int(10), scale_int(15)),
                    size=(scale_int(30), scale_int(30)), png=left_icon
                ))

        # Play Icon for song lists
        if self.item_type in ("songs", "fetched", "fav_songs"):
            if self.play_icon:
                res.append(MultiContentEntryPixmapAlphaTest(
                    pos=(scale_int(660), scale_int(10)),
                    size=(scale_int(40), scale_int(40)), png=self.play_icon
                ))
            res.append(MultiContentEntryText(
                pos=(scale_int(50), 0), size=(scale_int(600), item_h),
                font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
                text=display_name, color=0xFFFFFF, color_sel=0xFFFFFF
            ))

        # Left-Aligned layout for the Folder Selection screen
        elif self.item_type == "folder":
            text_x = scale_int(10)
            if self.folder_icon and item["name"] != "<Parent Directory>":
                res.append(MultiContentEntryPixmapAlphaTest(
                    pos=(scale_int(10), scale_int(15)),
                    size=(scale_int(30), scale_int(30)), png=self.folder_icon
                ))
                text_x = scale_int(50)

            res.append(MultiContentEntryText(
                pos=(text_x, 0), size=(scale_int(660), item_h),
                font=0, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER,
                text=display_name, color=0xFFFFFF, color_sel=0xFFFFFF
            ))

        # Default Right-Aligned layout for everything else
        else:
            res.append(MultiContentEntryText(
                pos=(scale_int(50), 0), size=(scale_int(640), item_h),
                font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER,
                text=display_name, color=0xFFFFFF, color_sel=0xFFFFFF
            ))

        return res

    def updateList(self):
        if eListboxPythonMultiContent is not None:
            self["list"].setList([self._build_row(item)
                                 for item in self.filtered_items])
        else:
            self["list"].setList([item.get("name", "Unknown")
                                 for item in self.filtered_items])
        self["status"].setText("%d item(s)" % len(self.filtered_items))
        self.updatePageInfo()

    def applyFilter(self, term):
        self.search_term = clean_text(term).lower()
        if self.search_term:
            self.filtered_items = [
                item for item in self.all_items if self.search_term in item.get("name", "").lower()
            ]
        else:
            self.filtered_items = list(self.all_items)
        self.updateList()

    def getCurrentItem(self):
        idx = self["list"].getSelectionIndex()
        if 0 <= idx < len(self.filtered_items):
            return self.filtered_items[idx]
        return None

    def keySearch(self):
        if VirtualKeyBoard is None:
            self.session.open(
                MessageBox, "Virtual keyboard is not available.", MessageBox.TYPE_ERROR)
            return
        self.session.openWithCallback(
            self.searchCallback, VirtualKeyBoard, title="Search", text=self.search_term)

    def searchCallback(self, text=None):
        if text is not None:
            self.applyFilter(text)

    def keyBlue(self):
        if not getattr(self, "item_type", None):
            return
        item = self.getCurrentItem()
        if item:
            if self.item_type == "albums" and hasattr(self, "singer"):
                item["singer"] = self.singer
            elif self.item_type == "songs" and hasattr(self, "singer") and hasattr(self, "album"):
                item["singer"] = self.singer
                item["album"] = self.album

            toggle_favorite(self.item_type, item)
            if self.__class__.__name__ in ["FavSingersScreen", "FavAlbumsScreen", "FavSongsScreen"]:
                if hasattr(self, "loadData"):
                    self.loadData()
            else:
                self.updateList()

    def keyMenu(self): pass

    def keyOK(self):
        item = self.getCurrentItem()
        if item:
            self.openItem(item)

    def openItem(self, item): pass

# =========================================================================
# MENUS & BROWSERS
# =========================================================================


class MyhitsMainScreen(MyhitsBrowserBase):
    def __init__(self, session):
        items = []
        for p in SITE_PROVIDERS:
            items.append({"name": p.name, "provider": p})
        items.append(
            {"name": "Categories", "type": "categories"})
        items.append(
            {"name": "Local Music", "type": "local_music"})
        items.append({"name": "Fetched songs",
                     "type": "fetched"})
        items.append(
            {"name": "FAV Singers", "type": "fav_singers"})
        items.append(
            {"name": "FAV Albums", "type": "fav_albums"})
        items.append(
            {"name": "FAV Songs", "type": "fav_songs"})

        MyhitsBrowserBase.__init__(
            self, session, "Main", items, "Choose an option")
        self["key_blue"].setText("Settings")
        self.onFirstExecBegin.append(self._check_updates)

    def _check_updates(self):
        self.updater = PluginUpdater(self.session)

    def keyBlue(self):
        self.session.openWithCallback(self._onSettingsClosed, MyhitsSettingsScreen)

    def _onSettingsClosed(self, saved=False):
        if saved:
            try:
                if gFont is not None:
                    self["list"].l.setFont(0, gFont(get_selected_font(), scale_int(30)))
                    self.updateList()
            except Exception:
                pass

    def openItem(self, item):
        itype = item.get("type")
        provider = item.get("provider")

        if itype == "categories":
            self.session.open(MainCategoriesScreen)
        elif itype == "local_music":
            self.session.open(LocalMusicScreen)
        elif itype == "fetched":
            self.session.open(FetchedSongsScreen, provider or SITE_PROVIDERS[0])
        elif itype == "fav_singers":
            self.session.open(FavSingersScreen, provider or SITE_PROVIDERS[0])
        elif itype == "fav_albums":
            self.session.open(FavAlbumsScreen, provider or SITE_PROVIDERS[0])
        elif itype == "fav_songs":
            self.session.open(FavSongsScreen, provider or SITE_PROVIDERS[0])
        elif provider:
            screen = PROVIDER_SINGER_SCREENS.get(
                provider.name, MyhitsSingerScreen)
            self.session.open(screen, provider)


class FavSingersScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "singers"
        MyhitsBrowserBase.__init__(
            self, session, "FAV Singers", [], "Loading...")
        self["key_blue"].setText("Toggle FAV")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        self.setItems(load_favorites().get("singers", []))

    def openItem(self, item):
        provider = get_provider_for_url(item.get("url"), self.provider)
        screen = PROVIDER_ALBUM_SCREENS.get(
            provider.name, MyhitsAlbumScreen)
        self.session.open(screen, provider, item)


class FavAlbumsScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "albums"
        MyhitsBrowserBase.__init__(
            self, session, "FAV Albums", [], "Loading...")
        self["key_blue"].setText("Toggle FAV")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        favs = load_favorites().get("albums", [])
        for f in favs:
            album_name = f.get("name", "")
            singer_name = f.get("singer", {}).get("name", "")
            f["display_name"] = "%s - %s" % (singer_name, album_name)
        self.setItems(favs)

    def openItem(self, item):
        provider = get_provider_for_url(item.get("url"), self.provider)
        singer = item.get("singer", {"name": "Various", "url": ""})
        screen = PROVIDER_SONG_SCREENS.get(
            provider.name, MyhitsSongScreen)
        self.session.open(screen, provider, singer, item)


class FavSongsScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "songs"
        MyhitsBrowserBase.__init__(
            self, session, "FAV Songs", [], "Loading...")
        self["key_blue"].setText("Toggle FAV")
        self["key_green"].setText("Play")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        favs = load_favorites().get("songs", [])
        for f in favs:
            song_name = f.get("name", "")
            album_name = f.get("album", {}).get("name", "")
            singer_name = f.get("singer", {}).get("name", "")
            f["display_name"] = "%s - %s - %s" % (
                singer_name, album_name, song_name)
        self.setItems(favs)

    def openItem(self, item):
        try:
            current = self.getCurrentItem()
            index = self.filtered_items.index(
                current) if current in self.filtered_items else 0
            provider = get_provider_for_url(current.get("url"), self.provider)
            self.session.open(MyhitsPlayerScreen, provider, current.get(
                "singer", {}), current.get("album", {}), self.filtered_items, index)
        except Exception:
            pass


class AlbumatyMenuScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        items = [
            {"name": "Singers", "type": "singers"},
            {"name": "Categories", "type": "categories"},
            {"name": "last albums", "type": "last_albums",
                "url": getattr(provider, "last_albums_url", "https://www.albumaty.com/lastalbums.html")},
            {"name": "last songs", "type": "last_songs",
                "url": getattr(provider, "last_songs_url", "https://www.albumaty.com/nowlastsongsnow.html")}
        ]
        MyhitsBrowserBase.__init__(
            self, session, "%s Options" % provider.name, items, "Choose a category")

    def openItem(self, item):
        if item["type"] == "singers":
            self.session.open(AlbumatySingerScreen, self.provider)
        elif item["type"] == "categories":
            self.session.open(AlbumatyCategoriesScreen, self.provider)
        elif item["type"] == "last_albums":
            self.session.open(AlbumatyLastAlbumsScreen,
                              self.provider, item["url"])
        elif item["type"] == "last_songs":
            self.session.open(AlbumatyLastSongsScreen,
                              self.provider, item["url"])


class AlbumatyLastAlbumsScreen(MyhitsBrowserBase):
    def __init__(self, session, provider, url):
        self.provider = provider
        self.url = url
        self.item_type = "albums"
        MyhitsBrowserBase.__init__(
            self, session, "Last Albums", [], "Loading...")
        self["key_blue"].setText("Toggle FAV")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            albums = self.provider.get_last_albums(self.url)
            self.setItems(albums)
        except Exception as err:
            self.session.open(MessageBox, "Failed to load:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def openItem(self, item):
        self.singer = {"name": "Various Singers", "url": ""}
        item["singer"] = self.singer
        screen = PROVIDER_SONG_SCREENS.get(
            self.provider.name, MyhitsSongScreen)
        self.session.open(screen, self.provider, self.singer, item)


class AlbumatyLastSongsScreen(MyhitsBrowserBase):
    def __init__(self, session, provider, url):
        self.provider = provider
        self.url = url
        self.item_type = "songs"
        MyhitsBrowserBase.__init__(
            self, session, "Last Songs", [], "Loading...")
        self["key_green"].setText("Play")
        self["key_blue"].setText("Toggle FAV")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            songs = self.provider.get_last_songs(self.url)
            self.setItems(songs)
        except Exception as err:
            self.session.open(MessageBox, "Failed to load:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def openItem(self, item):
        try:
            current = self.getCurrentItem()
            index = self.filtered_items.index(
                current) if current in self.filtered_items else 0

            self.singer = {"name": "Various Singers", "url": ""}
            self.album = {"name": "Last Songs", "url": ""}

            queue = []
            for s in self.filtered_items:
                queue.append({
                    "name": s.get("name", "Song"),
                    "url": s.get("url", ""),
                    "singer": self.singer,
                    "album": self.album
                })

            self.session.open(MyhitsPlayerScreen, self.provider,
                              self.singer, self.album, queue, index)
        except Exception as err:
            self.session.open(MessageBox, "Failed to play:\n%s" %
                              err, MessageBox.TYPE_ERROR)


class MyhitsSingerScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "singers"
        MyhitsBrowserBase.__init__(
            self, session, "%s - Singers" % provider.name, [], "Loading...")
        self["key_blue"].setText("Toggle FAV")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            singers = self.provider.get_singers()
            self.setItems(singers)
        except Exception as err:
            self.session.open(
                MessageBox, "Failed to load singers:\n%s" % err, MessageBox.TYPE_ERROR)

    def openItem(self, item):
        screen = PROVIDER_ALBUM_SCREENS.get(
            self.provider.name, MyhitsAlbumScreen)
        self.session.open(screen, self.provider, item)


class SongSelectionScreen(Screen):
    def __init__(self, session, provider, singer, album, songs):
        self.skin = scale_skin(SKIN_SONG_SELECTION)
        Screen.__init__(self, session)
        self.provider = provider
        self.singer = singer
        self.album = album
        self.songs = songs
        self.selected_indices = set()

        base_img_dir = "/usr/lib/enigma2/python/Plugins/Extensions/MyHits/img/"
        self.on_icon = loadPNG("%slock_on%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.off_icon = loadPNG("%slock_off%s.png" % (
            base_img_dir, RES_SUFFIX)) if eListboxPythonMultiContent else None
        self.use_multicontent = all([
            eListboxPythonMultiContent is not None,
            MultiContentEntryText is not None,
            MultiContentEntryPixmapAlphaTest is not None,
            self.on_icon is not None,
            self.off_icon is not None,
        ])

        self["plugin_info"] = Label("%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))
        self["page_info"] = Label("")
        self["title"] = Label("Album: %s" % album.get("name", ""))
        self["status"] = Label("Select (OK = toggle, Y = All)")

        self["key_red"] = Label("Cancel")
        self["key_green"] = Label("Download")
        self["key_yellow"] = Label("Toggle all")
        self["key_blue"] = Label("To Bouquet")

        if self.use_multicontent:
            self["songlist"] = MenuList(
                [], enableWrapAround=True, content=eListboxPythonMultiContent)
        else:
            self["songlist"] = MenuList([])

        try:
            if gFont is not None:
                font_name = get_selected_font()
                self["songlist"].l.setFont(0, gFont(font_name, scale_int(26)))
                self["songlist"].l.setItemHeight(scale_int(60))
        except Exception:
            pass

        if hasattr(self["songlist"], "onSelectionChanged"):
            self["songlist"].onSelectionChanged.append(self.updatePageInfo)

        self.updateSongList()

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions"],
            {
                "cancel": self.cancel,
                "red": self.cancel,
                "green": self.downloadSelected,
                "yellow": self.toggleAll,
                "blue": self.sendToBouquetSelected,
                "ok": self.toggleCurrent,
                "up": self.goUp,
                "down": self.goDown,
            }, -1
        )

    def goUp(self):
        self["songlist"].up()
        self.updatePageInfo()

    def goDown(self):
        self["songlist"].down()
        self.updatePageInfo()

    def updatePageInfo(self):
        total_items = len(self.songs)
        if total_items == 0:
            self["page_info"].setText("Page 0 of 0")
            return
        items_per_page = 7
        total_pages = int(math.ceil(total_items / float(items_per_page)))
        idx = self["songlist"].getSelectionIndex()
        current_page = (idx // items_per_page) + 1
        self["page_info"].setText("Page %d of %d" %
                                  (current_page, total_pages))

    def _build_row(self, idx, song):
        checked = idx in self.selected_indices
        if not self.use_multicontent:
            return "%s %s" % ("[x]" if checked else "[ ]", song.get("name", "Unknown"))

        item_h = scale_int(60)
        res = [song]

        # Lock icon pushed to the right
        res.append(MultiContentEntryPixmapAlphaTest(
            pos=(scale_int(660), scale_int(12)), size=(scale_int(36), scale_int(36)), png=(self.on_icon if checked else self.off_icon)
        ))

        res.append(MultiContentEntryText(
            pos=(scale_int(20), 0), size=(scale_int(620), item_h),
            font=0, flags=RT_HALIGN_RIGHT | RT_VALIGN_CENTER | RT_WRAP,
            text=song.get("name", "Unknown"), color=16777215, color_sel=16777215,
        ))
        return res

    def updateSongList(self):
        self["songlist"].setList([self._build_row(idx, song)
                                 for idx, song in enumerate(self.songs)])
        self["status"].setText("Selected: %d / %d" %
                               (len(self.selected_indices), len(self.songs)))
        self.updatePageInfo()

    def toggleCurrent(self):
        idx = self["songlist"].getSelectionIndex()
        if 0 <= idx < len(self.songs):
            if idx in self.selected_indices:
                self.selected_indices.remove(idx)
            else:
                self.selected_indices.add(idx)
            self.updateSongList()

    def toggleAll(self):
        if len(self.selected_indices) == len(self.songs):
            self.selected_indices.clear()
        else:
            self.selected_indices = set(range(len(self.songs)))
        self.updateSongList()

    def downloadSelected(self):
        if not self.selected_indices:
            self.session.open(MessageBox, "No songs selected.",
                              MessageBox.TYPE_ERROR)
            return
        self.close([self.songs[i] for i in sorted(self.selected_indices)])

    def sendToBouquetSelected(self):
        if not self.selected_indices:
            self.session.open(MessageBox, "No songs selected.",
                              MessageBox.TYPE_ERROR)
            return

        added, failed = 0, 0
        for idx in sorted(self.selected_indices):
            song = self.songs[idx]
            try:
                stream_url = self.provider.get_song_stream_url(song["url"])
                ok, _ = add_service_to_singer_bouquet(
                    self.singer.get("name", PLUGIN_NAME),
                    "%s - %s" % (self.singer.get("name", ""),
                                 song.get("name", "Song")),
                    stream_url
                )
                if ok:
                    added += 1
                else:
                    failed += 1
            except Exception:
                failed += 1

        self.session.open(MessageBox, "Bouquet processed.\nAdded: %d, Failed: %d" % (
            added, failed), MessageBox.TYPE_INFO)
        self.close(None)

    def cancel(self):
        self.close(None)


class DownloadManagerScreen(Screen):
    def __init__(self, session, provider, singer, album, songs_to_download):
        self.skin = scale_skin(SKIN_DOWNLOAD_MANAGER)
        Screen.__init__(self, session)
        self.provider = provider
        self.singer = singer
        self.album = album
        self.songs = songs_to_download
        self.current_idx = 0
        self.cancelled = False
        self.total = len(songs_to_download)

        self._timer = None
        self._download_done = False
        self._download_error = ""
        self._current_total_bytes = 0
        self._current_downloaded_bytes = 0
        self._current_bitrate = None

        self["label"] = Label("Preparing downloads...")
        self["current_song"] = Label("")
        self["song_count"] = Label("")
        self["bitrate_label"] = Label("Bitrate: -- kb/s")
        self["progress_text"] = Label("0%")
        self["key_red"] = Label("Cancel")

        if ProgressBar is not None:
            self["progress"] = ProgressBar()
            self["progress"].setRange((0, 1000))
            self["progress"].setValue(0)
        else:
            self["progress"] = Label("")

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions"],
            {"cancel": self.cancel, "red": self.cancel}, -1
        )

        if eTimer is not None:
            self._timer = eTimer()
            try:
                self._timer.timeout.connect(self._pollDownload)
            except Exception:
                self._timer.callback.append(self._pollDownload)

        self.onFirstExecBegin.append(self.startDownloads)
        self.onClose.append(self._onClose)

    def _fmt_size(self, val):
        val = float(val or 0)
        for unit in ["B", "KB", "MB", "GB"]:
            if val < 1024.0 or unit == "GB":
                return ("%d %s" if unit == "B" else "%.1f %s") % (val, unit)
            val /= 1024.0
        return "0 B"

    def _updateWidgets(self):
        cur_num = min(self.current_idx + 1, self.total) if self.total else 0
        self["label"].setText("Downloading selected songs")
        self["song_count"].setText("%d / %d" % (cur_num, self.total))
        song_name = self.songs[self.current_idx].get(
            "name", "") if self.current_idx < self.total else ""
        self["current_song"].setText("Song: %s" % song_name)

        if self._current_bitrate and self._current_bitrate > 0:
            self["bitrate_label"].setText(
                "Bitrate: %d kb/s" % int(self._current_bitrate))
        else:
            self["bitrate_label"].setText("Bitrate: probing...")

        pct = 0
        if self._current_total_bytes > 0:
            pct = int((float(self._current_downloaded_bytes) /
                      float(self._current_total_bytes)) * 1000.0)
        pct = max(0, min(1000, pct))

        if ProgressBar is not None:
            try:
                self["progress"].setValue(pct)
            except Exception:
                pass

        pct_txt = "%.1f%%" % (pct / 10.0)
        if self._current_total_bytes > 0:
            size_txt = "%s / %s" % (
                self._fmt_size(self._current_downloaded_bytes),
                self._fmt_size(self._current_total_bytes)
            )
        else:
            size_txt = self._fmt_size(self._current_downloaded_bytes)
        self["progress_text"].setText("%s   %s" % (pct_txt, size_txt))

    def startDownloads(self):
        if not self.songs:
            self.session.open(MessageBox, "No songs selected.",
                              MessageBox.TYPE_ERROR)
            self.close()
            return
        self._startCurrentDownload()

    def _startCurrentDownload(self):
        if self.cancelled or self.current_idx >= self.total:
            self.finish()
            return

        song = self.songs[self.current_idx]
        self._current_total_bytes = 0
        self._current_downloaded_bytes = 0
        self._download_done = False
        self._download_error = ""
        self._current_bitrate = None
        self._updateWidgets()

        threading.Thread(target=self._download_worker,
                         args=(song,), daemon=True).start()

        if self._timer is not None:
            try:
                self._timer.start(300)
            except Exception:
                self._timer.start(300, False)

    def _download_worker(self, song):
        try:
            stream_url = self.provider.get_song_stream_url(song["url"])
            if not stream_url:
                raise Exception("Stream URL not found")

            self._current_bitrate = getAudioBitrate(stream_url)

            storage_root = ensure_storage_dirs()
            s_name = sanitize_filename(clean_text(
                self.singer.get("name", "unknown")))
            a_name = sanitize_filename(clean_text(
                self.album.get("name", "unknown")))
            m_name = sanitize_filename(clean_text(song.get("name", "unknown")))
            filename = "%s_%s_%s.mp3" % (s_name, a_name, m_name)
            if len(filename) > 200:
                base, ext = os.path.splitext(filename)
                filename = base[:196] + ext
            filepath = os.path.join(storage_root, filename)

            def on_progress(dl, total):
                self._current_downloaded_bytes = dl
                self._current_total_bytes = total

            download_stream_to_file(
                stream_url,
                filepath,
                callback_progress=on_progress,
                is_cancelled=lambda: self.cancelled
            )
            self._download_done = True
        except Exception as e:
            self._download_error = str(e)
            self._download_done = True

    def _pollDownload(self):
        self._updateWidgets()
        if not self._download_done:
            return

        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass

        if self.cancelled:
            self.finish()
            return

        song = self.songs[self.current_idx]
        self.current_idx += 1
        if self._download_error:
            self.session.openWithCallback(
                self._afterMessage, MessageBox,
                "Failed to download %s:\n%s" % (
                    song.get("name", ""), self._download_error),
                MessageBox.TYPE_ERROR
            )
        else:
            self.session.openWithCallback(
                self._afterMessage, MessageBox,
                "Downloaded: %s" % song.get("name", ""),
                MessageBox.TYPE_INFO, timeout=1
            )

    def _afterMessage(self, _=None):
        if self.cancelled or self.current_idx >= self.total:
            self.finish()
        else:
            self._startCurrentDownload()

    def cancel(self):
        self.cancelled = True
        self["label"].setText("Cancelling...")
        if self._download_done:
            self.close()

    def finish(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass
        if not self.cancelled:
            self.session.open(
                MessageBox, "All downloads completed successfully.", MessageBox.TYPE_INFO)
        self.close()

    def _onClose(self):
        if self._timer is not None:
            try:
                self._timer.stop()
            except Exception:
                pass


class MyhitsAlbumScreen(MyhitsBrowserBase):
    def __init__(self, session, provider, singer):
        self.provider = provider
        self.singer = singer
        self.item_type = "albums"
        MyhitsBrowserBase.__init__(
            self, session, "%s - Albums" % provider.name, [], "Loading albums...")
        self.skin = scale_skin(SKIN_ALBUM_SCREEN)

        self.enableMenu(True, "Menu")
        self["key_blue"].setText("Toggle FAV")

        self["singer_label"] = Label(
            clean_text(self.singer.get("name", "Singer")))
        self["album_label"] = Label("")
        self["singer_art"] = Pixmap() if Pixmap is not None else Label("")
        self["album_art"] = Pixmap() if Pixmap is not None else Label("")
        clear_pixmap(self["singer_art"] if Pixmap is not None else None)
        clear_pixmap(self["album_art"] if Pixmap is not None else None)

        self._last_album_url = None
        self._art_refresh_timer = None
        try:
            self["list"].onSelectionChanged.append(self.onSelectionChanged)
        except Exception:
            pass

        if eTimer is not None:
            self._art_refresh_timer = eTimer()
            try:
                self._art_refresh_timer.timeout.connect(self.refreshArts)
            except Exception:
                self._art_refresh_timer.callback.append(self.refreshArts)

        self.onShown.append(self.deferRefreshArts)
        self.onFirstExecBegin.append(self._start_loading)

    def _start_loading(self):
        self.loadData()
        self.updateSingerArt()

    def updateSingerArt(self):
        if Pixmap is None:
            return
        try:
            url = self.provider.get_singer_image(self.singer.get("url", ""))
            fpath = get_local_singer_image_file(url)
            if not set_pixmap_from_file(self["singer_art"], fpath):
                clear_pixmap(self["singer_art"])
        except Exception:
            clear_pixmap(self["singer_art"])

    def updateAlbumArt(self):
        item = self.getCurrentItem()
        self["album_label"].setText(clean_text(
            item.get("name", "")) if item else "")
        if Pixmap is None:
            return
        album_url = item.get("url", "") if item else ""
        if not album_url or album_url == self._last_album_url:
            return
        self._last_album_url = album_url
        try:
            url = self.provider.get_album_image(album_url)
            fpath = get_local_cover_art_file(url)
            if not set_pixmap_from_file(self["album_art"], fpath):
                clear_pixmap(self["album_art"])
        except Exception:
            clear_pixmap(self["album_art"])

    def onSelectionChanged(self):
        self.updateAlbumArt()

    def deferRefreshArts(self):
        try:
            self.onShown.remove(self.deferRefreshArts)
        except Exception:
            pass
        if self._art_refresh_timer is not None:
            try:
                self._art_refresh_timer.start(150, True)
            except Exception:
                self._art_refresh_timer.start(150, False)
        else:
            self.refreshArts()

    def refreshArts(self):
        self._last_album_url = None
        self.updateSingerArt()
        self.updateAlbumArt()

    def loadData(self):
        try:
            albums = self.provider.get_albums(self.singer["url"])
            self.setItems(albums)
            self.updateAlbumArt()
        except Exception as err:
            self.session.open(
                MessageBox, "Failed to load albums:\n%s" % err, MessageBox.TYPE_ERROR)

    def keyMenu(self):
        if not self.getCurrentItem() or ChoiceBox is None:
            return
        menu_items = [
            ("Fetch / Update songs of this album", "fetch_album"),
            ("Select songs to Download or Send to Bouquet", "select_songs")
        ]
        self.session.openWithCallback(
            self.menuCallback, ChoiceBox, title="Album actions", list=menu_items)

    def menuCallback(self, answer):
        if not answer:
            return
        choice = answer[1] if isinstance(
            answer, (list, tuple)) and len(answer) > 1 else answer
        action = choice[1] if isinstance(choice, (list, tuple)) else choice

        if action == "fetch_album":
            self.fetchAlbumSongs()
        elif action == "select_songs":
            self.openSelectionScreen()

    def openSelectionScreen(self):
        album = self.getCurrentItem(
        ) if self.__class__.__name__ == "MyhitsAlbumScreen" else self.album
        if not album:
            return
        try:
            songs = self.provider.get_songs(album["url"])
            if not songs:
                self.session.open(
                    MessageBox, "No songs found.", MessageBox.TYPE_ERROR)
                return
            self.session.openWithCallback(
                self.processSelectedSongs, SongSelectionScreen, self.provider, self.singer, album, songs
            )
        except Exception as err:
            self.session.open(MessageBox, "Failed to load songs:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def processSelectedSongs(self, selected_songs):
        # If None, the user selected Bouquet sending (which handled itself) or canceled.
        if selected_songs:
            self.session.open(
                DownloadManagerScreen, self.provider, self.singer,
                self.getCurrentItem() if self.__class__.__name__ == "MyhitsAlbumScreen" else self.album,
                selected_songs
            )

    def fetchAlbumSongs(self):
        album = self.getCurrentItem()
        if not album:
            return
        try:
            songs = self.provider.get_songs(album["url"])
            if not songs:
                self.session.open(
                    MessageBox, "No songs found in this album.", MessageBox.TYPE_ERROR)
                return

            album_img = self.provider.get_album_image(album["url"])
            singer_img = self.provider.get_singer_image(self.singer["url"])

            count = update_fetched_songs_records(
                self.singer, album, songs, album_img, singer_img)
            self.session.open(
                MessageBox,
                "Updated %d song(s) from '%s' in fetched songs." % (
                    count, album.get("name", "")),
                MessageBox.TYPE_INFO
            )
        except Exception as err:
            self.session.open(
                MessageBox, "Failed to fetch album songs:\n%s" % err, MessageBox.TYPE_ERROR)

    def sendAlbumToSingerBouquet(self):
        album = self.getCurrentItem()
        if not album:
            return
        try:
            songs = self.provider.get_songs(album["url"])
            added, failed = 0, 0
            for song in songs:
                try:
                    stream_url = self.provider.get_song_stream_url(song["url"])
                    ok, _ = add_service_to_singer_bouquet(
                        self.singer.get("name", PLUGIN_NAME),
                        "%s - %s" % (self.singer.get("name", ""),
                                     song.get("name", "Song")),
                        stream_url
                    )
                    if ok:
                        added += 1
                    else:
                        failed += 1
                except Exception:
                    failed += 1
            self.session.open(
                MessageBox, "Bouquet processed. Added: %d, Failed: %d" % (
                    added, failed), MessageBox.TYPE_INFO
            )
        except Exception as err:
            self.session.open(MessageBox, "Failed to send album:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def downloadAlbumSongs(self):
        album = self.getCurrentItem()
        if not album:
            return
        try:
            songs = self.provider.get_songs(album["url"])
            if not songs:
                self.session.open(
                    MessageBox, "No songs found in this album.", MessageBox.TYPE_ERROR)
                return
            self.session.openWithCallback(
                self.downloadSelectedSongs, SongSelectionScreen, self.provider, self.singer, album, songs
            )
        except Exception as err:
            self.session.open(MessageBox, "Failed to load songs:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def downloadSelectedSongs(self, selected_songs):
        if selected_songs:
            self.session.open(
                DownloadManagerScreen, self.provider, self.singer, self.getCurrentItem(), selected_songs
            )

    def openItem(self, item):
        screen = PROVIDER_SONG_SCREENS.get(
            self.provider.name, MyhitsSongScreen)
        self.session.open(screen, self.provider, self.singer, item)


class MyhitsSongScreen(MyhitsBrowserBase):
    def __init__(self, session, provider, singer, album):
        self.provider = provider
        self.singer = singer
        self.album = album
        self.item_type = "songs"

        # Apply the new Song Screen Skin featuring the right panel artworks
        MyhitsBrowserBase.__init__(
            self, session, "%s - Songs" % provider.name, [], "Loading songs...")
        self.skin = scale_skin(SKIN_SONG_SCREEN)

        self["key_green"].setText("Play")
        self["key_blue"].setText("Toggle FAV")
        self.enableMenu(True, "Menu")

        # Right Panel Artwork Widgets
        self["singer_label"] = Label(
            clean_text(self.singer.get("name", "Singer")))
        self["album_label"] = Label(
            clean_text(self.album.get("name", "Album")))
        self["singer_art"] = Pixmap() if Pixmap is not None else Label("")
        self["album_art"] = Pixmap() if Pixmap is not None else Label("")
        clear_pixmap(self["singer_art"] if Pixmap is not None else None)
        clear_pixmap(self["album_art"] if Pixmap is not None else None)

        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            songs = self.provider.get_songs(self.album["url"])
            self.setItems(songs)

            if config.plugins.myhits.fetch_links.value == "on":
                album_img = self.provider.get_album_image(self.album["url"])
                singer_img = self.provider.get_singer_image(self.singer["url"])
                update_fetched_songs_records(
                    self.singer, self.album, songs, album_img, singer_img)

            # Instantly fetch and display right panel covers since they are static for the whole song list
            self.updateArtworks()

        except Exception as err:
            self.session.open(MessageBox, "Failed to load songs:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def updateArtworks(self):
        if Pixmap is None:
            return
        try:
            s_url = self.singer.get("image_url") or self.provider.get_singer_image(
                self.singer.get("url", ""))
            if s_url:
                s_path = get_local_singer_image_file(s_url)
                set_pixmap_from_file(self["singer_art"], s_path)

            a_url = self.album.get("image_url") or self.provider.get_album_image(
                self.album.get("url", ""))
            if a_url:
                a_path = get_local_cover_art_file(a_url)
                set_pixmap_from_file(self["album_art"], a_path)
        except Exception:
            pass

    def keyMenu(self):
        if not self.getCurrentItem() or ChoiceBox is None:
            return
        menu_items = [
            ("Select songs to Download or Send to Bouquet", "select_songs")
        ]
        self.session.openWithCallback(
            self.menuCallback, ChoiceBox, title="Song actions", list=menu_items)

    def menuCallback(self, answer):
        if not answer:
            return
        choice = answer[1] if isinstance(
            answer, (list, tuple)) and len(answer) > 1 else answer
        action = choice[1] if isinstance(choice, (list, tuple)) else choice

        if action == "select_songs":
            self.openSelectionScreen()

    def openSelectionScreen(self):
        if not self.album:
            return
        try:
            songs = self.provider.get_songs(self.album["url"])
            if not songs:
                self.session.open(
                    MessageBox, "No songs found.", MessageBox.TYPE_ERROR)
                return
            self.session.openWithCallback(
                self.processSelectedSongs, SongSelectionScreen, self.provider, self.singer, self.album, songs
            )
        except Exception as err:
            self.session.open(MessageBox, "Failed to load songs:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def processSelectedSongs(self, selected_songs):
        if selected_songs:
            self.session.open(
                DownloadManagerScreen, self.provider, self.singer, self.album, selected_songs
            )

    def openItem(self, item):
        try:
            current = self.getCurrentItem()
            index = self.filtered_items.index(
                current) if current in self.filtered_items else 0
            queue = [{
                "name": s.get("name", "Song"),
                "url": s.get("url", ""),
                "singer": self.singer,
                "album": self.album
            } for s in self.filtered_items]
            self.session.open(
                MyhitsPlayerScreen, self.provider, self.singer, self.album, queue, index
            )
        except Exception as err:
            self.session.open(MessageBox, "Failed to play:\n%s" %
                              err, MessageBox.TYPE_ERROR)


class FetchedSongsScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "fetched"
        MyhitsBrowserBase.__init__(
            self, session, "Fetched Songs", [], "Loading...")
        self["key_green"].setText("Play")
        self["key_blue"].setText("Toggle FAV")
        self.enableMenu(True, "Menu")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        target_dir = ensure_storage_dirs()
        filepath = os.path.join(target_dir, "fetched_songs.txt")
        items = []
        if os.path.exists(filepath):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue

                        parts = [p.strip() for p in line.split("|||")]

                        a_img, sing_img = "", ""
                        if len(parts) == 7:
                            s_name, song_name, url, album_url, singer_url, a_img, sing_img = parts
                        elif len(parts) == 5:
                            s_name, song_name, url, album_url, singer_url = parts
                        else:
                            old_parts = [p.strip() for p in line.split(":", 2)]
                            if len(old_parts) == 3:
                                s_name, song_name, url = old_parts
                                album_url, singer_url = "", ""
                            else:
                                continue

                        s_name = clean_text(s_name)
                        song_name = clean_text(song_name)

                        items.append({
                            "name": "%s - %s" % (s_name, song_name),
                            "song_name": song_name,
                            "url": url,
                            "singer": {"name": s_name, "url": singer_url, "image_url": sing_img},
                            "album": {"name": "Fetched Songs", "url": album_url, "image_url": a_img}
                        })
            except Exception:
                pass
        self.setItems(items)

    def keyMenu(self):
        if not self.getCurrentItem() or ChoiceBox is None:
            return
        menu_items = [
            ("Send song to singer bouquet", "fav_song"),
            ("Download song", "download"),
            ("Clear fetched songs", "clear_all")
        ]
        self.session.openWithCallback(
            self.menuCallback, ChoiceBox, title="Song actions", list=menu_items)

    def menuCallback(self, answer):
        if not answer:
            return
        choice = answer[1] if isinstance(
            answer, (list, tuple)) and len(answer) > 1 else answer
        action = choice[1] if isinstance(choice, (list, tuple)) else choice
        if action == "fav_song":
            self.sendSongToSingerBouquet()
        elif action == "download":
            self.downloadCurrentSong()
        elif action == "clear_all":
            self.clearAllFetched()

    def clearAllFetched(self):
        target_dir = ensure_storage_dirs()
        filepath = os.path.join(target_dir, "fetched_songs.txt")
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
            self.loadData()
            self.session.open(
                MessageBox, "Fetched songs cleared.", MessageBox.TYPE_INFO)
        except Exception as e:
            self.session.open(MessageBox, "Failed to clear:\n%s" %
                              e, MessageBox.TYPE_ERROR)

    def sendSongToSingerBouquet(self):
        item = self.getCurrentItem()
        if not item:
            return
        try:
            provider = get_provider_for_url(item.get("url"), self.provider)
            stream_url = provider.get_song_stream_url(item["url"])
            singer = item["singer"]
            ok, msg = add_service_to_singer_bouquet(
                singer.get("name", PLUGIN_NAME),
                "%s - %s" % (singer.get("name", ""),
                             item.get("song_name", "Song")),
                stream_url
            )
            self.session.open(
                MessageBox, msg, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR)
        except Exception as err:
            self.session.open(MessageBox, "Failed to send:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def downloadCurrentSong(self):
        item = self.getCurrentItem()
        if not item:
            return
        try:
            provider = get_provider_for_url(item.get("url"), self.provider)
            stream_url = provider.get_song_stream_url(item["url"])
            if not stream_url:
                self.session.open(
                    MessageBox, "No stream URL found.", MessageBox.TYPE_ERROR)
                return

            storage_root = ensure_storage_dirs()
            singer_name = sanitize_filename(clean_text(
                item["singer"].get("name", "unknown")))
            album_name = sanitize_filename(clean_text(
                item["album"].get("name", "unknown")))
            song_name = sanitize_filename(
                clean_text(item.get("song_name", "unknown")))
            filename = "%s_%s_%s.mp3" % (singer_name, album_name, song_name)
            if len(filename) > 200:
                base, ext = os.path.splitext(filename)
                filename = base[:196] + ext
            filepath = os.path.join(storage_root, filename)

            download_stream_to_file(stream_url, filepath)
            self.session.open(MessageBox, "Download completed:\n%s" %
                              filepath, MessageBox.TYPE_INFO)
        except Exception as err:
            self.session.open(MessageBox, "Failed to download:\n%s" %
                              err, MessageBox.TYPE_ERROR)

    def openItem(self, item):
        try:
            current = self.getCurrentItem()
            index = self.filtered_items.index(
                current) if current in self.filtered_items else 0
            queue = [{
                "name": s.get("name", "Song"),
                "url": s.get("url", ""),
                "singer": s.get("singer"),
                "album": s.get("album")
            } for s in self.filtered_items]
            provider = get_provider_for_url(current.get("url"), self.provider)
            self.session.open(
                MyhitsPlayerScreen, provider, current["singer"], current["album"], queue, index
            )
        except Exception as err:
            self.session.open(MessageBox, "Failed to play:\n%s" %
                              err, MessageBox.TYPE_ERROR)


class AlbumatySingerScreen(MyhitsSingerScreen):
    pass


class AlbumatyAlbumScreen(MyhitsAlbumScreen):
    pass


class AlbumatySongScreen(MyhitsSongScreen):
    pass

# =========================================================================
# NEW CATEGORY (/n/) SCRAPING SCREENS
# =========================================================================


class AlbumatyCategoriesScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "categories"
        MyhitsBrowserBase.__init__(
            self, session, "Categories", [], "Loading categories...")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            html = fetch_url("https://www.albumaty.com/n/")
            cats = []
            ul_match = re.search(
                r'<ul class="categoriesList">(.*?)</ul>', html, re.DOTALL)
            if ul_match:
                for m in re.finditer(r'<a href="([^"]+)">(.*?)</a>', ul_match.group(1)):
                    cats.append(
                        {"name": clean_text(m.group(2)), "url": m.group(1)})
            self.setItems(cats)
        except Exception as err:
            self.session.open(MessageBox, str(err), MessageBox.TYPE_ERROR)

    def openItem(self, item):
        self.session.open(AlbumatyCategorySingersScreen, self.provider, item)


class AlbumatyCategorySingersScreen(MyhitsBrowserBase):
    def __init__(self, session, provider, category):
        self.provider = provider
        self.category = category
        self.item_type = "singers"
        MyhitsBrowserBase.__init__(
            self, session, category['name'], [], "Loading singers...")
        self["key_blue"].setText("Toggle FAV")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            html = fetch_url(self.category['url'])
            singers = []
            for m in re.finditer(r'<div class="country-singers">\s*<a href="([^"]+)">(.*?)</a>', html, re.DOTALL | re.IGNORECASE):
                name = clean_text(m.group(2)).replace("اغاني", "").strip()
                singers.append(
                    {"name": name, "url": m.group(1), "image_url": ""})
            self.setItems(singers)
        except Exception:
            pass

    def openItem(self, item):
        self.session.open(AlbumatySingerChoiceScreen, self.provider, item)


class AlbumatySingerChoiceScreen(MyhitsBrowserBase):
    def __init__(self, session, provider, singer):
        self.provider = provider
        self.singer = singer
        items = [
            {"name": "Albums (الألبومات)", "type": "albums"},
            {"name": "Songs (الأغاني)", "type": "songs"}
        ]
        MyhitsBrowserBase.__init__(
            self, session, singer['name'], items, "Choose...")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        # Pre-fetch the singer image silently so the next screens load the Right-Panel artwork instantly
        try:
            html = fetch_url(self.singer['url'])
            img_match = re.search(
                r'<div class="artist-card".*?<img src="([^"]+)"', html, re.DOTALL)
            if img_match:
                self.singer["image_url"] = img_match.group(1)
        except Exception:
            pass

    def openItem(self, item):
        if item["type"] == "albums":
            self.session.open(AlbumatyNewAlbumsScreen,
                              self.provider, self.singer)
        else:
            # We mock the 'album' dict to pass the singer URL, since songs are on the exact same page
            album_mock = {"name": "Singles", "url": self.singer['url']}
            self.session.open(AlbumatyNewSongsScreen,
                              self.provider, self.singer, album_mock)


class AlbumatyNewAlbumsScreen(MyhitsAlbumScreen):
    # Inherits Bouquet & Download logic naturally, overrides only the scraping logic
    def loadData(self):
        try:
            html = fetch_url(self.singer['url'])
            albums = []
            block = re.search(
                r'<div class="singer-albums">(.*?)</ul>', html, re.DOTALL)
            if block:
                for m in re.finditer(r'<a href="([^"]+/n/album/[^"]+)">\s*<img src="([^"]+)"[^>]*>\s*(.*?)\s*<small>', block.group(1), re.DOTALL):
                    name = clean_text(m.group(3)).replace("ألبوم", "").strip()
                    albums.append(
                        {"name": name, "url": m.group(1), "image_url": m.group(2)})
            self.setItems(albums)
            self.updateAlbumArt()
        except Exception as err:
            self.session.open(
                MessageBox, "Failed to load albums:\n%s" % err, MessageBox.TYPE_ERROR)

    def openItem(self, item):
        # Pass to the standard new song scraper, which knows how to handle /n/album/ URLs
        self.session.open(AlbumatyNewSongsScreen,
                          self.provider, self.singer, item)


class AlbumatyNewSongsScreen(MyhitsSongScreen):
    # Inherits Player queue, Bouquet, and Download logic naturally
    def loadData(self):
        try:
            # album['url'] works universally here (whether it's the Singer URL or Album URL)
            html = fetch_url(self.album['url'])
            songs = []

            # Scrape song block - dynamically handles BOTH "singer-songs" (Singles) and "single-album" (Albums)
            block = re.search(
                r'<div class="(?:singer-songs|single-album)">(.*?)</ul>', html, re.DOTALL)
            if block:
                for m in re.finditer(r'<a href="([^"]+/n/song/[^"]+)">\s*(.*?)\s*</a>', block.group(1), re.DOTALL):
                    # Strip any nested HTML tags out of the song name
                    song_name = re.sub(r'<[^>]+>', '', m.group(2))
                    songs.append(
                        {"name": clean_text(song_name), "url": m.group(1)})

            self.setItems(songs)
            self.updateArtworks()

            # Process background fetched songs caching
            if config.plugins.myhits.fetch_links.value == "on":
                album_img = self.album.get("image_url", "")
                singer_img = self.singer.get("image_url", "")
                update_fetched_songs_records(
                    self.singer, self.album, songs, album_img, singer_img)

        except Exception as err:
            self.session.open(MessageBox, "Failed to load songs:\n%s" %
                              err, MessageBox.TYPE_ERROR)


class MrMazikaSingerScreen(MyhitsSingerScreen):
    pass


class MrMazikaAlbumScreen(MyhitsAlbumScreen):
    pass


class MrMazikaSongScreen(MyhitsSongScreen):
    pass


class MrMazikaMenuScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        items = [
            {"name": "Singers (المطربين)", "type": "singers"},
            {"name": "Categories (الأقسام)", "type": "categories"},
            {"name": "last albums (أحدث الألبومات)", "type": "last_albums",
                "url": getattr(provider, "last_albums_url", "https://www.mrmazika.com/lastalbums.html")},
            {"name": "last songs (أحدث الأغاني)", "type": "last_songs",
                "url": getattr(provider, "last_songs_url", "https://www.mrmazika.com/lastsongs.html")},
            {"name": "Mahraganat (مهرجانات)", "type": "last_songs",
                "url": "https://www.mrmazika.com/h.php"},
            {"name": "New Mahraganat (مهرجانات جديدة)", "type": "last_songs",
                "url": "https://www.mrmazika.com/ramadan.php"}
        ]
        MyhitsBrowserBase.__init__(
            self, session, "%s Options" % provider.name, items, "Choose a category")

    def openItem(self, item):
        itype = item.get("type")
        if itype == "singers":
            self.session.open(MrMazikaSingerScreen, self.provider)
        elif itype == "categories":
            self.session.open(MrMazikaCategoriesScreen, self.provider)
        elif itype == "last_albums":
            self.session.open(AlbumatyLastAlbumsScreen,
                              self.provider, item["url"])
        elif itype == "last_songs":
            self.session.open(AlbumatyLastSongsScreen,
                              self.provider, item["url"])


class MrMazikaCategoriesScreen(MyhitsBrowserBase):
    def __init__(self, session, provider):
        self.provider = provider
        self.item_type = "categories"
        MyhitsBrowserBase.__init__(
            self, session, "%s Categories" % provider.name, [], "Loading categories...")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            cats = self.provider.get_categories()
            self.setItems(cats)
        except Exception as err:
            self.session.open(MessageBox, str(err), MessageBox.TYPE_ERROR)

    def openItem(self, item):
        url = item.get("url", "")
        if "/cat/" in url:
            self.session.open(MrMazikaCategorySingersScreen, self.provider, item)
        elif "/singer/" in url:
            self.session.open(MrMazikaAlbumScreen, self.provider, item)
        else:
            self.session.open(AlbumatyLastSongsScreen, self.provider, url)


class MrMazikaCategorySingersScreen(MyhitsBrowserBase):
    def __init__(self, session, provider, category):
        self.provider = provider
        self.category = category
        self.item_type = "singers"
        MyhitsBrowserBase.__init__(
            self, session, category.get("name", "Singers"), [], "Loading singers...")
        self["key_blue"].setText("Toggle FAV")
        self.onFirstExecBegin.append(self.loadData)

    def loadData(self):
        try:
            singers = self.provider.get_singers(self.category.get("url"))
            self.setItems(singers)
        except Exception as err:
            self.session.open(MessageBox, str(err), MessageBox.TYPE_ERROR)

    def openItem(self, item):
        self.session.open(MrMazikaAlbumScreen, self.provider, item)


class MainCategoriesScreen(MyhitsBrowserBase):
    def __init__(self, session):
        items = []
        for p in SITE_PROVIDERS:
            items.append({"name": "%s Categories" % p.name, "provider": p})
        MyhitsBrowserBase.__init__(
            self, session, "Categories", items, "Choose a provider")

    def openItem(self, item):
        provider = item.get("provider")
        if provider.name == "Albumaty":
            self.session.open(AlbumatyCategoriesScreen, provider)
        elif provider.name == "MrMazika":
            self.session.open(MrMazikaCategoriesScreen, provider)
        else:
            cat_screen = PROVIDER_CATEGORY_SCREENS.get(provider.name)
            if cat_screen:
                self.session.open(cat_screen, provider)


PROVIDER_SINGER_SCREENS = {
    "Albumaty": AlbumatyMenuScreen,
    "MrMazika": MrMazikaMenuScreen,
}
PROVIDER_ALBUM_SCREENS = {
    "Albumaty": AlbumatyAlbumScreen,
    "MrMazika": MrMazikaAlbumScreen,
}
PROVIDER_SONG_SCREENS = {
    "Albumaty": AlbumatySongScreen,
    "MrMazika": MrMazikaSongScreen,
}
PROVIDER_CATEGORY_SCREENS = {
    "Albumaty": AlbumatyCategoriesScreen,
    "MrMazika": MrMazikaCategoriesScreen,
}


if FileList is not None and StaticText is not None:
    class FolderSelect(MyhitsBrowserBase):
        def __init__(self, session, current_dir):
            self.current_dir = current_dir if current_dir and os.path.exists(
                current_dir) else "/"
            self.item_type = "folder"

            MyhitsBrowserBase.__init__(
                self, session, "Select Folder", [], "Choose folder")
            self.skin = scale_skin(SKIN_FOLDER_SELECT)

            self["key_green"].setText("Select")
            self["key_red"].setText("Cancel")
            self["key_yellow"].setText("")
            self["key_blue"].setText("")
            self["key_menu"].setText("")

            self.onFirstExecBegin.append(self.loadData)

        def loadData(self):
            res = [{"name": "<Parent Directory>", "path": os.path.dirname(
                self.current_dir) if self.current_dir != "/" else "/"}]
            try:
                dirs = [d for d in os.listdir(self.current_dir) if os.path.isdir(
                    os.path.join(self.current_dir, d))]
                for d in sorted(dirs, key=lambda s: s.lower()):
                    res.append(
                        {"name": d, "path": os.path.join(self.current_dir, d)})
            except Exception:
                pass

            self.setItems(res)
            self["status"].setText("Path: %s" % self.current_dir)

        def openItem(self, item):
            self.current_dir = item["path"]
            self.loadData()

        def keyGreen(self):
            self.close(self.current_dir)
else:
    class FolderSelect(Screen):
        def __init__(self, session, current_dir):
            Screen.__init__(self, session)
            self.current_dir = current_dir

        def select(self): self.close(None)
        def cancel(self): self.close(None)


class MyhitsSettingsScreen(Screen, ConfigListScreen):
    def __init__(self, session):
        self.skin = scale_skin(SKIN_SETTINGS)
        Screen.__init__(self, session)

        self["plugin_info"] = Label("%s v%s" % (PLUGIN_NAME, PLUGIN_VERSION))
        self["page_info"] = Label("")
        self["title"] = Label("MyHits Settings")

        self["key_red"] = Label("Cancel")
        self["key_green"] = Label("Save")
        self["key_yellow"] = Label("")
        self["key_yellow_bg"] = Label("")
        self["key_blue"] = Label("Clear Cache")

        detect_external_storage()

        # 1. Define ALL entries first
        self.path_entry = getConfigListEntry(
            "Storage path", config.plugins.myhits.storage_path)
        self.fetch_entry = getConfigListEntry(
            "Fetch Songs Links", config.plugins.myhits.fetch_links)
        self.cd_speed_entry = getConfigListEntry(
            "CD Rotation Speed", config.plugins.myhits.cd_speed)
        self.font_entry = getConfigListEntry(
            "Menu Font", config.plugins.myhits.font)
        self.local_dir_entry = getConfigListEntry(
            "Local Music Folder", config.plugins.myhits.local_folder)

        # 2. Add them to the entries list
        entries = [
            getConfigListEntry("Player type", config.plugins.myhits.player),
            getConfigListEntry("Cache TTL", config.plugins.myhits.cache_ttl),
            self.cd_speed_entry,
            self.font_entry,
            self.path_entry,
            self.local_dir_entry,
            self.fetch_entry,
        ]
        ConfigListScreen.__init__(self, entries, session=session)

        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions", "DirectionActions"],
            {
                "cancel": self.keyCancel, "red": self.keyCancel,
                "save": self.keySave, "green": self.keySave,
                "ok": self.keyOK, "yellow": self.keyBrowse,
                "blue": self.keyClearCache,
                "up": self.goUp, "down": self.goDown
            }, -1
        )

        if hasattr(self["config"], "onSelectionChanged"):
            self["config"].onSelectionChanged.append(self.updateButtons)
            self["config"].onSelectionChanged.append(self.updatePageInfo)

        self.onLayoutFinish.append(self.updateButtons)
        self.onLayoutFinish.append(self.updatePageInfo)

    def goUp(self):
        self["config"].instance.moveSelection(self["config"].instance.moveUp)
        self.updateButtons()
        self.updatePageInfo()

    def goDown(self):
        self["config"].instance.moveSelection(self["config"].instance.moveDown)
        self.updateButtons()
        self.updatePageInfo()

    def updatePageInfo(self):
        try:
            total_items = len(self["config"].list)
            if total_items == 0:
                self["page_info"].setText("Page 0 of 0")
                return
            items_per_page = 7
            total_pages = int(math.ceil(total_items / float(items_per_page)))
            idx = self["config"].getCurrentIndex()
            current_page = (idx // items_per_page) + 1
            self["page_info"].setText("Page %d of %d" %
                                      (current_page, total_pages))
        except Exception:
            pass

    def updateButtons(self):
        current = self.currentConfig()
        if current in (self.path_entry, getattr(self, "local_dir_entry", None)):
            self["key_yellow"].setText("Browse")
            self["key_yellow_bg"].show()
        else:
            self["key_yellow"].setText("")
            self["key_yellow_bg"].hide()

    def currentConfig(self):
        try:
            return self["config"].getCurrent()
        except Exception:
            return None

    def keyOK(self):
        if self.currentConfig() in (self.path_entry, getattr(self, "local_dir_entry", None)):
            self.keyBrowse()
        else:
            ConfigListScreen.keyRight(self)

    def keyBrowse(self):
        current = self.currentConfig()
        if current == self.path_entry:
            start_dir = config.plugins.myhits.storage_path.value or "/tmp/MyHits"
            self.session.openWithCallback(
                self.pathSelected, FolderSelect, start_dir)
        elif current == getattr(self, "local_dir_entry", None):
            start_dir = config.plugins.myhits.local_folder.value or "/media/hdd"
            self.session.openWithCallback(
                self.localPathSelected, FolderSelect, start_dir)

    def pathSelected(self, path=None):
        if not path:
            return
        config.plugins.myhits.storage_path.value = path
        ensure_storage_dirs()
        try:
            self["config"].invalidate(self.path_entry)
        except Exception:
            pass

    def localPathSelected(self, path=None):
        if not path:
            return
        config.plugins.myhits.local_folder.value = path
        try:
            self["config"].invalidate(self.local_dir_entry)
        except Exception:
            pass

    def keySave(self):
        for item in self["config"].list:
            item[1].save()
        self.close(True)

    def keyCancel(self):
        for item in self["config"].list:
            item[1].cancel()
        self.close(False)

    def keyClearCache(self):
        clear_cache()
        self.session.open(MessageBox, "Cache cleared.", MessageBox.TYPE_INFO)


class LocalMusicScreen(MyhitsBrowserBase):
    def __init__(self, session):
        self.item_type = "songs"
        MyhitsBrowserBase.__init__(
            self, session, "Local Music Files", [], "Scanning local files...")
        self["key_green"].setText("Play")
        self["key_blue"].setText("")
        self.enableMenu(True, "Menu")
        self.scanned_items = []

        if eTimer is not None:
            self.scan_timer = eTimer()
            try:
                self.scan_timer.timeout.connect(self._populateList)
            except AttributeError:
                self.scan_timer.callback.append(self._populateList)

        self.onFirstExecBegin.append(self.startScan)

    def startScan(self):
        threading.Thread(target=self._scanFiles, daemon=True).start()

    def _scanFiles(self):
        folder = config.plugins.myhits.local_folder.value
        items = []
        if os.path.isdir(folder):
            for root, dirs, files in os.walk(folder):
                for f in files:
                    if f.lower().endswith(('.mp3', '.flac', '.wav', '.m4a', '.ogg', '.aac')):
                        name = os.path.splitext(f)[0]
                        items.append({
                            "name": name,
                            "url": os.path.join(root, f),
                            "is_local": True,
                            "singer": {"name": "Local Storage", "url": ""},
                            "album": {"name": os.path.basename(root), "url": ""}
                        })
        self.scanned_items = sorted(items, key=lambda x: x["name"].lower())
        if hasattr(self, "scan_timer") and self.scan_timer is not None:
            try:
                self.scan_timer.start(100, True)
            except Exception:
                pass
        else:
            self._populateList()

    def _populateList(self):
        self.setItems(self.scanned_items)
        self["status"].setText("%d file(s) found" % len(self.scanned_items))

    def keyMenu(self):
        if not self.getCurrentItem() or ChoiceBox is None:
            return
        menu_items = [("Send local file to Bouquet", "fav_song")]
        self.session.openWithCallback(
            self.menuCallback, ChoiceBox, title="Local File Actions", list=menu_items)

    def menuCallback(self, answer):
        if not answer:
            return
        choice = answer[1] if isinstance(
            answer, (list, tuple)) and len(answer) > 1 else answer
        action = choice[1] if isinstance(choice, (list, tuple)) else choice

        if action == "fav_song":
            item = self.getCurrentItem()
            if item:
                ok, msg = add_service_to_singer_bouquet(
                    "Local Music", item.get("name", "Song"), item["url"])
                self.session.open(
                    MessageBox, msg, MessageBox.TYPE_INFO if ok else MessageBox.TYPE_ERROR)

    def openItem(self, item):
        try:
            current = self.getCurrentItem()
            index = self.filtered_items.index(
                current) if current in self.filtered_items else 0
            self.session.open(MyhitsPlayerScreen, None,
                              current["singer"], current["album"], self.filtered_items, index)
        except Exception as err:
            self.session.open(MessageBox, "Failed to play:\n%s" %
                              err, MessageBox.TYPE_ERROR)
