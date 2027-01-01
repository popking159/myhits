# MyHits

**MyHits** is a universal pure-Python Enigma2 Arabic music browser and player by **MNASR** — supporting **Python 3.8 through 3.15+** on all Enigma2 receiver architectures with no `.so` compilation or toolchains required.

[![Latest Release](https://img.shields.io/github/v/release/popking159/myhits?label=latest%20release)](https://github.com/popking159/myhits/releases/latest)
[![Release Workflow](https://github.com/popking159/myhits/actions/workflows/release.yml/badge.svg)](https://github.com/popking159/myhits/actions/workflows/release.yml)

---

## Features

- **Multiple Online Providers**: Browse singers, albums, latest albums, latest songs, and categories from **Albumaty** and **MrMazika**.
- **Rich Audio Player**: Built-in player with a 20-band spectrum equalizer, rotating CD cover art, progress/bitrate display, and repeat controls.
- **Local Music Browser**: Play local audio files (`.mp3`, `.flac`, `.wav`, `.m4a`, `.ogg`, `.aac`) from USB/HDD with embedded ID3 cover art extraction.
- **Favorites Management**: Save and organize favorite singers, albums, and songs.
- **Batch Downloader**: Multi-select tracks to download directly to external storage with progress tracking and fetched-songs history.
- **Enigma2 Bouquet Integration**: Add online streams or local tracks directly into Enigma2 TV bouquets.
- **Auto FHD & WQHD Scaling**: Automatically adapts UI layout and PNG assets for **1920x1080** and **2560x1440** screens.
- **Reliable Bundled Font Registration**: Registers all 3 bundled fonts (`Almarai`, `NeoSans`, `JfFlat`) safely with 4/5-arg `addFont()` support, automatic re-registration after `clearFonts()` / skin reloads, and `getFontFaces()` fallback so text never disappears.
- **Automatic Online Update Check**: Checks `update.json` and installs updates cleanly via `/bin/sh` from the latest GitHub Release.

---

## Compatibility

| Requirement | Supported |
| :--- | :--- |
| **Package Architecture** | `all` (Universal pure Python) |
| **Receiver Architectures** | `aarch64`, `armv7ahf-neon`, `cortexa15hf-neon-vfpv4`, `mips32el`, and more |
| **Python Versions** | Python **3.8 – 3.15+** (CI-validated on **3.12, 3.13, 3.14, 3.15**) |
| **Supported Images** | OpenATV, OpenPLi, OpenBH, OpenViX, OpenSPA, Egami, PurE2, OpenDroid, DreamOS |
| **Package Managers** | `opkg` & `apt`/`dpkg` |

---

## Installation

### One-Liner Installer (Recommended — Always Fetches Latest Release)

Run via Telnet or SSH on your Enigma2 receiver:

```sh
wget -qO - https://raw.githubusercontent.com/popking159/myhits/main/myinstaller.sh | /bin/sh
```

`myinstaller.sh` resolves the latest release from GitHub Releases, validates the downloaded IPK archive (`!<arch>`) before removing any previous version, cleans up legacy compiled `.so` files from older installs, and installs the universal package.

### Direct Download (Latest Release)

- **Permanent Latest Release IPK:**
  [`enigma2-plugin-extensions-myhits_all.ipk`](https://github.com/popking159/myhits/releases/latest/download/enigma2-plugin-extensions-myhits_all.ipk)
- **All Releases & Changelogs:**
  [GitHub Releases](https://github.com/popking159/myhits/releases)

### Manual Installation

```sh
wget -O /tmp/enigma2-plugin-extensions-myhits_all.ipk \
  https://github.com/popking159/myhits/releases/latest/download/enigma2-plugin-extensions-myhits_all.ipk
opkg install --force-reinstall --force-overwrite /tmp/enigma2-plugin-extensions-myhits_all.ipk
rm -f /tmp/enigma2-plugin-extensions-myhits_all.ipk
```

*(On DreamOS / apt images: `dpkg -i /tmp/enigma2-plugin-extensions-myhits_all.ipk && apt-get install -f -y`)*

Restart Enigma2 (GUI) after installation.

---

## Repository Structure

```text
.
├── .github/workflows/release.yml   # CI/CD: validate (Py 3.12-3.15), build IPK, publish Release
├── scripts/build_ipk.sh            # Universal Architecture:all IPK builder (no toolchains)
├── usr/lib/enigma2/python/Plugins/Extensions/MyHits/
│   ├── *.py                        # Pure-Python plugin source modules
│   ├── user_agents.json            # HTTP User-Agent pool
│   ├── font/                       # Bundled fonts (almarai.ttf, neo_sans_arabic.ttf, jf_flat_regular.ttf)
│   └── img/                        # FHD & WQHD PNG UI assets
├── myinstaller.sh                  # Receiver installer (pulls from latest GitHub Release)
├── update.json                     # Online release manifest
└── README.md
```

---

## Automated Releases (CI/CD Workflow)

Every push to `main` touching plugin sources, `scripts/build_ipk.sh`, `update.json`, `myinstaller.sh`, or `.github/workflows/release.yml` (as well as any `v*` tag or manual `workflow_dispatch`) triggers **Validate, Build IPK & Publish GitHub Release**:

1. Compiles every `.py` module under `usr/lib/enigma2/python/Plugins/Extensions/MyHits` across Python **3.12, 3.13, 3.14, and 3.15** with `SyntaxWarning` treated as an error.
2. Runs AST checks for removed/deprecated Python 3.15 APIs (`removed_stdlib`, `codecs.open()`, `datetime.utcnow()`, `datetime.utcfromtimestamp()`, `getdefaultlocale`, `wrap_socket`, `getargspec`, `isAlive`, control flow inside `finally` / PEP 765) and verifies `plugin.py` `PLUGIN_VERSION` matches `update.json["version"]`.
3. Validates POSIX shell syntax for `myinstaller.sh` and `scripts/build_ipk.sh`.
4. Builds the versioned IPK (`enigma2-plugin-extensions-myhits_<VERSION>_all.ipk`), the stable alias (`enigma2-plugin-extensions-myhits_all.ipk`), and `SHA256SUMS.txt`.
5. Verifies package integrity (required plugin modules, `user_agents.json`, all 3 TTF fonts, PNG assets, and zero `.so`/`.pyc`/`.pyo`/`.c`/`__pycache__`) and creates/updates GitHub Release `v<VERSION>` with full notes, compatibility table, checksums, and latest-release download links.

To build locally on Linux/WSL:

```bash
bash scripts/build_ipk.sh
```

---

## License

GPL-2.0 — Maintained by **MNASR** ([popking159](https://github.com/popking159/myhits)).
