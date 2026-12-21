<h1 align="center">📦 IPK Maker – packages for Enigma2, made on the box

![Version](https://img.shields.io/badge/version-1.0-blue)
[![Enigma2](https://img.shields.io/badge/Enigma2-Plugin-ff6600.svg)](https://www.enigma2.net)
![Python](https://img.shields.io/badge/Python3-only-orange.svg)
![Skin](https://img.shields.io/badge/skin-HD%20%7C%20FHD%20%7C%20WQHD-9cf)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python package](https://github.com/Belfagor2005/IPKMaker/actions/workflows/pylint.yml/badge.svg)](https://github.com/Belfagor2005/IPKMaker/actions/workflows/pylint.yml)
</h1>

<p align="center">
  <a href="https://github.com/Belfagor2005">
    <img src="https://komarev.com/ghpvc/?username=Belfagor2005&label=Repository%20Views&color=blueviolet" alt="Visitors">
  </a>
</p>

<p align="center">
  <a href="https://ko-fi.com/lululla">
    <img src="https://img.shields.io/badge/_-Donate-red.svg?logo=githubsponsors&labelColor=555555&style=for-the-badge" alt="Donate via Ko-fi">
  </a>
  <a href="https://paypal.me/belfagor2005">
    <img src="https://img.shields.io/badge/_-Donate-green.svg?logo=githubsponsors&labelColor=555555&style=for-the-badge" alt="Donate via PayPal">
  </a>
</p>

<p align="center">
  <img src="usr/lib/enigma2/python/Plugins/Extensions/IPKMaker/plugin.png" height="120">
</p>

---

**IPK Maker** builds, installs, unpacks, repacks and removes `.ipk` packages **directly on the Enigma2 receiver**,
with the remote control. No PC, no SSH, no `ar` or `opkg-build`: the package engine is written in pure Python
and runs on the box.

Choose your plugin folder or your GitHub repository, fill in the control fields, switch on the scripts you need
and press GREEN: the `.ipk` is ready, with the right path inside (`/usr/lib/enigma2/python/Plugins/...`).

- Python 3 images: **OpenATV**, **OpenPLi** and derivatives
- Hybrid skin: one master layout scaled to **HD, FHD and WQHD**
- Languages: English source + translations (Italian and more via the translation workflow)

---

## 📸 Screenshots

| Main menu | Build IPK |
|:---:|:---:|
| <img src="screen/main.jpeg" width="420"> | <img src="screen/compile.jpeg" width="420"> |
| **What to package** | **Installed packages** |
| <img src="screen/choice_pakage.jpeg" width="420"> | <img src="screen/list_pakage.jpeg" width="420"> |

---

## ✨ Features

### Build IPK
- Source can be:
  - a **plugin folder** on the box, e.g. `/usr/lib/enigma2/python/Plugins/Extensions/MyPlugin` –
    *Destination on STB* stays `/` and the full path inside the ipk is **rebuilt automatically**
    (shown in green under the destination);
  - a **GitHub repository** (`CONTROL/` + `usr/...`): only the system folders go into the package –
    `README`, `LICENSE`, `installer.sh`, the `.bb` recipe and `.github` stay out;
  - an **existing .ipk** (unpacked to change it and rebuild it);
  - an **installed package** (rebuilt from the opkg data).
- All the **control** fields: Package, Version, Description, Maintainer, Architecture, Section, Priority,
  License, Homepage, OE, Source, Depends, Recommends, Conflicts, Replaces, Provides, Conffiles
- **Architecture**: full list (all, mipsel, mips32el, armv7a/ahf, cortexa7/a9/a15, cortexa53, aarch64, sh4...),
  the box's own one is marked, or type your own
- **License**: GPL, LGPL, AGPL, MIT, BSD, Apache, MPL, Creative Commons... or type your own
- **OE** proposed as 2.0 / 2.5 / 2.6, **Source** filled in with the package name
- **Version**: proposes the last built one +1
- Live **control preview**, content check (files, size, excluded `.pyc` / `__pycache__`, script line endings)
- Already installed on the box? Its **scripts** and empty fields are taken from `/var/lib/opkg/info`
- **Profiles**: save and load all the fields of a package (MENU)

### Scripts
- **preinst / postinst / prerm / postrm** with an ON/OFF switch (postrm ON by default)
- **Line editor** with the image's virtual keyboard, load a `.sh` from the box
- Ready-made **templates**, several for every type:
  - clean install (remove the old plugin folder), clean install keeping the user files, checks + clean install
  - install message, clean `__pycache__` and permissions, check of the missing Python modules,
    restore of the kept files, GUI restart
  - backup of the user files before removal
  - removal of the plugin folder only on a real removal (never on upgrade), with cache and bouquets, simple version
- Your own templates in `/etc/enigma2/ipkmaker/scripts/<type>/` – they survive the plugin updates

### Repository (GitHub)
- After a build from a repository, `CONTROL/control`, the enabled scripts and the **`.bb` recipe** are written
  back into it: an existing `.bb` only gets the new version (`PV`, `PKGV`, `VER`), a missing one is generated
- The old `CONTROL/` is saved in the work folder first

### Install / Unpack
- `.ipk` and `.tar.gz` found in `/tmp`, on USB and HDD – **several at once**
- Normal or **forced** install (reinstall, overwrite, downgrade)
- Before installing: description, version compared with the installed one, **dependencies** checked against
  the installed packages and the **feeds**, file list and scripts
- **Unpack** into a work folder with `CONTROL/`, then open it in Build to change it

### Repack / Remove
- **Repack** any installed package (backup before updating)
- **Remove** with opkg, optionally deleting the plugin folder left behind; forced removal

### More
- **Local feed**: `Packages` and `Packages.gz` for a folder of `.ipk` files
- **Folder browser** with bookmarks (`/tmp`, hdd, usb, Extensions, SystemPlugins, `/etc/enigma2`...)
- **INFO** key on every screen with the help of its keys
- **Debug log** in Settings, for error reports

---

## 📥 Installation

### IPK
Download the latest `.ipk` from the **Releases** page, copy it to `/tmp` and install it:
```bash
opkg install --force-reinstall /tmp/enigma2-plugin-extensions-ipkmaker_*_all.ipk
```

Restart the GUI after the installation. IPK Maker is in the **Plugins** menu and in the **Extensions** menu (BLUE).

---

## 🎮 Keys

| Key | Main menu | Build IPK | Install / Unpack |
|:---:|---|---|---|
| OK | open | edit the row | mark the package |
| 🔴 RED | exit | back | back |
| 🟢 GREEN | open | **build the ipk** | install |
| 🟡 YELLOW | clean `/tmp` | Depends | forced install |
| 🔵 BLUE | settings | scripts | unpack |
| MENU | – | profiles | – |
| INFO | help | help | help |

---

## 🧩 Script templates

`usr/lib/enigma2/python/Plugins/Extensions/IPKMaker/scripts/<type>/*.sh`

Line 2 `# @title: ...` is the name shown in the menu. Placeholders replaced when the package is built:

| Placeholder | Example |
|---|---|
| `{PLUGIN_DIR}` | `/usr/lib/enigma2/python/Plugins/Extensions/MyPlugin` |
| `{PLUGIN_NAME}` | `MyPlugin` |
| `{PLUGIN_LOWER}` | `myplugin` |
| `{PACKAGE}` | `enigma2-plugin-extensions-myplugin` |
| `{VERSION}` | `1.0` |
| `{MAINTAINER}` | `Lululla` |

---

## 🐞 Reporting a problem

Settings → **Debug log** = Yes, repeat the action, then attach `/tmp/ipkmaker_debug.log` and a screenshot
to a new [issue](https://github.com/Belfagor2005/IPKMaker/issues).

---

## 🙏 Credits

- **Coded by:** Lululla
- License: **GPL-3.0**
