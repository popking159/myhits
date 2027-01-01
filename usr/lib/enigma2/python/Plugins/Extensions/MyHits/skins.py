import os
import re

from .config import FONT_DIR, IMG_DIR, config

try:
    from enigma import getDesktop  # type: ignore
    screenWidth = getDesktop(0).size().width() if getDesktop is not None else 1280
except Exception:
    screenWidth = 1280

try:
    from enigma import addFont  # type: ignore
except Exception:
    addFont = None

try:
    from enigma import getFontFaces  # type: ignore
except Exception:
    getFontFaces = None

PLUGIN_FONTS = (
    ("Almarai", "almarai.ttf"),
    ("NeoSans", "neo_sans_arabic.ttf"),
    ("JfFlat", "jf_flat_regular.ttf"),
)


def register_fonts():
    """Register all bundled MyHits fonts into Enigma2 without replacing system fonts."""
    if addFont is None:
        return

    try:
        loaded = set(getFontFaces()) if getFontFaces is not None else set()
    except Exception:
        loaded = set()

    for font_name, filename in PLUGIN_FONTS:
        if font_name in loaded:
            continue
        font_path = os.path.join(FONT_DIR, filename)
        if not os.path.isfile(font_path):
            continue
        try:
            addFont(font_path, font_name, 100, 0)
        except TypeError:
            try:
                addFont(font_path, font_name, 100, False, 0)
            except Exception:
                pass
        except Exception:
            pass


def get_selected_font():
    """Ensure bundled fonts are registered and return a valid registered font name."""
    register_fonts()
    try:
        selected_font = config.plugins.myhits.font.value
    except Exception:
        selected_font = "Almarai"

    if getFontFaces is not None:
        try:
            loaded = set(getFontFaces())
            if loaded:
                if selected_font in loaded:
                    return selected_font
                if "Almarai" in loaded:
                    return "Almarai"
                if "Regular" in loaded:
                    return "Regular"
        except Exception:
            pass
    return selected_font or "Almarai"


register_fonts()

if screenWidth >= 2560:
    SKIN_SCALE = 2.0
    RES_SUFFIX = "_wqhd"
else:
    SKIN_SCALE = 1.5
    RES_SUFFIX = "_fhd"

PLUGIN_LOGO = os.path.join(IMG_DIR, "myhits%s_logo.png" % RES_SUFFIX)
PLUGIN_IMAGE = os.path.join(IMG_DIR, "myhits%s_image.png" % RES_SUFFIX)
CARD_BG_PATH = "/usr/lib/enigma2/python/Plugins/Extensions/MyHits/img/card_bg%s.png" % RES_SUFFIX


def scale_int(val):
    return int(round(float(val) * SKIN_SCALE))


def scale_skin(skin_xml):
    if not skin_xml:
        return skin_xml

    # Inject Images
    res = skin_xml.replace("{LOGO_PATH}", PLUGIN_LOGO)
    res = res.replace("{IMAGE_PATH}", PLUGIN_IMAGE)
    res = res.replace("{CARD_BG_PATH}", CARD_BG_PATH)

    # Dynamically inject the user's selected font choice across the entire XML
    selected_font = get_selected_font()
    res = res.replace("Almarai", selected_font)

    if SKIN_SCALE == 1.0:
        return res

    def scale_coords(match):
        attr = match.group(1)
        coords = match.group(2).split(',')
        scaled = [
            str(int(round(float(x.strip()) * SKIN_SCALE)))
            if (x.strip().isdigit() or x.strip().lstrip('-').isdigit())
            else x.strip()
            for x in coords
        ]
        return '%s="%s"' % (attr, ",".join(scaled))

    def scale_font(match):
        return '%s="%s;%d"' % (match.group(1), match.group(2), int(round(float(match.group(3)) * SKIN_SCALE)))

    res = re.sub(r'(size|position)="([^"]+)"', scale_coords, res)
    res = re.sub(r'(font|valueFont)="([^;]+);([0-9]+)"', scale_font, res)
    res = re.sub(r'(itemHeight)="([0-9]+)"', lambda m: '%s="%d"' %
                 (m.group(1), scale_int(m.group(2))), res)
    res = re.sub(r'(cornerRadius)="([0-9]+)"', lambda m: '%s="%d"' %
                 (m.group(1), scale_int(m.group(2))), res)
    return res


# --- Spectrum Equalizer Color Palette (20 bands) ---
EQ_COLORS = [
    "#8000ffff", "#8000e5ff", "#8000bfff", "#801e90ff", "#804169e1",
    "#806a5acd", "#808a2be2", "#809932cc", "#80ba55d3", "#80da70d6",
    "#80ff1493", "#80ff007f", "#80ff3366", "#80ff4500", "#80ff8c00",
    "#80ffa500", "#80ffd700", "#80adff2f", "#8000ff7f", "#8000f5d4",
]

SKIN_PLAYER = """
<screen name="MyhitsPlayerScreen" position="0,0" size="1280,720" flags="wfNoBorder" backgroundColor="#00050b14">
"""
for i in range(20):
    color = EQ_COLORS[i % len(EQ_COLORS)]
    SKIN_PLAYER += '    <widget name="eq_bar_%d" position="%d,540" size="30,10" backgroundColor="%s" zPosition="1" />\n' % (
        i, 140 + i*50, color)

SKIN_PLAYER += """
    <widget name="cd_art" position="80,100" size="300,300" zPosition="5" alphatest="on" cornerRadius="150" />

    <widget name="title_label" position="420,120" size="780,60" font="Almarai;45" halign="left" valign="center" transparent="1" foregroundColor="#ffffff" zPosition="5" />
    <widget name="artist_label" position="420,190" size="780,40" font="Almarai;30" halign="left" valign="center" transparent="1" foregroundColor="#aaaaaa" zPosition="5" />

    <widget name="status" position="420,250" size="560,30" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#00ffcc" zPosition="5" />
    <widget name="repeat_label" position="1000,250" size="200,30" font="Almarai;24" halign="right" valign="center" transparent="1" foregroundColor="#f9a825" zPosition="5" />
    <widget name="hint_label" position="420,285" size="780,24" font="Almarai;20" halign="left" valign="center" transparent="1" foregroundColor="#888888" zPosition="5" />

    <widget name="progress" position="420,330" size="780,14" zPosition="6" backgroundColor="#00000000" foregroundColor="#001c90ff" />
    <eLabel name="" position="420,329" size="780,16" backgroundColor="#00a5a5a5" zPosition="5" />

    <widget name="position_label" position="420,360" size="200,30" font="Almarai;26" halign="left" valign="center" transparent="1" zPosition="5" />
    <widget name="duration_label" position="710,360" size="200,30" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <widget name="bitrate_label" position="1000,360" size="200,30" font="Almarai;26" halign="right" valign="center" transparent="1" zPosition="5" />

    <widget name="key_red" position="100,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="100,645" size="220,6" backgroundColor="#b71c1c" zPosition="5" />

    <widget name="key_green" position="370,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="370,645" size="220,6" backgroundColor="#1b5e20" zPosition="5" />

    <widget name="key_yellow" position="640,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="640,645" size="220,6" backgroundColor="#f9a825" zPosition="5" />

    <widget name="key_blue" position="910,600" size="220,40" font="Almarai;26" halign="center" valign="center" transparent="1" zPosition="5" />
    <eLabel name="" position="910,645" size="220,6" backgroundColor="#0d47a1" zPosition="5" />
</screen>
"""

SKIN_DOWNLOAD_MANAGER = """
<screen name="DownloadManagerScreen" position="center,center" size="800,330" title="Downloading...">
    <widget name="label" position="20,20" size="760,40" font="Almarai;26" halign="center" valign="center" />
    <widget name="current_song" position="20,70" size="760,30" font="Almarai;22" halign="center" valign="center" />
    <widget name="song_count" position="20,105" size="760,26" font="Almarai;22" halign="center" valign="center" />
    <widget name="bitrate_label" position="20,136" size="760,24" font="Almarai;22" halign="center" valign="center" />
    <widget name="progress" position="20,170" size="760,26" backgroundColor="#00000000" foregroundColor="#0000ff00" />
    <widget name="progress_text" position="20,203" size="760,26" font="Almarai;22" halign="center" valign="center" />
    <widget name="key_red" position="300,260" size="200,32" font="Almarai;24" halign="center" valign="center" />
</screen>
"""

# --- ADD THESE BELOW YOUR EXISTING SKIN_PLAYER ---

SKIN_BROWSER = """
<screen name="MyhitsBrowserBase" position="center,center" size="1100,630" title="MyHits Browser" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,10" size="350,35" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,50" size="350,30" font="Almarai;22" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="status" position="380,50" size="360,30" font="Almarai;22" halign="right" valign="center" transparent="1" foregroundColor="#8a9ea8" />

    <widget name="title" position="750,10" size="330,70" font="Almarai;28" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <!-- Exactly 7 Items Fit in 420 height (60 per item) -->
    <widget name="list" position="20,90" size="720,420" scrollbarMode="showNever" itemHeight="60" font="Almarai;30" valign="center" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />

    <!-- Perfect Rectangular Right Panel Image -->
    <ePixmap position="750,90" size="330,420" pixmap="{IMAGE_PATH}" alphatest="on" />

    <widget name="key_red" position="20,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="160,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="190,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="190,596" size="160,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="360,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="360,596" size="160,6" backgroundColor="#f9a825" />
    <widget name="key_blue" position="530,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="530,596" size="160,6" backgroundColor="#0d47a1" />
    <widget name="key_menu" position="750,560" size="330,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
</screen>
"""

SKIN_ALBUM_SCREEN = """
<screen name="MyhitsAlbumScreen" position="center,center" size="1100,630" title="MyHits Browser" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,10" size="350,35" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,50" size="350,30" font="Almarai;22" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="status" position="380,50" size="360,30" font="Almarai;22" halign="right" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="title" position="750,10" size="330,70" font="Almarai;28" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <!-- Exactly 7 Items -->
    <widget name="list" position="20,90" size="720,420" scrollbarMode="showNever" itemHeight="60" font="Almarai;30" valign="center" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />

    <!-- Right Panel Artworks -->
    <widget name="singer_art" position="835,90" size="160,160" zPosition="2" alphatest="on" scale="1" cornerRadius="80" />
    <widget name="singer_label" position="750,260" size="330,30" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="album_art" position="835,310" size="160,160" zPosition="2" alphatest="on" scale="1" cornerRadius="20" />
    <widget name="album_label" position="750,480" size="330,30" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="key_red" position="20,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="160,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="190,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="190,596" size="160,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="360,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="360,596" size="160,6" backgroundColor="#f9a825" />
    <widget name="key_blue" position="530,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="530,596" size="160,6" backgroundColor="#0d47a1" />
    <widget name="key_menu" position="750,560" size="330,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
</screen>
"""

SKIN_SONG_SCREEN = """
<screen name="MyhitsSongScreen" position="center,center" size="1100,630" title="MyHits Browser" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,10" size="350,35" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,50" size="350,30" font="Almarai;22" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="status" position="380,50" size="360,30" font="Almarai;22" halign="right" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="title" position="750,10" size="330,70" font="Almarai;28" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <!-- Exactly 7 Items -->
    <widget name="list" position="20,90" size="720,420" scrollbarMode="showNever" itemHeight="60" font="Almarai;30" valign="center" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />

    <!-- Right Panel Artworks -->
    <widget name="singer_art" position="835,90" size="160,160" zPosition="2" alphatest="on" scale="1" cornerRadius="80" />
    <widget name="singer_label" position="750,260" size="330,30" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="album_art" position="835,310" size="160,160" zPosition="2" alphatest="on" scale="1" cornerRadius="20" />
    <widget name="album_label" position="750,480" size="330,30" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="key_red" position="20,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="160,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="190,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="190,596" size="160,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="360,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="360,596" size="160,6" backgroundColor="#f9a825" />
    <widget name="key_blue" position="530,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="530,596" size="160,6" backgroundColor="#0d47a1" />
    <widget name="key_menu" position="750,560" size="330,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
</screen>
"""

SKIN_SONG_SELECTION = """
<screen name="SongSelectionScreen" position="center,center" size="1100,630" title="Select files" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,10" size="350,35" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,50" size="350,30" font="Almarai;22" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="status" position="380,50" size="360,30" font="Almarai;22" halign="right" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="title" position="750,10" size="330,70" font="Almarai;28" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="songlist" position="20,90" size="720,420" scrollbarMode="showNever" itemHeight="60" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />
    <ePixmap position="750,90" size="330,420" pixmap="{IMAGE_PATH}" alphatest="on" />

    <widget name="key_red" position="20,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="160,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="190,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="190,596" size="160,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="360,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="360,596" size="160,6" backgroundColor="#f9a825" />
    <widget name="key_blue" position="530,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="530,596" size="160,6" backgroundColor="#0d47a1" />
</screen>
"""

SKIN_FOLDER_SELECT = """
<screen position="center,center" size="1100,630" title="Select Folder" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,10" size="350,35" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,50" size="350,30" font="Almarai;22" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="status" position="380,50" size="360,30" font="Almarai;22" halign="right" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="title" position="750,10" size="330,70" font="Almarai;28" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="list" position="20,90" size="720,420" scrollbarMode="showNever" itemHeight="60" font="Almarai;30" valign="center" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />
    <ePixmap position="750,90" size="330,420" pixmap="{IMAGE_PATH}" alphatest="on" />

    <widget name="key_red" position="20,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="160,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="190,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="190,596" size="160,6" backgroundColor="#1b5e20" />
</screen>
"""

SKIN_SETTINGS = """
<screen name="MyhitsSettingsScreen" position="center,center" size="1100,630" title="MyHits Settings" backgroundColor="#1a242d" flags="wfNoBorder">
    <widget name="plugin_info" position="20,10" size="350,35" font="Almarai;24" halign="left" valign="center" transparent="1" foregroundColor="#f9a825" />
    <widget name="page_info" position="20,50" size="350,30" font="Almarai;22" halign="left" valign="center" transparent="1" foregroundColor="#8a9ea8" />
    <widget name="title" position="750,10" size="330,70" font="Almarai;28" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />

    <widget name="config" position="20,90" size="720,420" scrollbarMode="showNever" itemHeight="60" font="Almarai;26" valueFont="Almarai;24" transparent="1" backgroundColor="#1a242d" selectionPixmap="{CARD_BG_PATH}" />
    <ePixmap position="750,90" size="330,420" pixmap="{IMAGE_PATH}" alphatest="on" />

    <widget name="key_red" position="20,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="20,596" size="160,6" backgroundColor="#b71c1c" />
    <widget name="key_green" position="190,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="190,596" size="160,6" backgroundColor="#1b5e20" />
    <widget name="key_yellow" position="360,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <widget name="key_yellow_bg" position="360,596" size="160,6" backgroundColor="#f9a825" />
    <widget name="key_blue" position="530,560" size="160,32" font="Almarai;22" halign="center" valign="center" transparent="1" foregroundColor="#ffffff" />
    <eLabel name="" position="530,596" size="160,6" backgroundColor="#0d47a1" />
</screen>
"""
