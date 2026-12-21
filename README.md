<h1 align="center">IPK Maker for Enigma2</h1>

<p align="center">
  <img src="usr/lib/enigma2/python/Plugins/Extensions/IPKMaker/plugin.png" height="80">
</p>

![Version](https://img.shields.io/badge/version-1.0-blue)
![Python](https://img.shields.io/badge/Python3-only-orange.svg)
![Skin](https://img.shields.io/badge/skin-HD%20%7C%20FHD%20%7C%20WQHD-9cf)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

**IPK Maker** builds, installs, unpacks, repacks and removes `.ipk` packages **directly on the Enigma2 receiver**,
with the remote control. No PC, no `ar`, no `opkg-build`: the package engine is pure Python.

## Features

- **Build IPK** from:
  - a plugin folder (e.g. `/usr/lib/enigma2/python/Plugins/Extensions/MyPlugin`): *Destination on STB* is `/`
    and the full path inside the ipk is rebuilt automatically;
  - a GitHub repository tree (`CONTROL/` + `usr/...`): only the system folders go into the package
    (README, LICENSE, installer.sh, `.bb`, `.github` stay out);
  - an existing `.ipk` (unpacked to edit it) or an installed package.
- All `control` fields: Package, Version, Description, Maintainer, Architecture (full list or your own),
  Section, Priority, License (list or your own), OE, Source, Homepage, Depends, Recommends, Conflicts,
  Replaces, Provides, Conffiles. Live control preview and content check.
- **Scripts** preinst / postinst / prerm / postrm: ON/OFF switch (postrm ON by default), line editor with
  the image's virtual keyboard, several **templates** per type in `scripts/`. A package already installed on
  the box gives its own scripts (from `/var/lib/opkg/info`).
- **Repository write-back**: after a build from a repository, `CONTROL/control`, the enabled scripts and the
  `.bb` recipe are written there (an existing `.bb` only gets the new version).
- **Install / Unpack**: `.ipk` and `.tar.gz` from `/tmp`, USB and HDD, several at once, forced install,
  dependency check against the installed packages and the feeds.
- **Repack** an installed package (backup) and **Remove** it (optionally with the leftover plugin folder).
- **Local feed**: `Packages` and `Packages.gz` for a folder of `.ipk` files.
- Hybrid skin HD / FHD / WQHD, INFO help on every screen, debug log for error reports.
- English source, translations via gettext (`locale/`).

## Installation

```
opkg install /tmp/enigma2-plugin-extensions-ipkmaker_1.0_all.ipk
```

Then restart the Enigma2 GUI. IPK Maker is in the Plugins menu and in the Extensions menu (BLUE).

## Script templates

`usr/lib/enigma2/python/Plugins/Extensions/IPKMaker/scripts/<type>/*.sh` - line 2 `# @title: ...` is the name
shown in the menu. Placeholders: `{PLUGIN_DIR}`, `{PLUGIN_NAME}`, `{PLUGIN_LOWER}`, `{PACKAGE}`, `{VERSION}`,
`{MAINTAINER}`. Your own templates go in `/etc/enigma2/ipkmaker/scripts/<type>/` and survive updates.

## Reporting a problem

Settings > Debug log = Yes, repeat the action, then send `/tmp/ipkmaker_debug.log`.

## Credits

Coded by **Lululla**.
