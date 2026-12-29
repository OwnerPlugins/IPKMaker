# -*- coding: utf-8 -*-
#
# IPK Maker - build, install, unpack, repack and remove .ipk packages
# directly on the Enigma2 box (Python 3).
#
# Source language: English. Translations: locale/<lang>/LC_MESSAGES/IPKMaker.mo
#
import json
import os
import re
import shutil
import sys
import time
import traceback
from collections import OrderedDict
from shlex import quote

from enigma import (
    getDesktop,
    eTimer,
    eListboxPythonMultiContent,
    gFont,
    RT_HALIGN_LEFT,
    RT_HALIGN_RIGHT,
    RT_HALIGN_CENTER,
    RT_VALIGN_CENTER,
    RT_VALIGN_BOTTOM)
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.MessageBox import MessageBox
from Screens.ChoiceBox import ChoiceBox
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Screens.Console import Console
from Screens.Standby import TryQuitMainloop
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.MenuList import MenuList
from Components.FileList import FileList
from Components.Sources.StaticText import StaticText
from Components.MultiContent import MultiContentEntryText
try:
    from Components.MultiContent import MultiContentEntryPixmapAlphaBlend as PixEntry
except ImportError:
    from Components.MultiContent import MultiContentEntryPixmapAlphaTest as PixEntry
from Tools.LoadPixmap import LoadPixmap

from . import _, __version__, ipkbuilder
from .updater import UpdateNotifier, settings as updates

PLUGIN_NAME = "IPK Maker"
PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
CFG_DIR = "/etc/enigma2/ipkmaker"
SETTINGS_FILE = os.path.join(CFG_DIR, "settings.json")
LAST_FILE = os.path.join(CFG_DIR, "last.json")
PROFILE_DIR = os.path.join(CFG_DIR, "profiles")
LOG_FILE = "/tmp/ipkmaker_debug.log"
WORK_DIR = "/tmp/ipkmaker"
OPKG_INFO_DIRS = ["/var/lib/opkg/info", "/usr/lib/opkg/info", "/var/opkg/info"]
E2_PLUGINS = "/usr/lib/enigma2/python/Plugins"
PLUGINS_BASE = E2_PLUGINS  # where the folder browser starts
SCRIPTS = ipkbuilder.SCRIPT_NAMES
TREE_DIRS = [
    "usr",
    "etc",
    "var",
    "lib",
    "bin",
    "sbin",
    "opt",
    "media",
    "home",
    "srv"]
BOOKMARKS = [
    "/",
    "/tmp",
    "/media/hdd",
    "/media/usb",
    "/media/mmc",
    "/media/net",
    E2_PLUGINS +
    "/Extensions",
    E2_PLUGINS +
    "/SystemPlugins",
    "/etc/enigma2",
    "/usr/share/enigma2"]

# ------------------------------------------------------------------ hybrid skin HD / FHD / WQHD
try:
    F = getDesktop(0).size().width() / 1920.0
except Exception:
    F = 1.0
IMG = os.path.join(PLUGIN_DIR, "images", "wqhd" if F >
                   1.2 else "fhd" if F > 0.75 else "hd")


def S(v):
    return int(round(v * F))


C_TEXT, C_MUTED, C_LIGHT, C_WHITE = 0xe8edf5, 0x8ea3c2, 0xd6e4f7, 0xffffff
C_YELLOW, C_GREEN, C_ORANGE, C_INFO, C_RED = 0xffcc00, 0x5fd38a, 0xffb86b, 0xcfe0f5, 0xff7a7a
C_BOX, C_DARK = 0x0a111e, 0x0e1626

LEFT = RT_HALIGN_LEFT | RT_VALIGN_CENTER
RIGHT = RT_HALIGN_RIGHT | RT_VALIGN_CENTER
CENTER = RT_HALIGN_CENTER | RT_VALIGN_CENTER
BOTTOM = RT_HALIGN_LEFT | RT_VALIGN_BOTTOM
DOT = u"  \u00b7  "


def _scale(skin):
    """Skins are written for 1920x1080 and scaled for HD (1280) and WQHD (2560)."""
    if abs(F - 1.0) < 0.01:
        return skin
    skin = re.sub(r'(position|size)="(\d+),(\d+)"', lambda m: '%s="%d,%d"' %
                  (m.group(1), S(int(m.group(2))), S(int(m.group(3)))), skin)
    return re.sub(r'font="(\w+);(\d+)"', lambda m: 'font="%s;%d"' %
                  (m.group(1), max(13, S(int(m.group(2))))), skin)


def fit(text, width, font):
    """Cuts the text with '...' when it does not fit the width (estimate)."""
    text = (text or "").replace("\n", " ")
    maxc = max(4, int(width / (font * 0.52)))
    return text if len(text) <= maxc else text[:maxc - 3].rstrip() + "..."


def pix(name):
    return LoadPixmap(path=os.path.join(IMG, name + ".png"))


def box(x, y, w, h, fill="#0a111e", border="#23324d"):
    return (
        '<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="1" />'
        '<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="1" />' %
        (x, y, w, h, border, x + 2, y + 2, w - 4, h - 4, fill))


def label(name, x, y, w, h, size, color="#e8edf5", bg="#0e1626", extra=""):
    return (
        '<widget name="%s" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="%s" '
        'backgroundColor="%s" transparent="1" zPosition="3" %s/>' %
        (name, x, y, w, h, size, color, bg, extra))


def caption(name, x, y, w, color="#8ea3c2", size=17):
    return label(name, x, y, w, 28, size, color, "#0a111e")


def frame(name, content, title_x=36):
    """Common window: border, title bar, content area, colour-key bar."""
    keys = ""
    for i, k in enumerate(("red", "green", "yellow", "blue")):
        x = 36 + i * 440
        keys += ('<ePixmap position="%d,934" size="34,34" pixmap="%s/key_%s.png" alphatest="blend" zPosition="2" />'
                 '<widget source="key_%s" render="Label" position="%d,922" size="380,58" font="Regular;26" '
                 'valign="center" foregroundColor="#e8edf5" backgroundColor="#0a111e" transparent="1" zPosition="3" />' %
                 (x, IMG, k, k, x + 50))
    skin = (
        '<screen name="%s" position="center,center" size="1800,1000" flags="wfNoBorder" backgroundColor="#05080f">'
        '<eLabel position="0,0" size="1800,1000" backgroundColor="#23324d" zPosition="0" />'
        '<eLabel position="2,2" size="1796,996" backgroundColor="#0e1626" zPosition="0" />'
        '<eLabel position="2,2" size="1796,76" backgroundColor="#13233d" zPosition="1" />'
        '<eLabel position="2,78" size="1796,2" backgroundColor="#23324d" zPosition="1" />'
        '<widget name="title" position="%d,14" size="840,50" font="Regular;34" foregroundColor="#e8edf5" '
        'backgroundColor="#13233d" transparent="1" zPosition="3" valign="center" />'
        '<widget name="headright" position="880,20" size="884,40" font="Regular;22" halign="right" valign="center" '
        'foregroundColor="#8ea3c2" backgroundColor="#13233d" transparent="1" zPosition="3" />'
        '<eLabel position="2,902" size="1796,2" backgroundColor="#23324d" zPosition="1" />'
        '<eLabel position="2,904" size="1796,94" backgroundColor="#0a111e" zPosition="1" />'
        '%s%s</screen>' %
        (name, title_x, keys, content))
    return _scale(skin)


def list_widget(name, x, y, w, h):
    return (
        '<widget name="%s" position="%d,%d" size="%d,%d" backgroundColor="#0e1626" '
        'backgroundColorSelected="#1e5aa8" foregroundColor="#e8edf5" foregroundColorSelected="#ffffff" '
        'scrollbarMode="showOnDemand" zPosition="2" />' %
        (name, x, y, w, h))


def divider(x):
    return '<eLabel position="%d,80" size="2,822" backgroundColor="#23324d" zPosition="1" />' % x


class Rows(MenuList):
    """Hand-drawn list (MultiContent): each entry is [key, graphic elements...]."""

    def __init__(self, height, fonts):
        MenuList.__init__(self, [], enableWrapAround=False,
                          content=eListboxPythonMultiContent)
        for i, size in enumerate(fonts):
            self.l.setFont(i, gFont("Regular", S(size)))
        self.l.setItemHeight(S(height))

    def key(self):
        cur = self.l.getCurrentSelection()
        return cur[0] if cur else None


def T(
        x,
        y,
        w,
        h,
        text,
        font=0,
        color=C_TEXT,
        sel=C_WHITE,
        flags=LEFT,
        back=None,
        backsel=None):
    kw = dict(
        pos=(
            S(x),
            S(y)),
        size=(
            S(w),
            S(h)),
        font=font,
        flags=flags,
        text=text,
        color=color,
        color_sel=sel)
    if back is not None:
        kw["backcolor"] = back
        kw["backcolor_sel"] = back if backsel is None else backsel
    return MultiContentEntryText(**kw)


def _timer(callback):
    t = eTimer()
    try:
        conn = t.timeout.connect(callback)
    except AttributeError:
        t.callback.append(callback)
        conn = None
    return t, conn


# ------------------------------------------------------------------ debug log

_DEBUG = [None]


def debug_enabled():
    if _DEBUG[0] is None:
        _DEBUG[0] = bool(load_json(SETTINGS_FILE, {}).get("debug", False))
    return _DEBUG[0]


def log(msg):
    if not debug_enabled():
        return
    try:
        with open(LOG_FILE, "a") as f:
            f.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def log_error(where):
    tb = traceback.format_exc()
    print("[IPKMaker] error in %s\n%s" % (where, tb))
    log("ERROR in %s\n%s" % (where, tb))
    return tb.strip().split("\n")[-1]


# ------------------------------------------------------------------ base screen

class StudioScreen(Screen):
    """Base: title, keys, error guard, navigation that skips section rows."""

    def setupBase(self, title, keys):
        self["title"] = Label(title)
        self["headright"] = Label("")
        for k, txt in zip(("red", "green", "yellow", "blue"), keys):
            self["key_" + k] = StaticText(txt)
        self._title = title
        self.onLayoutFinish.append(self._baseLayout)

    def _baseLayout(self):
        self.setTitle(self._title)

    def guard(self, fn):
        """Wraps a handler: an error shows a message (and goes to the debug log) instead of crashing Enigma2."""
        def wrapped(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception:
                last = log_error(
                    "%s.%s" %
                    (self.__class__.__name__, getattr(
                        fn, "__name__", "?")))
                try:
                    self.session.open(
                        MessageBox, _(
                            "Unexpected error:\n%s\n\nEnable the debug log in Settings "
                            "and send %s to report it.") %
                        (last, LOG_FILE), MessageBox.TYPE_ERROR)
                except Exception:
                    pass
        return wrapped

    def actions(self, contexts, mapping, prio=-1):
        # INFO: keys of this screen
        mapping.setdefault("info", self.showHelp)
        self["actions"] = ActionMap(
            contexts +
            ["EPGSelectActions"],
            dict(
                (k,
                 self.guard(v)) for k,
                v in mapping.items()),
            prio)

    def helpRows(self):
        """[(key, what it does)] shown by INFO: each screen gives its own."""
        return []

    def showHelp(self):
        rows = self.helpRows()
        if rows:
            self.session.open(HelpScreen, self._title, rows)

    def openCB(self, callback, screen, *args, **kwargs):
        self.session.openWithCallback(
            self.guard(callback), screen, *args, **kwargs)

    def moveIn(self, lst, delta):
        """Up/down skipping the section rows (key starting with #)."""
        rows = lst.list
        if not rows:
            return
        new = lst.getSelectedIndex()
        while True:
            new += delta
            if new < 0 or new >= len(rows):
                return
            if not str(rows[new][0]).startswith("#"):
                break
        lst.moveToIndex(new)

    def firstSelectable(self, lst):
        for i, row in enumerate(lst.list):
            if not str(row[0]).startswith("#"):
                lst.moveToIndex(i)
                return

    def message(self, text, kind=MessageBox.TYPE_INFO, timeout=-1):
        self.session.open(MessageBox, text, kind, timeout=timeout)

    def askRestart(self):
        self.openCB(
            lambda yes: yes and self.session.open(
                TryQuitMainloop,
                3),
            MessageBox,
            _("Restart the Enigma2 GUI now?"),
            MessageBox.TYPE_YESNO)


# ------------------------------------------------------------------ box data

def _read(path):
    try:
        with open(path, "rb") as f:
            return ipkbuilder.normalize_newlines(f.read())
    except (IOError, OSError):
        return ""


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(data, f, indent=1)
    except Exception as e:
        print("[IPKMaker] save failed:", path, e)


def _default_outdir():
    for p in ("/media/hdd", "/media/usb"):
        if os.path.ismount(p):
            return p + "/ipk"
    return "/tmp"


def settings():
    s = load_json(SETTINGS_FILE, {})
    s.setdefault("outdir", _default_outdir())
    s.setdefault("maintainer", "")
    s.setdefault("nopyc", True)
    s.setdefault("debug", False)
    s.setdefault("writeback", True)
    s.setdefault("history", {})
    s.setdefault("recent", [])
    return s


def info_dir():
    for d in OPKG_INFO_DIRS:
        if os.path.isdir(d):
            return d
    return OPKG_INFO_DIRS[0]


def installed_packages():
    """{name: info folder} of the installed packages."""
    found = {}
    for d in OPKG_INFO_DIRS:
        try:
            for f in os.listdir(d):
                if f.endswith(".control") and f[:-8] not in found:
                    found[f[:-8]] = d
        except OSError:
            pass
    return found


def installed_control(name):
    d = installed_packages().get(name)
    if not d:
        return None
    return ipkbuilder.parse_control(_read(os.path.join(d, name + ".control")))


def load_installed(name):
    base = os.path.join(installed_packages()[name], name)
    fields = ipkbuilder.parse_control(_read(base + ".control"))
    scripts = dict((s, _read(base + "." + s)) for s in SCRIPTS)
    files = [line.split("\t")[0].strip()
             for line in _read(base + ".list").split("\n")]
    files = [f for f in files if f]
    conffiles = [line.split()[0] for line in _read(
        base + ".conffiles").split("\n") if line.strip()]
    return fields, scripts, files, conffiles


def plugin_dir_of(files):
    m = re.search(
        r"(/usr/lib/enigma2/python/Plugins/\w+/[^/]+)/",
        "\n".join(files) + "\n")
    return m.group(1) if m else ""


_ARCHS_CACHE = []


def box_archs():
    if not _ARCHS_CACHE:
        try:
            for name in os.listdir("/etc/opkg"):
                if name.endswith(".conf"):
                    for line in _read(
                        os.path.join(
                            "/etc/opkg",
                            name)).split("\n"):
                        p = line.split()
                        if len(
                                p) >= 2 and p[0] == "arch" and p[1] not in _ARCHS_CACHE:
                            _ARCHS_CACHE.append(p[1])
        except OSError:
            pass
    return _ARCHS_CACHE


def box_arch():
    best, prio = "", -1
    try:
        for name in os.listdir("/etc/opkg"):
            if name.endswith(".conf"):
                for line in _read(os.path.join("/etc/opkg", name)).split("\n"):
                    p = line.split()
                    if len(p) >= 3 and p[0] == "arch" and p[1] not in (
                            "all", "any", "noarch"):
                        try:
                            if int(p[2]) > prio:
                                best, prio = p[1], int(p[2])
                        except ValueError:
                            pass
    except OSError:
        pass
    return best or "?"


def image_name():
    try:
        from Components.SystemInfo import BoxInfo
        d = BoxInfo.getItem("distro") or ""
        v = BoxInfo.getItem("imageversion") or ""
        if d:
            return ("%s %s" % (d, v)).strip()
    except Exception:
        pass
    txt = _read("/etc/image-version")
    for line in txt.split("\n"):
        if line.lower().startswith(("distro=", "creator=")):
            return line.split("=", 1)[1].strip()
    txt = _read("/etc/issue")
    if txt.strip():
        return txt.split("\n")[0].replace("\\n", "").replace("\\l", "").strip()
    return _("unknown")


def free_space(path):
    try:
        st = os.statvfs(path)
        return ipkbuilder.human_size(st.f_bavail * st.f_frsize)
    except OSError:
        return "?"


_FEED = [None]


def feed_packages():
    """Names of the packages available in the feeds (opkg lists), read once per session."""
    if _FEED[0] is None:
        names = set()
        for d in (
            "/var/lib/opkg/lists",
            "/var/opkg/lists",
                "/usr/lib/opkg/lists"):
            try:
                files = os.listdir(d)
            except OSError:
                continue
            for f in files:
                try:
                    with open(os.path.join(d, f), "rb") as fh:
                        data = fh.read()
                    if data[:2] == b"\x1f\x8b":
                        import gzip
                        data = gzip.decompress(data)
                    for line in data.split(b"\n"):
                        if line.startswith(b"Package: "):
                            names.add(line[9:].strip().decode(
                                "utf-8", "replace"))
                except Exception:
                    pass
        _FEED[0] = names
        log("feeds: %d packages available" % len(names))
    return _FEED[0]


def dep_status(name, have=None):
    """'installed', 'feed', 'missing' or 'unknown' (no opkg lists: run opkg update)."""
    if name in (have if have is not None else installed_packages()):
        return "installed"
    feed = feed_packages()
    if not feed:
        return "unknown"
    return "feed" if name in feed else "missing"


def dep_names(value):
    names = []
    for part in (value or "").split(","):
        alt = part.split("|")[0].strip()
        n = re.split(r"[\s(]", alt)[0] if alt else ""
        if n:
            names.append(n)
    return names


def pair(a, b):
    if not a and not b:
        return _("none")
    return "%s%s%s" % (a or "-", DOT, b or "-")


def split_list(value):
    return [x.strip() for x in (value or "").split(",") if x.strip()]


def plugin_path_parts(path):
    """('Extensions', 'Name') when the path is (or contains) Plugins/<type>/<name>."""
    m = re.search(r"/Plugins/(\w+)/([^/]+)", (path or "") + "/") or \
        re.search(r"/(Extensions|SystemPlugins)/([^/]+)", (path or "") + "/")
    return (m.group(1), m.group(2)) if m else None


def install_path(src, kind=None):
    """Install path on the box, always rebuilt as /usr/lib/enigma2/python/Plugins/<type>/<name>."""
    parts = plugin_path_parts(src)
    name = parts[1] if parts else os.path.basename((src or "").rstrip("/"))
    kind = kind or (parts[0] if parts else "Extensions")
    return "%s/%s/%s" % (E2_PLUGINS, kind, name)


def guess_package(dest):
    parts = plugin_path_parts(dest)
    if not parts:
        return ""
    return ("enigma2-plugin-%s-%s" % parts).lower().replace("_", "-")


def tree_plugin_dir(root):
    """In a repository tree (usr/lib/enigma2/python/Plugins/<type>/<name>) returns that path on the box."""
    base = os.path.join(root, "usr", "lib", "enigma2", "python", "Plugins")
    try:
        for kind in sorted(os.listdir(base)):
            for name in sorted(os.listdir(os.path.join(base, kind))):
                if os.path.isdir(os.path.join(base, kind, name)):
                    return "%s/%s/%s" % (E2_PLUGINS, kind, name)
    except OSError:
        pass
    return ""


def is_tree(path):
    """GitHub repository layout: the folder holds usr/ (or etc/) to be installed in /."""
    return any(os.path.isdir(os.path.join(path, d))
               for d in ("usr", "etc")) and not plugin_path_parts(path)


def bump_version(v):
    m = re.match(r"^(.*?)(\d+)([^\d]*)$", v or "")
    if not m:
        return "1.0"
    return "%s%d%s" % (m.group(1), int(m.group(2)) + 1, m.group(3))


def write_bb(repo, f):
    """Bitbake recipe <package>.bb in the repository root. An existing recipe keeps everything
    and only gets the new version (PV / PKGV / VER); a missing one is generated."""
    name = f.get("Package", "package")
    path = os.path.join(repo, name + ".bb")
    ver = re.sub(r"^\d+:", "", f.get("Version", "1.0"))
    if os.path.isfile(path):
        text = _read(path)
        text = re.sub(r'(?m)^PV\s*=\s*"[^"+]*', 'PV = "%s' % ver, text)
        text = re.sub(r'(?m)^PKGV\s*=\s*"[^"+]*', 'PKGV = "%s' % ver, text)
        text = re.sub(r'(?m)^VER\s*=\s*"[^"]*"', 'VER = "%s"' % ver, text)
    else:
        m = re.search(
            r"github\.com/([^/\s]+)/([^/\s#?]+)",
            f.get(
                "Homepage",
                ""))
        uri = (
            "git://github.com/%s/%s.git;protocol=https;branch=main" %
            (m.group(1),
             m.group(2).replace(
                ".git",
                "")) if m else "git://github.com/OWNER/REPOSITORY.git;protocol=https;branch=main")
        lic = f.get("License", "") or "proprietary"
        lines = [
            'SUMMARY = "%s"' %
            f.get(
                "Description",
                name).replace(
                '"',
                "'"),
            'MAINTAINER = "%s"' %
            f.get(
                "Maintainer",
                "").replace(
                    '"',
                    "'"),
            'SECTION = "%s"' %
            (f.get("Section") or "extra"),
            'PRIORITY = "%s"' %
            (f.get("Priority") or "optional"),
            'LICENSE = "%s"' %
            lic]
        lic_file = os.path.join(repo, "LICENSE")
        if os.path.isfile(lic_file):
            import hashlib
            with open(lic_file, "rb") as fh:
                lines.append(
                    'LIC_FILES_CHKSUM = "file://LICENSE;md5=%s"' %
                    hashlib.md5(
                        fh.read()).hexdigest())
        else:
            lines.append("require conf/license/license-gplv2.inc")
        deps = " ".join(dep_names(f.get("Depends", "")))
        if deps:
            lines.append('RDEPENDS:${PN} = "%s"' % deps)
        recs = " ".join(dep_names(f.get("Recommends", "")))
        if recs:
            lines.append('RRECOMMENDS:${PN} = "%s"' % recs)
        arch_all = f.get("Architecture", "all") in ("all", "noarch")
        dirs = [d for d in TREE_DIRS if os.path.isdir(os.path.join(repo, d))] or [
            "usr"]
        lines += [
            "",
            "inherit %sgitpkgv" %
            ("allarch " if arch_all else ""),
            "",
            'SRCREV = "${AUTOREV}"',
            'PV = "%s+git${SRCPV}"' %
            ver,
            'PKGV = "%s+git${GITPKGV}"' %
            ver,
            'VER = "%s"' %
            ver,
            'PR = "r0"',
            "",
            'SRC_URI = "%s"' %
            uri,
            "",
            'S = "${WORKDIR}/git"',
            "",
            'FILES:${PN} = "%s"' %
            " ".join(
                "/%s/*" %
                d for d in dirs),
            "",
            "do_install() {"]
        lines += [
            "    cp -af --no-preserve=ownership ${S}/%s ${D}/" %
            d for d in dirs]
        lines += ["}", ""]
        text = "\n".join(lines)
    with open(path, "w") as fh:
        fh.write(text)
    return path


def remember_build(package, version, path):
    cfg = settings()
    cfg["history"][package] = version
    cfg["recent"] = [path] + \
        [p for p in cfg.get("recent", []) if p != path][:9]
    save_json(SETTINGS_FILE, cfg)


def unpack_to_work(path):
    name = re.sub(r"(?i)\.ipk$", "", os.path.basename(path))
    dest = os.path.join(WORK_DIR, name)
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    ipkbuilder.unpack_ipk(path, dest)
    log("unpacked %s -> %s" % (path, dest))
    return dest


def engine_error(e):
    """Engine messages are English: translate them line by line."""
    return "\n".join(_(line) for line in str(e).split("\n"))


# ------------------------------------------------------------------ main menu

def MENU():
    return [
        ("build", _("Build IPK"), _("Create a package from a folder on the box"),
         _("Choose a folder (e.g. your plugin in Extensions or your GitHub repository), fill in the control "
           "fields, add dependencies and scripts: GREEN builds the package.")),
        ("install", _("Install IPK"), _("From /tmp, USB or HDD - several files at once"),
         _("Lists the .ipk packages and .tar.gz archives found in /tmp and on the drives. Mark with OK, "
           "GREEN installs, YELLOW forces the install.")),
        ("unpack", _("Unpack IPK"), _("Extract control, scripts and files to edit them"),
         _("Unpacks an .ipk into a work folder with CONTROL/ and the files. From there you can open it in "
           "Build, change it and rebuild the package.")),
        ("repack", _("Repack an installed package"), _("Rebuild the ipk of a plugin already on the box (backup)"),
         _("Rebuilds the package of an installed plugin from the opkg data: files, control and scripts. "
           "Useful as a backup before updating.")),
        ("remove", _("Remove package"), _("Uninstall with opkg and clean leftovers"),
         _("Uninstalls a package with opkg. On request it also deletes the plugin folder left behind "
           "(e.g. .pyc files or settings).")),
        ("feed", _("Local feed"), _("Write Packages and Packages.gz for a folder"),
         _("Writes the Packages / Packages.gz index of a folder of .ipk files, to use it as a personal "
           "opkg feed (e.g. on GitHub).")),
        ("settings", _("Settings"), _("Folders, default maintainer, debug log"),
         _("Folder where the .ipk files are saved, default maintainer for new packages, .pyc exclusion, "
           "debug log for error reports.")),
    ]


ICONS = {
    "build": "compila",
    "install": "installa",
    "unpack": "decompila",
    "repack": "ripacchetta",
    "remove": "rimuovi",
    "feed": "feed",
    "settings": "impostazioni"}


class IPKStudio(StudioScreen):

    def helpRows(self):
        return [("OK / " + _("GREEN"), _("Open the highlighted function")),
                (_("YELLOW"), _("Delete .ipk/.tar.gz files and the work folder from /tmp")),
                (_("BLUE"), _("Settings")),
                (_("RED / EXIT"), _("Close IPK Maker")),
                ("INFO", _("This help"))]

    def __init__(self, session):
        self.skin = frame("IPKStudioMain", (
            '<ePixmap position="24,8" size="150,60" pixmap="%s/logo.png" alphatest="blend" zPosition="2" />' % IMG +
            label("subtitle", 420, 20, 900, 40, 22, "#8ea3c2", "#13233d", 'valign="center" ') +
            '<widget source="global.CurrentTime" render="Label" position="1500,20" size="264,40" font="Regular;26" '
            'halign="right" valign="center" foregroundColor="#8ea3c2" backgroundColor="#13233d" transparent="1" '
            'zPosition="3"><convert type="ClockToText">Default</convert></widget>' +
            list_widget("menu", 2, 94, 1040, 806) + divider(1042) +
            caption("rhead", 1080, 104, 680, "#ffcc00", 20) +
            label("rdesc", 1080, 140, 680, 150, 25, "#d6e4f7") +
            box(1080, 306, 680, 300) + caption("boxhead", 1104, 322, 640) +
            label("boxkeys", 1104, 360, 250, 236, 22, "#8ea3c2", "#0a111e") +
            label("boxvals", 1340, 360, 400, 236, 22, "#e8edf5", "#0a111e", 'halign="right" ') +
            box(1080, 630, 680, 250) + caption("recenthead", 1104, 646, 640) +
            label("recent", 1104, 684, 640, 186, 20, "#cfe0f5", "#0a111e")), title_x=196)
        Screen.__init__(self, session)
        self.setupBase(
            PLUGIN_NAME,
            (_("Exit"),
             _("Open"),
                _("Clean /tmp"),
                _("Settings")))
        self["subtitle"] = Label(
            "v%s%s%s" %
            (__version__, DOT, _("build, install and unpack packages")))
        self["menu"] = Rows(104, (32, 22))
        self["rhead"] = Label("")
        self["rdesc"] = Label("")
        self["boxhead"] = Label(_("THIS BOX"))
        self["boxkeys"] = Label("\n".join([_("Image"), _("Architecture"), _(
            "opkg info"), _("Free /tmp"), _("Output .ipk")]))
        self["boxvals"] = Label("")
        self["recenthead"] = Label(_("LAST BUILT PACKAGES"))
        self["recent"] = Label("")
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions"],
                     {"ok": self.openItem,
                      "cancel": self.close,
                      "red": self.close,
                      "green": self.openItem,
                      "yellow": self.cleanTmp,
                      "blue": self.openSettings,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      })
        self["menu"].onSelectionChanged.append(self.updateRight)
        self.onLayoutFinish.append(self.buildMenu)
        self.onLayoutFinish.append(UpdateNotifier(self).start)
        self.onShown.append(self.refreshInfo)
        log("IPK Maker %s started, desktop factor %.2f, images %s" %
            (__version__, F, IMG))

    def buildMenu(self):
        rows = []
        for key, title, desc, _long in MENU():
            rows.append(
                [
                    key, PixEntry(
                        pos=(
                            S(36), S(24)), size=(
                            S(56), S(56)), png=pix(
                            ICONS[key])), T(
                        118, 12, 880, 46, title, 0), T(
                                118, 58, 880, 34, desc, 1, C_MUTED, C_LIGHT)])
        self["menu"].setList(rows)
        self.updateRight()

    def lineUp(self):
        self["menu"].up()

    def lineDown(self):
        self["menu"].down()

    def updateRight(self):
        key = self["menu"].key()
        for k, title, _d, long in MENU():
            if k == key:
                self["rhead"].setText(title.upper())
                self["rdesc"].setText(long)

    def refreshInfo(self):
        s = settings()
        self["boxvals"].setText("\n".join([
            fit("%s%sPython %s" % (image_name(), DOT, sys.version.split()[0]), 400, 22),
            box_arch(), info_dir(), free_space("/tmp"), fit(s["outdir"], 400, 22)]))
        rec = [os.path.basename(p) for p in s.get("recent", [])[:5]]
        self["recent"].setText("\n".join(fit(r, 640, 20)
                               for r in rec) or _("none"))

    def openItem(self):
        key = self["menu"].key()
        if key == "build":
            self.session.open(BuildScreen)
        elif key in ("install", "unpack"):
            self.session.open(InstallScreen)
        elif key == "repack":
            self.session.open(PackagesScreen, "repack")
        elif key == "remove":
            self.session.open(PackagesScreen, "remove")
        elif key == "feed":
            self.openCB(
                self.feedDir,
                BrowserScreen,
                start=settings()["outdir"],
                mode="dir",
                title=_("Folder with the .ipk files"))
        elif key == "settings":
            self.openSettings()

    def openSettings(self):
        self.session.open(SettingsScreen)

    def feedDir(self, path):
        if not path:
            return
        try:
            n = ipkbuilder.make_index(path)
            log("feed index %s: %d packages" % (path, n))
            self.message(
                _("Packages and Packages.gz written\n%d packages in %s") %
                (n, path))
        except Exception as e:
            log_error("feed")
            self.message(
                _("Error: %s") %
                engine_error(e),
                MessageBox.TYPE_ERROR)

    def cleanTmp(self):
        files = [f for f in os.listdir(
            "/tmp") if f.endswith((".ipk", ".tar.gz", ".tgz"))]
        msg = _("Delete from /tmp:\n- %d packages/archives (.ipk .tar.gz .tgz)\n- the work folder %s ?") % (
            len(files), WORK_DIR)
        self.openCB(
            lambda yes: yes and self.doClean(files),
            MessageBox,
            msg,
            MessageBox.TYPE_YESNO,
            default=False)

    def doClean(self, files):
        for f in files:
            try:
                os.remove(os.path.join("/tmp", f))
            except OSError:
                pass
        shutil.rmtree(WORK_DIR, ignore_errors=True)
        self.refreshInfo()
        self.message(_("Cleaning done."), timeout=3)


# ------------------------------------------------------------------ Build

ARCHS = [
    "all",
    "mipsel",
    "mips32el",
    "mips32el-nf",
    "armv7a",
    "armv7a-neon",
    "armv7ahf",
    "armv7ahf-neon",
    "armv7ahf-vfp-neon",
    "cortexa7hf-vfp",
    "cortexa7hf-neon-vfpv4",
    "cortexa9hf-neon",
    "cortexa15hf-neon-vfpv4",
    "cortexa53",
    "cortexa72",
    "aarch64",
    "arm",
    "arm64",
    "sh4",
    "x86_64",
    "i686",
    "any",
    "noarch"]
LICENSES = [
    "GPL-2.0",
    "GPL-2.0-or-later",
    "GPL-3.0",
    "GPL-3.0-or-later",
    "GPLv2",
    "GPLv3",
    "LGPL-2.1",
    "LGPL-3.0",
    "AGPL-3.0",
    "MIT",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "Apache-2.0",
    "MPL-2.0",
    "CC BY-NC-SA 4.0",
    "CC BY-NC-ND 4.0",
    "Proprietary",
    "Freeware"]
PRIORITIES = ["optional", "standard", "important", "required", "extra"]
SECTIONS = [
    "extra",
    "base",
    "misc",
    "multimedia",
    "network",
    "utils",
    "softcams",
    "picons",
    "settings",
    "skins",
    "libs",
    "python",
    "devel"]
FIELD_MAP = [("package", "Package"), ("version", "Version"), ("description", "Description"),
             ("section", "Section"), ("priority", "Priority"), ("maintainer", "Maintainer"),
             ("arch", "Architecture"), ("license", "License"), ("oe", "OE"), ("homepage", "Homepage"),
             ("source", "Source"), ("depends", "Depends"), ("recommends", "Recommends"),
             ("conflicts", "Conflicts"), ("replaces", "Replaces"), ("provides", "Provides")]
LIST_KEYS = [
    "depends",
    "recommends",
    "conflicts",
    "replaces",
    "provides",
    "conffiles"]
COMBOS = {
    "secpri": (
        "section", "priority"), "lichome": (
            "license", "homepage"), "oesrc": (
                "oe", "source"), "recprov": (
                    "recommends", "provides"), "confrep": (
                        "conflicts", "replaces")}
LABELS = {
    "package": "Package",
    "version": "Version",
    "description": "Description",
    "maintainer": "Maintainer",
    "arch": "Architecture",
    "section": "Section",
    "priority": "Priority",
    "license": "License",
    "homepage": "Homepage",
    "oe": "OE",
    "source": "Source",
    "depends": "Depends",
    "recommends": "Recommends",
    "conflicts": "Conflicts",
    "replaces": "Replaces",
    "provides": "Provides",
    "conffiles": "Conffiles"}


def BUILD_HELP():
    return {
        "src": _("What to package. OK: a folder on the box (your plugin folder or your GitHub repository with "
                 "usr/...), an existing .ipk to edit, or an installed package."),
        "dest": _("Destination on STB: normally / (root). The plugin path inside the ipk is rebuilt "
                  "from the chosen folder: see the green line."),
        "package": _("Package name: only lowercase, digits and . + -  e.g. enigma2-plugin-extensions-myplugin"),
        "version": _("Package version. OK proposes the last built one +1. No spaces or '_'."),
        "description": _("Short description, shown by the plugin managers."),
        "maintainer": _("Author, e.g. Name <mail@domain.com>. The default is set in Settings."),
        "arch": _("'all' for Python-only plugins. For compiled binaries: the box architecture. LEFT/RIGHT "
                  "change it, OK shows the full list or lets you type one."),
        "secpri": _("Section: category in the feed (extra, softcams, picons...). Priority: usually optional."),
        "lichome": _("License (GPL, MIT... or type your own) and project page (e.g. GitHub)."),
        "oesrc": _("OE: the OE version (e.g. 2.0). Source: the package name without the version, filled in "
                   "automatically."),
        "depends": _("Packages installed by opkg before yours. A version is allowed: enigma2 (>= 2.0)"),
        "recprov": _("Recommends: installed when available. Provides: virtual names given by the package."),
        "confrep": _("Conflicts: opkg refuses to install if present. Replaces: packages replaced "
                     "(e.g. an old name of the plugin)."),
        "conffiles": _("Configuration files not overwritten on update. Full paths."),
        "scripts": _("LEFT/RIGHT choose the script, OK: enable/disable, view/edit, back to default. "
                     "preinst/postinst: before/after install, prerm/postrm: before/after removal. "
                     "ON* = custom text."),
    }


class BuildScreen(StudioScreen):

    def helpRows(self):
        return [("OK", _("Edit the highlighted row (folders, lists, choices or the virtual keyboard)")),
                (_("UP / DOWN"), _("Move between the rows")),
                (_("LEFT / RIGHT"), _("Architecture: change it. Scripts: choose the script")),
                (_("GREEN"), _("Build the .ipk in the output folder")),
                (_("YELLOW"), _("Edit Depends")),
                (_("BLUE"), _("Scripts: enable/disable, edit, templates")),
                ("MENU", _("Save / load a profile, clear all fields")),
                (_("RED / EXIT"), _("Back (the fields are kept for next time)")),
                ("ON / OFF / ON*", _("Script included / not included / included with your own text"))]

    def __init__(self, session, preset=None):
        self.skin = frame("IPKStudioBuild",
                          (list_widget("list",
                                       2,
                                       90,
                                       1100,
                                       806) + divider(1102) + label("help",
                                                                    1130,
                                                                    96,
                                                                    640,
                                                                    118,
                                                                    23,
                                                                    "#d6e4f7") + box(1130,
                                                                                     222,
                                                                                     640,
                                                                                     340) + caption("prevhead",
                                                                                                    1152,
                                                                                                    236,
                                                                                                    600) + label("preview",
                                                                                                                 1152,
                                                                                                                 270,
                                                                                                                 600,
                                                                                                                 284,
                                                                                                                 18,
                                                                                                                 "#cfe0f5",
                                                                                                                 "#0a111e") + box(1130,
                                                                                                                                  578,
                                                                                                                                  640,
                                                                                                                                  186) + caption("conthead",
                                                                                                                                                 1152,
                                                                                                                                                 592,
                                                                                                                                                 600) + label("contkeys",
                                                                                                                                                              1152,
                                                                                                                                                              626,
                                                                                                                                                              200,
                                                                                                                                                              130,
                                                                                                                                                              21,
                                                                                                                                                              "#8ea3c2",
                                                                                                                                                              "#0a111e") + label("contvals",
                                                                                                                                                                                 1340,
                                                                                                                                                                                 626,
                                                                                                                                                                                 412,
                                                                                                                                                                                 130,
                                                                                                                                                                                 21,
                                                                                                                                                                                 "#e8edf5",
                                                                                                                                                                                 "#0a111e",
                                                                                                                                                                                 'halign="right" ') + label("output",
                                                                                                                                                                                                            1130,
                                                                                                                                                                                                            778,
                                                                                                                                                                                                            640,
                                                                                                                                                                                                            116,
                                                                                                                                                                                                            19,
                                                                                                                                                                                                            "#ffcc00")))
        Screen.__init__(self, session)
        self.setupBase(
            _("Build IPK"),
            (_("Back"),
             _("Build"),
                _("Dependencies"),
                _("Scripts")))
        self["headright"].setText(
            _("* = required") +
            DOT +
            _("OK = edit") +
            DOT +
            _("MENU = profiles"))
        self["list"] = Rows(40, (24, 20, 17))
        self["help"] = Label("")
        self["prevhead"] = Label(_("CONTROL PREVIEW"))
        self["preview"] = Label("")
        self["conthead"] = Label(_("CONTENT"))
        self["contkeys"] = Label(
            "\n".join([_("Files"), _("Excluded"), _("Checks")]))
        self["contvals"] = Label("")
        self["output"] = Label("")
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions",
                      "MenuActions"],
                     {"ok": self.ok,
                      "cancel": self.exit,
                      "red": self.exit,
                      "green": self.build,
                      "yellow": self.editDepends,
                      "blue": self.chooseScript,
                      "menu": self.menu,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      "left": self.left,
                      "right": self.right,
                      })
        self.cfg = settings()
        self.chip = 1
        self._summaryKey = None
        self._summary = ("", "", "")
        self.resetValues()
        self.loadState(LAST_FILE)
        self.preset = preset
        self["list"].onSelectionChanged.append(self.updatePanel)
        self.onLayoutFinish.append(self.start)

    # ---------------------------------------------------------- state
    def resetValues(self):
        self.v = dict((k, "") for k, _f in FIELD_MAP)
        self.v.update({"src": "",
                       "mode": "folder",
                       "dest": "/",
                       "kind": "",
                       "conffiles": "",
                       "version": "1.0",
                       "arch": "all",
                       "priority": "optional",
                       "section": "extra",
                       "maintainer": self.cfg.get("maintainer",
                                                  "")})
        # custom text ("" = default script)
        self.scripts = dict((s, "") for s in SCRIPTS)
        self.enabled = dict(DEFAULT_ON)
        self.installed_files = []
        self.extra_fields = {}

    def getState(self):
        return {"v": self.v, "scripts": self.scripts, "enabled": self.enabled,
                "installed_files": self.installed_files,
                "extra_fields": self.extra_fields}

    def loadState(self, path):
        d = load_json(path, None)
        if not d or "v" not in d:
            return
        self.v.update(d["v"])
        if self.v.get(
            "dest",
                "/").startswith(E2_PLUGINS):  # old state: full path -> root
            self.v["dest"] = "/"
        self.scripts = dict((s, d.get("scripts", {}).get(s, ""))
                            for s in SCRIPTS)
        self.enabled = dict(
            (s, d.get(
                "enabled", {}).get(
                s, DEFAULT_ON[s])) for s in SCRIPTS)
        self.installed_files = d.get("installed_files", [])
        self.extra_fields = d.get("extra_fields", {})

    def start(self):
        if self.preset:
            kind, value = self.preset
            if kind == "root":
                self.setRootDir(value)
            elif kind == "installed":
                self.setInstalled(value)
        self.refresh()
        self.firstSelectable(self["list"])
        self.updatePanel()

    # ---------------------------------------------------------- rows
    def rowsModel(self):
        v = self.v
        out = [("#s", _("SOURCE"))]
        if v["mode"] == "installed":
            nfiles = len(
                [f for f in self.installed_files if not os.path.isdir(f) or os.path.islink(f)])
            out.append(
                ("src",
                 "* " +
                 _("Installed package"),
                    v["src"].replace(
                     "[installed] ",
                     ""),
                    _("%d files") %
                    nfiles))
        else:
            extra = {
                "root": _("CONTROL found"),
                "tree": _("repository tree")}.get(
                v["mode"],
                "")
            out.append(
                ("src",
                 "* " + _("Folder"),
                    v["src"] or _("press OK to choose"),
                    extra))
            if v["mode"] == "folder":
                root = v["dest"] or "/"
                out.append(("dest", "* " + _("Destination on STB"),
                           root, _("root") if root == "/" else ""))
                out.append(("#d", "->  " + self.finalDest()))
        last = self.cfg["history"].get(v["package"], "")
        mine = box_archs()
        out += [("#p", _("PACKAGE")),
                ("package", "* Package", v["package"], ""),
                ("version", "* Version", v["version"], (_("last built: %s") % last) if last else ""),
                ("description", "* Description", v["description"], ""),
                ("maintainer", "* Maintainer", v["maintainer"], ""),
                ("arch", "* Architecture", "<  %s  >" % v["arch"],
                 _("this box") if v["arch"] in mine and v["arch"] not in ("all", "any", "noarch") else ""),
                ("secpri", "Section / Priority", pair(v["section"], v["priority"]), ""),
                ("lichome", "License / Homepage", pair(v["license"], v["homepage"]), ""),
                ("oesrc", "OE / Source", pair(v["oe"], v["source"]), ""),
                ("#r", _("RELATIONS") + DOT + _("YELLOW")),
                ("depends", "Depends [%d]" % len(split_list(v["depends"])), v["depends"] or _("none"), ""),
                ("recprov", "Recommends / Provides", pair(v["recommends"], v["provides"]), ""),
                ("confrep", "Conflicts / Replaces", pair(v["conflicts"], v["replaces"]), ""),
                ("conffiles", "Conffiles [%d]" % len(split_list(v["conffiles"])), v["conffiles"] or _("none"), ""),
                ("#x", _("SCRIPTS") + DOT + _("BLUE")),
                ("scripts",)]
        return out

    def refresh(self):
        lst = self["list"]
        idx = lst.getSelectedIndex() if lst.list else 0
        selected_key = lst.key()
        entries = []
        for r in self.rowsModel():
            key = r[0]
            # the rebuilt path inside the ipk (not selectable)
            if key == "#d":
                entries.append(
                    [key, T(362, 0, 700, 40, fit(r[1], 700, 20), 1, C_GREEN, C_GREEN)])
            elif key.startswith("#"):
                entries.append(
                    [key, T(32, 6, 1000, 34, r[1], 2, C_YELLOW, C_YELLOW, BOTTOM)])
            elif key == "scripts":
                e = [key]
                for i, s in enumerate(SCRIPTS):
                    on = self.enabled.get(s)
                    txt = "%s  %s" % (
                        s, (_("ON") + ("*" if self.scripts.get(s, "").strip() else "")) if on else _("OFF"))
                    active = (selected_key == "scripts" and i == self.chip)
                    col = C_DARK if active else (C_GREEN if on else C_MUTED)
                    e.append(T(32 + i * 262,
                               3,
                               246,
                               34,
                               txt,
                               1,
                               col,
                               col,
                               CENTER,
                               back=C_BOX,
                               backsel=C_YELLOW if active else C_BOX))
                entries.append(e)
            else:
                text, value, extra = r[1], r[2], r[3]
                vw = 700 - (250 if extra else 0)
                e = [key, T(32, 0, 330, 40, text, 0, C_MUTED, C_WHITE),
                     T(362, 0, vw, 40, fit(value, vw, 24), 0, C_TEXT, C_WHITE)]
                if extra:
                    e.append(T(810, 0, 260, 40, extra,
                             1, C_MUTED, C_LIGHT, RIGHT))
                entries.append(e)
        lst.setList(entries)
        if entries:
            lst.moveToIndex(min(idx, len(entries) - 1))
        self.updatePanel()

    def lineUp(self):
        self.step(-1)

    def lineDown(self):
        self.step(1)

    def step(self, d):
        before = self["list"].key()
        self.moveIn(self["list"], d)
        after = self["list"].key()
        if "scripts" in (before, after) and before != after:
            self.refresh()  # shows/hides the cursor on the script boxes

    def left(self):
        self.side(-1)

    def right(self):
        self.side(1)

    def allArchs(self):
        return ARCHS + [a for a in box_archs() if a not in ARCHS]

    def side(self, d):
        key = self["list"].key()
        if key == "scripts":
            self.chip = (self.chip + d) % len(SCRIPTS)
            self.refresh()
        elif key == "arch":
            archs = self.allArchs()
            i = archs.index(self.v["arch"]) if self.v["arch"] in archs else 0
            self.v["arch"] = archs[(i + d) % len(archs)]
            self.refresh()

    # ---------------------------------------------------------- right panel
    def fields(self):
        f = OrderedDict()
        for k, name in FIELD_MAP:
            f[name] = self.v.get(k, "")
        for name in (
            "Depends",
            "Recommends",
            "Conflicts",
            "Replaces",
                "Provides"):
            f[name] = ", ".join(split_list(f[name]))
        f.update(self.extra_fields)
        return f

    def updatePanel(self):
        self["help"].setText(BUILD_HELP().get(self["list"].key(), ""))
        f = self.fields()
        lines = ipkbuilder.format_control(f).rstrip("\n").split("\n")
        self["preview"].setText("\n".join(fit(line, 600, 18)
                                for line in lines[:12]))
        self["contvals"].setText("\n".join(self.summary()))
        try:
            name = ipkbuilder.ipk_filename(f)
        except Exception:
            name = "?"
        self["output"].setText("-> " + os.path.join(self.cfg["outdir"], name))

    def summary(self):
        k = (
            self.v["mode"], self.v["src"], self.finalDest(), self.cfg["nopyc"], len(
                self.installed_files), tuple(
                self.scripts.get(
                    s, "") for s in SCRIPTS), tuple(
                    sorted(
                        self.enabled.items())))
        if k == self._summaryKey:
            return self._summary
        self._summaryKey = k
        try:
            entries = self.collectEntries(check_out=False)
            files = [s for s, _a in entries if not os.path.isdir(
                s) or os.path.islink(s)]
            size = 0
            for s in files:
                try:
                    size += os.lstat(s).st_size
                except OSError:
                    pass
            excluded = 0
            if self.v["mode"] != "installed" and self.cfg["nopyc"]:
                for root, dirs, fs in os.walk(self.v["src"]):
                    excluded += len([x for x in fs if x.endswith((".pyc", ".pyo"))])
            crlf = any("\r" in t for t in self.finalScripts().values())
            self._summary = (
                "%d%s%s" %
                (len(files),
                 DOT,
                 ipkbuilder.human_size(size)),
                (_("%d .pyc / __pycache__") %
                 excluded) if excluded else _("none"),
                _("scripts CRLF -> LF, owner root") if crlf else _("scripts LF, owner root: ok"))
        except Exception as e:
            self._summary = ("-", "-", fit(engine_error(e), 400, 21))
        return self._summary

    # ---------------------------------------------------------- OK
    def ok(self):
        key = self["list"].key()
        if not key:
            return
        if key == "src":
            self.chooseSource()
        elif key == "dest":
            self.chooseDest()
        elif key in ("package", "description", "maintainer"):
            self.keyboard(key)
        elif key == "version":
            nxt = bump_version(
                self.cfg["history"].get(
                    self.v["package"]) or self.v["version"])
            self.openCB(self.versionChoice, ChoiceBox, title="Version", list=[
                        (_("Propose %s") % nxt, nxt), (_("Type it..."), None)])
        elif key == "arch":
            mine = box_archs()
            lst = [(_("Other (type it)..."), None)]
            lst += [(a + ("   [%s]" % _("this box") if a in mine and a not in ("all",
                     "any", "noarch") else ""), a) for a in self.allArchs()]
            self.openCB(
                lambda c: c and (
                    self.setValue(
                        "arch",
                        c[1]) if c[1] else self.keyboard("arch")),
                ChoiceBox,
                title="Architecture",
                list=lst)
        elif key in COMBOS:
            a, b = COMBOS[key]
            lst = [
                ("%s: %s" %
                 (LABELS[a], self.v[a] or "-"), a), ("%s: %s" %
                                                     (LABELS[b], self.v[b] or "-"), b)]
            self.openCB(
                lambda c: c and self.editField(
                    c[1]),
                ChoiceBox,
                title=_("Which field?"),
                list=lst)
        elif key in LIST_KEYS:
            self.editField(key)
        elif key == "scripts":
            self.scriptMenu(SCRIPTS[self.chip])

    def editField(self, key):
        if key in ("section", "license"):
            values = SECTIONS if key == "section" else LICENSES
            lst = [(_("Other (type it)..."), None)] + [(s, s) for s in values]
            self.openCB(
                lambda c: c and (
                    self.setValue(
                        key,
                        c[1]) if c[1] else self.keyboard(key)),
                ChoiceBox,
                title=LABELS[key],
                list=lst)
        elif key == "priority":
            self.openCB(
                lambda c: c and self.setValue(
                    "priority", c[1]), ChoiceBox, title="Priority", list=[
                    (p, p) for p in PRIORITIES])
        elif key == "oe":
            lst = [(_("Type it..."), None), ("2.0", "2.0"),
                   ("2.5", "2.5"), ("2.6", "2.6"), (_("Empty"), "")]
            self.openCB(
                lambda c: c and (
                    self.setValue(
                        key,
                        c[1]) if c[1] is not None else self.keyboard(key)),
                ChoiceBox,
                title=LABELS[key],
                list=lst)
        elif key == "source":
            pkg = self.v["package"]
            lst = [(_("Package name: %s") % pkg, pkg),
                   (_("Type it..."), None), (_("Empty"), "")]
            self.openCB(
                lambda c: c and (
                    self.setValue(
                        key,
                        c[1]) if c[1] is not None else self.keyboard(key)),
                ChoiceBox,
                title=LABELS[key],
                list=lst)
        elif key in LIST_KEYS:
            self.openCB(
                lambda rows: self.listDone(
                    key,
                    rows),
                ListEditorScreen,
                title=LABELS[key],
                values=split_list(
                    self.v[key]))
        else:
            self.keyboard(key)

    def keyboard(self, key):
        self.openCB(
            lambda t: self.typed(
                key, t), VirtualKeyBoard, title=LABELS.get(
                key, _("Install path on box")), text=self.v.get(
                key, ""))

    def typed(self, key, text):
        if text is None:
            return
        old_pkg = self.v["package"]
        self.v[key] = text.strip()
        if key == "package":
            self.syncNames(old_pkg)
        self.refresh()

    def syncNames(self, old_pkg):
        """Source follows the package name (without version) unless changed by hand."""
        if not self.v["source"] or self.v["source"] == old_pkg:
            self.v["source"] = self.v["package"]

    def setValue(self, key, value):
        self.v[key] = value
        self.refresh()

    def versionChoice(self, c):
        if not c:
            return
        if c[1] is None:
            self.keyboard("version")
        else:
            self.setValue("version", c[1])

    def listDone(self, key, rows):
        if rows is not None:
            self.setValue(key, ", ".join(rows))

    def editDepends(self):
        self.editField("depends")

    def scriptState(self, s):
        if not self.enabled.get(s):
            return _("off")
        return _("on, custom") if self.scripts.get(
            s, "").strip() else _("on, default")

    def chooseScript(self):
        lst = [("%s  (%s)" % (s, self.scriptState(s)), s) for s in SCRIPTS]
        self.openCB(
            lambda c: c and self.scriptMenu(
                c[1]),
            ChoiceBox,
            title=_("Scripts"),
            list=lst)

    def scriptMenu(self, name):
        lst = [(_("Disable") if self.enabled.get(name) else _(
            "Enable"), "toggle"), (_("View / edit"), "edit")]
        if self.scripts.get(name, "").strip():
            lst.append((_("Back to the default script"), "default"))
        self.openCB(
            lambda c: c and self.scriptAction(
                name, c[1]), ChoiceBox, title="%s  (%s)" %
            (name, self.scriptState(name)), list=lst)

    def scriptAction(self, name, action):
        if action == "toggle":
            self.enabled[name] = not self.enabled.get(name)
            self.refresh()
        elif action == "default":
            self.scripts[name] = ""
            self.refresh()
        else:
            self.editScript(name)

    def scriptCtx(self):
        return script_context(
            self.installDest(),
            self.v["package"],
            self.v["version"],
            self.v["maintainer"])

    def editScript(self, name):
        default = default_script(name, self.scriptCtx())
        self.openCB(
            lambda t: self.scriptDone(
                name,
                t,
                default),
            ScriptScreen,
            name=name,
            content=self.scripts.get(
                name,
                "") or default,
            ctx=self.scriptCtx())

    def scriptDone(self, name, text, default):
        if text is None:
            return
        # same as the default script: keep it "default" so it follows later
        # name/path changes
        self.scripts[name] = "" if text.strip() == default.strip() else text
        self.enabled[name] = bool(text.strip())
        self.refresh()

    def finalScripts(self):
        """Enabled scripts: custom text or the default one (follows the current name and path)."""
        out = {}
        for s in SCRIPTS:
            if self.enabled.get(s):
                out[s] = self.scripts.get(
                    s, "").strip() and self.scripts[s] or default_script(
                    s, self.scriptCtx())
        return out

    def setScripts(self, scripts):
        """Scripts taken from a package: present = enabled with that text, missing = off.
        A package without any script gets the defaults (postrm on)."""
        found = dict((s, scripts.get(s, "") or "") for s in SCRIPTS)
        if not any(t.strip() for t in found.values()):
            self.scripts = dict((s, "") for s in SCRIPTS)
            self.enabled = dict(DEFAULT_ON)
            return False
        self.scripts = found
        self.enabled = dict((s, bool(found[s].strip())) for s in SCRIPTS)
        return True

    def installDest(self):
        if self.v["mode"] == "folder":
            return self.finalDest()
        if self.v["mode"] == "installed":
            return plugin_dir_of(self.installed_files)
        return tree_plugin_dir(self.v["src"])

    # ---------------------------------------------------------- source
    def chooseSource(self):
        lst = [(_("Folder on the box (plugin folder or GitHub repository)"), "dir"),
               (_("An existing .ipk (unpacked to edit it)"), "ipk"),
               (_("An installed package"), "installed")]
        self.openCB(self.sourceType, ChoiceBox, title=_(
            "What do you want to package?"), list=lst)

    def sourceType(self, c):
        if not c:
            return
        if c[1] == "dir":
            start = self.v["src"] if os.path.isdir(
                self.v["src"]) else PLUGINS_BASE + "/Extensions/"
            self.openCB(
                self.dirChosen,
                BrowserScreen,
                start=start,
                mode="dir",
                title=_("Folder to package"))
        elif c[1] == "ipk":
            self.openCB(
                self.ipkChosen,
                BrowserScreen,
                start="/tmp/",
                mode="file",
                pattern=r"(?i)^.*\.ipk$",
                title=_("Choose the .ipk file"))
        else:
            self.openCB(
                lambda name: name and (
                    self.setInstalled(name),
                    self.refresh()),
                PickPackageScreen)

    def finalDest(self):
        """Destination on STB (normally /) + the plugin path rebuilt from the chosen folder."""
        rel = install_path(self.v["src"], self.v.get("kind") or None)
        root = (self.v.get("dest") or "/").strip("/")
        return "/" + "/".join(x for x in (root, rel.strip("/")) if x)

    def chooseDest(self):
        lst = [
            (_("/  (root, recommended)"),
             "/"),
            (_("Browse the box folders..."),
             "#browse"),
            (_("Type it..."),
             "#type")]
        if not plugin_path_parts(self.v["src"]):
            # folder outside Plugins/: the plugin type cannot be read from its
            # path
            other = "SystemPlugins" if (
                self.v.get("kind") or "Extensions") == "Extensions" else "Extensions"
            lst.append((_("Plugin type: %s") % other, "#kind"))
        self.openCB(
            self.destChoice,
            ChoiceBox,
            title=_("Destination on STB"),
            list=lst)

    def destChoice(self, c):
        if not c:
            return
        if c[1] == "#browse":
            self.openCB(
                lambda p: p and self.setDest(p),
                BrowserScreen,
                start=self.v["dest"] or "/",
                mode="dir",
                title=_("Destination on STB"))
        elif c[1] == "#type":
            self.openCB(
                lambda t: t and self.setDest(
                    t.strip()),
                VirtualKeyBoard,
                title=_("Destination on STB"),
                text=self.v["dest"] or "/")
        elif c[1] == "#kind":
            old = self.v["package"]
            self.v["kind"] = "SystemPlugins" if (
                self.v.get("kind") or "Extensions") == "Extensions" else "Extensions"
            self.renamePackage(old)
        else:
            self.setDest(c[1])

    def setDest(self, path):
        self.v["dest"] = "/" + path.strip("/") if path.strip("/") else "/"
        self.refresh()

    def renamePackage(self, old):
        guess = guess_package(self.finalDest())
        if guess:
            self.v["package"] = guess
            self.syncNames(old)
        self.refresh()

    def dirChosen(self, path):
        if not path:
            return
        log("source folder %s" % path)
        old = self.v["package"]
        if ipkbuilder.find_control_dir(path):
            self.setRootDir(path)
        elif is_tree(path):
            self.v["src"], self.v["mode"] = path, "tree"
            self.installed_files = []
            guess = guess_package(tree_plugin_dir(path))
            if guess:
                self.v["package"] = guess
        else:
            self.v["src"], self.v["mode"] = path, "folder"
            self.installed_files = []
            self.v["kind"] = ""
            if not self.v.get("dest", "").startswith("/"):
                self.v["dest"] = "/"
            guess = guess_package(self.finalDest())
            if guess:
                self.v["package"] = guess
        if self.v["package"] != old:
            self.syncNames(old)
            last = self.cfg["history"].get(self.v["package"])
            if last:
                self.v["version"] = bump_version(last)
        if self.v["mode"] in ("folder", "tree"):
            self.fromInstalled(self.v["package"])
        self.refresh()

    def fromInstalled(self, name):
        """If the package is already installed on the box: same scripts, and its values for empty fields."""
        if not name or name not in installed_packages():
            return
        fields, scripts, _files, conffiles = load_installed(name)
        if any(scripts.get(s, "").strip() for s in SCRIPTS):
            self.setScripts(scripts)
        known = dict((f, k) for k, f in FIELD_MAP)
        filled = []
        for f, val in fields.items():
            k = known.get(f)
            if k and k not in ("version",) and not self.v.get(k):
                self.v[k] = val.replace("\n", " ").strip()
                filled.append(f)
        if conffiles and not self.v["conffiles"]:
            self.v["conffiles"] = ", ".join(conffiles)
        if not self.cfg["history"].get(name) and fields.get("Version"):
            self.v["version"] = bump_version(fields["Version"])
        used = [s for s in SCRIPTS if self.enabled[s]]
        log("%s is installed: scripts %s, filled %s" % (name, used, filled))
        self.message(
            _("%s is already installed on the box.\nScripts taken from %s: %s") %
            (name, info_dir(), ", ".join(used) or _("none")), timeout=5)

    def ipkChosen(self, path):
        if not path:
            return
        try:
            dest = unpack_to_work(path)
        except Exception as e:
            log_error("unpack")
            self.message(
                _("Cannot open the ipk:\n%s") %
                engine_error(e), MessageBox.TYPE_ERROR)
            return
        self.setRootDir(dest)
        self.refresh()

    def setRootDir(self, path):
        fields, scripts, conffiles = ipkbuilder.read_control_dir(path)
        self.v["src"], self.v["mode"] = path, "root"
        self.installed_files = []
        if fields:
            self.fillFields(fields)
        self.setScripts(scripts)
        self.v["conffiles"] = ", ".join(conffiles)

    def setInstalled(self, name):
        fields, scripts, files, conffiles = load_installed(name)
        self.fillFields(fields)
        self.setScripts(scripts)
        self.installed_files = files
        self.v["conffiles"] = ", ".join(conffiles)
        self.v["src"] = "[installed] " + name
        self.v["mode"] = "installed"

    def fillFields(self, fields):
        known = dict((f, k) for k, f in FIELD_MAP)
        for k, _f in FIELD_MAP:
            self.v[k] = ""
        self.extra_fields = {}
        for f, val in fields.items():
            val = val.replace("\n", " ").strip()
            if f in known:
                self.v[known[f]] = val
            elif f not in ipkbuilder.RUNTIME_FIELDS:
                self.extra_fields[f] = val
        self.syncNames("")

    # ---------------------------------------------------------- build
    def collectEntries(self, check_out=True):
        mode, src = self.v["mode"], self.v["src"]
        nopyc = self.cfg["nopyc"]
        if mode == "installed":
            if not self.installed_files:
                raise ipkbuilder.IPKError(
                    "No files: choose the installed package again")
            return ipkbuilder.collect_paths(self.installed_files)
        if not src or not os.path.isdir(src):
            raise ipkbuilder.IPKError("Choose the source folder first")
        real = os.path.realpath(src)
        if real == "/":
            raise ipkbuilder.IPKError("You cannot package the whole root /")
        out = os.path.realpath(self.cfg["outdir"] or "/tmp")
        if check_out and (out + "/").startswith(real + "/"):
            raise ipkbuilder.IPKError(
                "The output folder is inside the source: change it in Settings")
        if mode == "root" and real.startswith(
                os.path.realpath(WORK_DIR) + "/"):
            return ipkbuilder.collect_rootdir(
                src, nopyc)   # an unpacked ipk: all of it
        if mode in ("root", "tree"):
            # repository: only the system folders go to the box, never README,
            # LICENSE, .github, docs...
            entries = []
            for d in TREE_DIRS:
                if os.path.isdir(os.path.join(src, d)):
                    entries += ipkbuilder.collect_folder(
                        os.path.join(src, d), "/" + d, nopyc)
            if not entries:
                raise ipkbuilder.IPKError(
                    "No usr/ or etc/ folder in the repository")
            return entries
        return ipkbuilder.collect_folder(src, self.finalDest(), nopyc)

    def build(self):
        f = self.fields()
        errors, warnings = ipkbuilder.validate_control(f)
        if errors:
            self.message(
                engine_error(
                    "\n".join(errors)),
                MessageBox.TYPE_ERROR)
            return
        missing = [
            n for n in dep_names(
                f.get(
                    "Depends",
                    "")) if dep_status(n) == "missing"]
        if missing:
            warnings.append(
                _("Depends not found in the feeds of this box: %s") %
                ", ".join(missing))
        try:
            entries = self.collectEntries()
            path = ipkbuilder.build_ipk(
                f,
                entries,
                self.cfg["outdir"] or "/tmp",
                scripts=self.finalScripts(),
                conffiles=split_list(
                    self.v["conffiles"]))
        except Exception as e:
            log_error("build")
            self.message(
                _("Build failed:\n%s") %
                engine_error(e), MessageBox.TYPE_ERROR)
            return
        log("built %s (%d entries, mode %s)" %
            (path, len(entries), self.v["mode"]))
        remember_build(f["Package"], f["Version"], path)
        self.cfg = settings()
        save_json(LAST_FILE, self.getState())
        msg = _("Package built:\n%s\n\nSize: %s") % (
            path, ipkbuilder.human_size(os.path.getsize(path)))
        if self.isRepository() and self.cfg.get("writeback", True):
            try:
                msg += "\n\n" + self.writeBack(f)
            except Exception as e:
                log_error("write back")
                warnings.append(_("CONTROL / .bb not updated: %s") % e)
        if warnings:
            msg += "\n\n" + _("Warnings:") + "\n- " + \
                "\n- ".join(_(w) for w in warnings)
        self.message(msg)
        self.refresh()

    # ---------------------------------------------------------- repository (GitHub) files
    def isRepository(self):
        """A repository tree (usr/... with or without CONTROL/), not an unpacked ipk."""
        src = os.path.realpath(self.v["src"] or "/")
        return self.v["mode"] in (
            "root", "tree") and not src.startswith(
            os.path.realpath(WORK_DIR) + "/")

    def writeBack(self, f):
        """Writes CONTROL/control, the enabled scripts and the .bb recipe into the repository."""
        src = self.v["src"]
        cdir = ipkbuilder.find_control_dir(src) or os.path.join(src, "CONTROL")
        if os.path.isdir(cdir):  # backup first
            base = os.path.join(
                WORK_DIR, "backup", "%s_%s" %
                (f["Package"], time.strftime("%Y%m%d_%H%M%S")))
            bak, n = base, 1
            while os.path.exists(bak):  # two builds in the same second
                n += 1
                bak = "%s_%d" % (base, n)
            shutil.copytree(cdir, bak)
        else:
            os.makedirs(cdir)
        clean = OrderedDict((k, v) for k, v in f.items()
                            if v and k not in ipkbuilder.RUNTIME_FIELDS)
        with open(os.path.join(cdir, "control"), "w") as fh:
            fh.write(ipkbuilder.format_control(clean))
        scripts = self.finalScripts()
        for s in SCRIPTS:
            path = os.path.join(cdir, s)
            if s in scripts:
                text = ipkbuilder.normalize_newlines(scripts[s])
                if not text.startswith("#!"):
                    text = "#!/bin/sh\n" + text
                with open(path, "w") as fh:
                    fh.write(text if text.endswith("\n") else text + "\n")
                os.chmod(path, 0o755)
            elif os.path.exists(path):
                os.remove(path)
        cf = split_list(self.v["conffiles"])
        cpath = os.path.join(cdir, "conffiles")
        if cf:
            with open(cpath, "w") as fh:
                fh.write("\n".join(cf) + "\n")
        elif os.path.exists(cpath):
            os.remove(cpath)
        bb = write_bb(src, clean)
        log("write back: %s, %s" % (cdir, bb))
        return _("Repository updated:\n%s\n%s") % (cdir, bb)

    # ---------------------------------------------------------- menu
    def menu(self):
        lst = [(_("Save profile"), "save"), (_("Load profile"),
                                             "load"), (_("Clear all fields"), "reset")]
        self.openCB(self.menuChoice, ChoiceBox, title=_("Build IPK"), list=lst)

    def menuChoice(self, c):
        if not c:
            return
        if c[1] == "save":
            name = self.v["package"] or "profile"
            save_json(
                os.path.join(
                    PROFILE_DIR,
                    name + ".json"),
                self.getState())
            self.message(_("Profile saved: %s") % name, timeout=3)
        elif c[1] == "load":
            try:
                names = sorted(
                    f[:-5] for f in os.listdir(PROFILE_DIR) if f.endswith(".json"))
            except OSError:
                names = []
            if not names:
                self.message(_("No saved profiles."))
                return
            self.openCB(self.profileChosen, ChoiceBox, title=_(
                "Load profile"), list=[(n, n) for n in names])
        elif c[1] == "reset":
            self.openCB(
                lambda yes: yes and (
                    self.resetValues(),
                    self.refresh()),
                MessageBox,
                _("Clear all fields?"),
                MessageBox.TYPE_YESNO,
                default=False)

    def profileChosen(self, c):
        if c:
            self.resetValues()
            self.loadState(os.path.join(PROFILE_DIR, c[1] + ".json"))
            self.refresh()

    def exit(self):
        save_json(LAST_FILE, self.getState())
        self.close()


# ------------------------------------------------------------------ Install / Unpack

def scan_dirs(outdir):
    dirs = ["/tmp"]
    try:
        for m in sorted(os.listdir("/media")):
            p = "/media/" + m
            if os.path.ismount(p):
                dirs.append(p)
                for sub in ("ipk", "IPK", "plugins"):
                    if os.path.isdir(os.path.join(p, sub)):
                        dirs.append(os.path.join(p, sub))
    except OSError:
        pass
    if outdir and os.path.isdir(outdir) and outdir not in dirs:
        dirs.append(outdir)
    return dirs


class InstallScreen(StudioScreen):

    def helpRows(self):
        return [("OK", _("Mark / unmark the package (several at once)")),
                (_("GREEN"), _("Install the marked packages, or the highlighted one")),
                (_("YELLOW"), _("Forced install (reinstall, overwrite, downgrade)")),
                (_("BLUE"), _("Unpack the .ipk into the work folder, then open it in Build")),
                (_("LEFT / RIGHT"), _("Page up / down")),
                (_("RED / EXIT"), _("Back"))]

    def __init__(self, session):
        self.skin = frame("IPKStudioInstall", (
            list_widget("list", 2, 90, 900, 806) + divider(902) +
            caption("selhead", 930, 100, 840) +
            label("name", 930, 130, 840, 44, 28) +
            label("sub", 930, 176, 840, 60, 21, "#8ea3c2") +
            box(930, 244, 840, 200) + caption("dephead", 952, 258, 800) +
            '<widget name="deps" position="946,290" size="808,146" backgroundColor="#0a111e" '
            'backgroundColorSelected="#0a111e" scrollbarMode="showNever" zPosition="3" />' +
            box(930, 460, 840, 270) + caption("filehead", 952, 474, 800) +
            label("files", 952, 508, 800, 214, 18, "#cfe0f5", "#0a111e") +
            box(930, 748, 840, 140, "#1a1406", "#6b5410") +
            label("note", 954, 760, 792, 118, 21, "#ffe27a", "#1a1406", 'valign="center" ')))
        Screen.__init__(self, session)
        self.setupBase(
            _("Install / Unpack"),
            (_("Back"),
             _("Install"),
                _("Forced install"),
                _("Unpack")))
        self["list"] = Rows(64, (24, 19, 17))
        self["deps"] = Rows(34, (21,))
        self["selhead"] = Label(_("SELECTED PACKAGE"))
        self["name"] = Label("")
        self["sub"] = Label("")
        self["dephead"] = Label(_("DEPENDENCIES"))
        self["filehead"] = Label(_("FILES"))
        self["files"] = Label("")
        self["note"] = Label(
            _(
                "BLUE Unpack: extracts into %s with CONTROL/ and the files. Then you can open it "
                "in Build, change it and rebuild the ipk.") %
            WORK_DIR)
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions"],
                     {"ok": self.mark,
                      "cancel": self.close,
                      "red": self.close,
                      "green": self.install,
                      "yellow": self.installForced,
                      "blue": self.unpack,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      "left": self.pageUp,
                      "right": self.pageDown,
                      })
        # (path or "#dir", shown name) - never call it "items": Screen is a dict!
        self.found = []
        self.marked = []
        self.cache = {}
        self.timer, self._tconn = _timer(self.guard(self.loadInfo))
        self["list"].onSelectionChanged.append(self.selChanged)
        self.onLayoutFinish.append(self.start)

    def start(self):
        try:
            self["deps"].selectionEnabled(0)
        except Exception:
            pass
        self.scan()

    def scan(self):
        self.found = []
        for d in scan_dirs(settings()["outdir"]):
            try:
                names = sorted(
                    n for n in os.listdir(d) if n.lower().endswith(
                        (".ipk", ".tar.gz", ".tgz")) and os.path.isfile(
                        os.path.join(
                            d, n)))
            except OSError:
                continue
            if names:
                self.found.append(("#" + d, d))
                for n in names:
                    self.found.append((os.path.join(d, n), n))
        self.draw()
        self.firstSelectable(self["list"])
        self.selChanged()

    def draw(self):
        lst = self["list"]
        idx = lst.getSelectedIndex() if lst.list else 0
        on, off = pix("check_on"), pix("check_off")
        rows = []
        for key, name in self.found:
            if key.startswith("#"):
                rows.append(
                    [key, T(32, 20, 840, 40, name, 2, C_YELLOW, C_YELLOW, BOTTOM)])
                continue
            try:
                st = os.stat(key)
                info = "%s%s%s" % (ipkbuilder.human_size(st.st_size), DOT, time.strftime(
                    "%d/%m %H:%M", time.localtime(st.st_mtime)))
            except OSError:
                info = ""
            if not key.lower().endswith(".ipk"):
                info += DOT + _("archive, extracted in /")
            rows.append(
                [
                    key, PixEntry(
                        pos=(
                            S(32), S(19)), size=(
                            S(26), S(26)), png=on if key in self.marked else off), T(
                        76, 4, 800, 32, fit(
                            name, 800, 24), 0), T(
                                76, 34, 800, 26, info, 1, C_MUTED, C_LIGHT)])
        lst.setList(rows)
        if rows:
            lst.moveToIndex(min(idx, len(rows) - 1))
        self["headright"].setText(_("OK = mark") +
                                  DOT +
                                  _("%d marked") %
                                  len(self.marked))
        if not rows:
            self["name"].setText(_("No packages found"))
            self["sub"].setText(
                _("Copy the .ipk files to /tmp or to a USB stick / HDD."))

    def lineUp(self):
        self.moveIn(self["list"], -1)

    def lineDown(self):
        self.moveIn(self["list"], 1)

    def pageUp(self):
        self["list"].pageUp()
        self.skipHeader()

    def pageDown(self):
        self["list"].pageDown()
        self.skipHeader()

    def skipHeader(self):
        if str(self["list"].key()).startswith("#"):
            idx = self["list"].getSelectedIndex()
            self.moveIn(self["list"], 1)
            if self["list"].getSelectedIndex() == idx:
                self.moveIn(self["list"], -1)

    def mark(self):
        key = self["list"].key()
        if not key or key.startswith("#"):
            return
        if key in self.marked:
            self.marked.remove(key)
        else:
            self.marked.append(key)
        self.draw()
        self.moveIn(self["list"], 1)

    def selChanged(self):
        self.timer.stop()
        self.timer.start(250, True)

    def loadInfo(self):
        key = self["list"].key()
        if not key or key.startswith("#"):
            return
        if key not in self.cache:
            self.cache[key] = self.readInfo(key)
        name, sub, deps, files = self.cache[key]
        self["name"].setText(name)
        self["sub"].setText(sub)
        self["deps"].setList(deps)
        self["filehead"].setText(files[0])
        self["files"].setText(files[1])

    def readInfo(self, path):
        if not path.lower().endswith(".ipk"):
            return (
                os.path.basename(path),
                _("Archive: extracted in the root / of the box."),
                [],
                (_("FILES"),
                 _("Use a PC or the console to see its content.")))
        try:
            f = ipkbuilder.read_ipk_control(path)
        except Exception as e:
            log_error("read %s" % path)
            return (
                os.path.basename(path), _("Unreadable package: %s") %
                engine_error(e), [], (_("FILES"), ""))
        pkg = f.get("Package", "")
        inst = installed_control(pkg)
        if not inst:
            state = _("not installed")
        elif inst.get("Version") == f.get("Version"):
            state = _("same version already installed")
        else:
            state = _("installed: %s -> update") % inst.get("Version", "?")
        sub = "%s\n%s%s%s%s%s" % (pkg, _("version %s") % f.get(
            "Version", "?"), DOT, f.get("Architecture", "?"), DOT, state)
        have = installed_packages()
        deps = []
        labels = {
            "installed": (
                _("installed"), C_GREEN), "feed": (
                _("from the feed"), C_ORANGE), "missing": (
                _("NOT in the feeds"), C_RED), "unknown": (
                    _("to install (run opkg update)"), C_ORANGE)}
        for n in dep_names(f.get("Depends", "")):
            text, col = labels[dep_status(n, have)]
            deps.append([n, T(16, 0, 380, 34, fit(n, 380, 21), 0, C_TEXT, C_TEXT), T(
                400, 0, 390, 34, fit(text, 390, 21), 0, col, col, RIGHT)])
        if not deps:
            deps = [
                ["-", T(16, 0, 700, 34, _("no dependencies"), 0, C_MUTED, C_MUTED)]]
        try:
            paths = ipkbuilder.list_ipk_files(path)
            scripts = ipkbuilder.read_ipk_scripts(path)
        except Exception:
            paths, scripts = [], []
        common = os.path.dirname(
            os.path.commonprefix(paths)) if len(paths) > 1 else ""
        shown = []
        for p in paths[:7]:
            shown.append(fit((".../" + os.path.basename(common) +
                         p[len(common):]) if common else p, 800, 18))
        if len(paths) > 7:
            shown.append(_("... %d more") % (len(paths) - 7))
        head = "%s (%d)%s%s: %s" % (_("FILES"), len(paths), DOT,
                                    _("SCRIPTS"), ", ".join(scripts) or _("none"))
        return (fit(f.get("Description", pkg), 840, 28),
                sub, deps, (head, "\n".join(shown)))

    def targets(self):
        if self.marked:
            return list(self.marked)
        key = self["list"].key()
        return [key] if key and not key.startswith("#") else []

    def install(self, forced=False):
        paths = self.targets()
        if not paths:
            return
        ipks = [t for t in paths if t.lower().endswith(".ipk")]
        tars = [t for t in paths if not t.lower().endswith(".ipk")]
        cmds = []
        if ipks:
            opts = " --force-reinstall --force-overwrite --force-downgrade" if forced else ""
            cmds.append("opkg install%s %s" %
                        (opts, " ".join(quote(p) for p in ipks)))
        for t in tars:
            cmds.append("tar -xzf %s -C /" % quote(t))
        log("install: %s" % cmds)
        self.openCB(
            self.installed,
            Console,
            title=_("Installing"),
            cmdlist=cmds,
            closeOnSuccess=False)

    def installForced(self):
        self.install(True)

    def installed(self, *args):
        self.marked = []
        self.cache = {}
        self.draw()
        self.askRestart()

    def unpack(self):
        key = self["list"].key()
        if not key or key.startswith("#"):
            return
        if not key.lower().endswith(".ipk"):
            self.message(_("Only .ipk files can be unpacked."))
            return
        try:
            self.unpacked = unpack_to_work(key)
        except Exception as e:
            log_error("unpack")
            self.message(
                _("Error: %s") %
                engine_error(e),
                MessageBox.TYPE_ERROR)
            return
        self.openCB(
            self.afterUnpack, ChoiceBox, title=_("Unpacked into:\n%s") %
            self.unpacked, list=[
                (_("Open in Build"), "open"), (_("Stay here"), "stay")])

    def afterUnpack(self, c):
        if c and c[1] == "open":
            self.session.open(BuildScreen, preset=("root", self.unpacked))


# ------------------------------------------------------------------ Repack / Remove

class PackagesScreen(StudioScreen):

    def helpRows(self):
        if self.mode == "repack":
            return [("OK / " + _("GREEN"),
                     _("Rebuild the .ipk of the highlighted package now")),
                    (_("BLUE"),
                     _("Open it in Build to change it before building")),
                    (_("YELLOW"),
                     _("Show all packages / plugins only")),
                    (_("RED / EXIT"),
                     _("Back"))]
        return [("OK / " + _("GREEN"),
                 _("Remove the package (you can also delete the plugin folder left)")),
                (_("BLUE"),
                 _("Forced removal, even if other packages depend on it")),
                (_("YELLOW"),
                 _("Show all packages / plugins only")),
                (_("RED / EXIT"),
                 _("Back"))]

    def __init__(self, session, mode):
        self.mode = mode
        self.skin = frame("IPKStudioPackages",
                          (list_widget("list",
                                       2,
                                       90,
                                       900,
                                       806) + divider(902) + caption("selhead",
                                                                     930,
                                                                     100,
                                                                     840) + label("name",
                                                                                  930,
                                                                                  130,
                                                                                  840,
                                                                                  44,
                                                                                  28) + label("sub",
                                                                                              930,
                                                                                              176,
                                                                                              840,
                                                                                              34,
                                                                                              21,
                                                                                              "#8ea3c2") + box(930,
                                                                                                               226,
                                                                                                               840,
                                                                                                               250) + caption("infohead",
                                                                                                                              952,
                                                                                                                              240,
                                                                                                                              800) + label("ikeys",
                                                                                                                                           952,
                                                                                                                                           276,
                                                                                                                                           220,
                                                                                                                                           190,
                                                                                                                                           21,
                                                                                                                                           "#8ea3c2",
                                                                                                                                           "#0a111e") + label("ivals",
                                                                                                                                                              1170,
                                                                                                                                                              276,
                                                                                                                                                              582,
                                                                                                                                                              190,
                                                                                                                                                              21,
                                                                                                                                                              "#e8edf5",
                                                                                                                                                              "#0a111e",
                                                                                                                                                              'halign="right" ') + box(930,
                                                                                                                                                                                       748,
                                                                                                                                                                                       840,
                                                                                                                                                                                       140,
                                                                                                                                                                                       "#1a1406",
                                                                                                                                                                                       "#6b5410") + label("note",
                                                                                                                                                                                                          954,
                                                                                                                                                                                                          760,
                                                                                                                                                                                                          792,
                                                                                                                                                                                                          118,
                                                                                                                                                                                                          21,
                                                                                                                                                                                                          "#ffe27a",
                                                                                                                                                                                                          "#1a1406",
                                                                                                                                                                                                          'valign="center" ')))
        Screen.__init__(self, session)
        if mode == "repack":
            self.setupBase(
                _("Repack an installed package"),
                (_("Back"),
                 _("Repack"),
                    _("Show all"),
                    _("Open in Build")))
            note = _(
                "GREEN builds the ipk now in %s.\nBLUE opens it in Build to change version, fields or "
                "scripts first.") % settings()["outdir"]
        else:
            self.setupBase(
                _("Remove package"),
                (_("Back"),
                 _("Remove"),
                    _("Show all"),
                    _("Forced removal")))
            note = _(
                "GREEN removes with opkg: you can choose to delete the plugin folder left behind too. "
                "BLUE forces the removal even if other packages depend on it.")
        self["list"] = Rows(64, (24, 19))
        self["selhead"] = Label(_("SELECTED PACKAGE"))
        self["name"] = Label("")
        self["sub"] = Label("")
        self["infohead"] = Label(_("DETAILS"))
        self["ikeys"] = Label("\n".join(
            [_("Version"), _("Architecture"), _("Files"), _("Scripts"), _("Folder")]))
        self["ivals"] = Label("")
        self["note"] = Label(note)
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions"],
                     {"ok": self.green,
                      "cancel": self.close,
                      "red": self.close,
                      "green": self.green,
                      "yellow": self.toggleFilter,
                      "blue": self.blue,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      "left": self.pageUp,
                      "right": self.pageDown,
                      })
        self.onlyPlugins = True
        self.timer, self._tconn = _timer(self.guard(self.loadInfo))
        self["list"].onSelectionChanged.append(self.selChanged)
        self.onLayoutFinish.append(self.scan)

    def scan(self):
        pk = installed_packages()
        names = sorted(
            n for n in pk if not self.onlyPlugins or n.startswith("enigma2-plugin"))
        rows = []
        for n in names:
            ver = desc = ""
            for line in _read(os.path.join(pk[n], n + ".control")).split("\n"):
                if line.startswith("Version:"):
                    ver = line[8:].strip()
                elif line.startswith("Description:"):
                    desc = line[12:].strip()
            rows.append([n, T(32, 4, 840, 32, fit(n, 840, 24), 0), T(32, 34, 840, 26, fit(
                "%s%s%s" % (ver, DOT, desc), 840, 19), 1, C_MUTED, C_LIGHT)])
        self["list"].setList(rows)
        self["key_yellow"].setText(
            _("Show all") if self.onlyPlugins else _("Plugins only"))
        self["headright"].setText(
            (_("%d plugin packages") if self.onlyPlugins else _("%d installed packages")) %
            len(rows))
        self.selChanged()

    def toggleFilter(self):
        self.onlyPlugins = not self.onlyPlugins
        self.scan()

    def lineUp(self):
        self["list"].up()

    def lineDown(self):
        self["list"].down()

    def pageUp(self):
        self["list"].pageUp()

    def pageDown(self):
        self["list"].pageDown()

    def selChanged(self):
        self.timer.stop()
        self.timer.start(200, True)

    def loadInfo(self):
        name = self["list"].key()
        if not name:
            for k in ("name", "sub", "ivals"):
                self[k].setText("")
            return
        fields, scripts, files, _c = load_installed(name)
        self["name"].setText(fit(fields.get("Description", name), 840, 28))
        self["sub"].setText(fit(name, 840, 21))
        size, count = 0, 0
        for p in files:
            if os.path.isdir(p) and not os.path.islink(p):
                continue  # the .list also holds the folders (mode 040755)
            count += 1
            try:
                size += os.lstat(p).st_size
            except OSError:
                pass
        sc = [s for s in SCRIPTS if scripts.get(s, "").strip()]
        self["ivals"].setText("\n".join([
            fields.get("Version", "?"), fields.get("Architecture", "?"),
            "%d%s%s" % (count, DOT, ipkbuilder.human_size(size)),
            ", ".join(sc) or _("none"), fit(plugin_dir_of(files) or "-", 582, 21)]))

    def green(self):
        name = self["list"].key()
        if not name:
            return
        if self.mode == "repack":
            self.repack(name)
        else:
            self.remove(name, False)

    def blue(self):
        name = self["list"].key()
        if not name:
            return
        if self.mode == "repack":
            self.session.open(BuildScreen, preset=("installed", name))
        else:
            self.remove(name, True)

    def repack(self, name):
        cfg = settings()
        try:
            fields, scripts, files, conffiles = load_installed(name)
            path = ipkbuilder.build_ipk(
                fields,
                ipkbuilder.collect_paths(files),
                cfg["outdir"] or "/tmp",
                scripts=scripts,
                conffiles=conffiles,
                required=[
                    "Package",
                    "Version",
                    "Architecture"])
        except Exception as e:
            log_error("repack %s" % name)
            self.message(
                _("Error:\n%s") %
                engine_error(e),
                MessageBox.TYPE_ERROR)
            return
        log("repacked %s -> %s" % (name, path))
        remember_build(
            fields.get(
                "Package", name), fields.get(
                "Version", ""), path)
        self.message(_("Package rebuilt:\n%s\n\nSize: %s") %
                     (path, ipkbuilder.human_size(os.path.getsize(path))))

    def remove(self, name, forced):
        try:
            files = load_installed(name)[2]
        except Exception:
            files = []
        pdir = plugin_dir_of(files)
        lst = [(_("Remove %s") % name, "remove")]
        if pdir and os.path.isdir(pdir):
            lst.append((_("Remove and also delete %s") % pdir, "purge"))
        lst.append((_("Cancel"), None))
        self.removing = (name, forced, pdir)
        self.openCB(self.removeChosen, ChoiceBox, title=_(
            "Forced removal") if forced else _("Confirm removal"), list=lst)

    def removeChosen(self, c):
        if not c or not c[1]:
            return
        name, forced, pdir = self.removing
        cmds = [
            "opkg remove%s %s" %
            (" --force-depends --force-remove" if forced else "", quote(name))]
        if c[1] == "purge" and pdir.startswith(E2_PLUGINS + "/"):
            cmds.append("rm -rf %s" % quote(pdir))
        log("remove: %s" % cmds)
        self.openCB(
            self.removed,
            Console,
            title=_("Removing"),
            cmdlist=cmds,
            closeOnSuccess=False)

    def removed(self, *args):
        self.scan()
        self.askRestart()


class PickPackageScreen(PackagesScreen):
    """Choose an installed package to load in Build."""

    def __init__(self, session):
        PackagesScreen.__init__(self, session, "repack")
        self._title = _("Choose the installed package")
        self["title"].setText(self._title)
        self["key_green"].setText(_("Choose"))
        self["key_blue"].setText("")
        self["note"].setText(_("GREEN / OK: load the package in Build."))

    def green(self):
        name = self["list"].key()
        if name:
            self.close(name)

    def blue(self):
        pass


# ------------------------------------------------------------------ Settings

class SettingsScreen(StudioScreen):

    def helpRows(self):
        return [("OK / " + _("GREEN"), _("Change the highlighted setting")),
                (_("LEFT / RIGHT"), _("Switch Yes / No")),
                (_("RED / EXIT"), _("Back"))]

    def __init__(self, session):
        self.skin = frame("IPKStudioSettings", (
            list_widget("list", 2, 90, 1100, 806) + divider(1102) +
            label("help", 1130, 100, 640, 400, 24, "#d6e4f7")))
        Screen.__init__(self, session)
        self.setupBase(_("Settings"), (_("Back"), _("Edit"), "", ""))
        self["list"] = Rows(52, (24, 17))
        self["help"] = Label("")
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions"],
                     {"ok": self.ok,
                      "green": self.ok,
                      "cancel": self.close,
                      "red": self.close,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      "left": self.toggle,
                      "right": self.toggle,
                      })
        self.cfg = settings()
        self["list"].onSelectionChanged.append(self.updateHelp)
        self.onLayoutFinish.append(self.draw)

    def helps(self):
        return {
            "outdir": _("Folder where built and repacked .ipk files are saved."),
            "maintainer": _("Author proposed for new packages, e.g. Name <mail@domain.com>"),
            "nopyc": _("Leaves .pyc, .pyo and __pycache__ out of the packages: the box rebuilds them."),
            "writeback": _(
                "When the source is a repository (usr/... with or without CONTROL/), after each "
                "build CONTROL/control, the enabled scripts and the .bb recipe are written there "
                "(an existing .bb only gets the new version). A backup of the old CONTROL/ goes "
                "to the work folder."),
            "notify": _("Shows a popup when a new version of the plugin is available."),
            "debug": _(
                "Writes actions and errors to %s. Turn it on and send that file to report "
                "a problem.") %
            LOG_FILE,
            "viewlog": _("Shows the debug log. GREEN clears it."),
            "work": _("Folder where .ipk files are unpacked (Unpack). OK empties it.")}

    def draw(self):
        c = self.cfg
        yes, no = _("Yes"), _("No")
        rows = [("#g", _("GENERAL")),
                ("outdir", _("Output folder"), c["outdir"]),
                ("maintainer", _("Default maintainer"), c["maintainer"] or "-"),
                ("nopyc", _("Exclude .pyc / __pycache__"), yes if c["nopyc"] else no),
                ("writeback", _("Update CONTROL/ and .bb in the repository"), yes if c["writeback"] else no),
                ("notify", _("Notify new versions"), yes if updates.notify.value else no),
                ("#d", _("DEBUG")),
                ("debug", _("Debug log"), yes if c["debug"] else no),
                ("viewlog", _("View debug log"), LOG_FILE),
                ("#w", _("WORK")),
                ("work", _("Work folder"), WORK_DIR + "  " + _("(OK = empty)"))]
        out = []
        for r in rows:
            if r[0].startswith("#"):
                out.append(
                    [r[0], T(32, 10, 1000, 42, r[1], 1, C_YELLOW, C_YELLOW, BOTTOM)])
            else:
                out.append([r[0], T(32, 0, 560, 52, r[1], 0, C_MUTED, C_WHITE), T(
                    600, 0, 470, 52, fit(r[2], 470, 24), 0, C_TEXT, C_WHITE)])
        idx = self["list"].getSelectedIndex() if self["list"].list else 1
        self["list"].setList(out)
        self["list"].moveToIndex(max(1, idx))
        self.updateHelp()

    def lineUp(self):
        self.moveIn(self["list"], -1)

    def lineDown(self):
        self.moveIn(self["list"], 1)

    def toggle(self):
        if self["list"].key() in ("nopyc", "debug", "writeback", "notify"):
            self.ok()

    def updateHelp(self):
        self["help"].setText(self.helps().get(self["list"].key(), ""))

    def ok(self):
        key = self["list"].key()
        if key == "outdir":
            self.openCB(
                self.outdirChosen,
                BrowserScreen,
                start=self.cfg["outdir"],
                mode="dir",
                title=_("Output folder"))
        elif key == "maintainer":
            self.openCB(
                self.maintTyped,
                VirtualKeyBoard,
                title=_("Default maintainer"),
                text=self.cfg["maintainer"])
        elif key in ("nopyc", "debug", "writeback"):
            self.cfg[key] = not self.cfg[key]
            if key == "debug":
                _DEBUG[0] = self.cfg["debug"]
                log("debug log %s" %
                    ("enabled" if self.cfg["debug"] else "disabled"))
            self.save()
        elif key == "notify":
            updates.notify.value = not updates.notify.value
            updates.notify.save()
            self.draw()
        elif key == "viewlog":
            self.session.open(LogScreen)
        elif key == "work":
            self.openCB(
                lambda yes: yes and self.emptyWork(),
                MessageBox,
                _("Empty %s ?") %
                WORK_DIR,
                MessageBox.TYPE_YESNO,
                default=False)

    def emptyWork(self):
        shutil.rmtree(WORK_DIR, ignore_errors=True)
        self.message(_("Done."), timeout=2)

    def outdirChosen(self, path):
        if path:
            self.cfg["outdir"] = path
            self.save()

    def maintTyped(self, text):
        if text is not None:
            self.cfg["maintainer"] = text.strip()
            self.save()

    def save(self):
        cur = settings()
        cur.update(
            dict(
                (k,
                 self.cfg[k]) for k in (
                    "outdir",
                    "maintainer",
                    "nopyc",
                    "debug",
                    "writeback")))
        save_json(SETTINGS_FILE, cur)
        self.cfg = cur
        self.draw()


class LogScreen(StudioScreen):

    def __init__(self, session):
        self.skin = frame(
            "IPKStudioLog", list_widget(
                "list", 2, 90, 1796, 806))
        Screen.__init__(self, session)
        self.setupBase(_("Debug log"), (_("Back"), _("Clear"), "", ""))
        self["headright"].setText(LOG_FILE)
        self["list"] = Rows(32, (18,))
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions"],
                     {"ok": self.close,
                      "cancel": self.close,
                      "red": self.close,
                      "green": self.clearLog,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      "left": self.pageUp,
                      "right": self.pageDown,
                      })
        self.onLayoutFinish.append(self.showLog)

    def lineUp(self):
        self["list"].up()

    def lineDown(self):
        self["list"].down()

    def pageUp(self):
        self["list"].pageUp()

    def pageDown(self):
        self["list"].pageDown()

    def showLog(self):
        lines = _read(LOG_FILE).rstrip("\n").split("\n")[-500:]
        if not "".join(lines).strip():
            lines = [_("The log is empty. Enable it in Settings.")]
        self["list"].setList([[i, T(20, 0, 1750, 32, fit(
            l, 1750, 18), 0, C_INFO, C_WHITE)] for i, l in enumerate(lines)])
        self["list"].moveToIndex(len(lines) - 1)

    def clearLog(self):
        try:
            open(LOG_FILE, "w").close()
        except OSError:
            pass
        self.showLog()


# ------------------------------------------------------------------ helper screens

class HelpScreen(StudioScreen):

    def __init__(self, session, title, rows):
        self.skin = frame(
            "IPKStudioHelp", list_widget(
                "list", 2, 90, 1796, 806))
        Screen.__init__(self, session)
        self.setupBase(_("Help") + ": " + title, (_("Back"), "", "", ""))
        self["headright"].setText("INFO")
        self.rows_ = rows
        self["list"] = Rows(56, (24,))
        self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
            "ok": self.close, "cancel": self.close, "red": self.close,
            "up": self.lineUp, "down": self.lineDown}, -1)
        self.onLayoutFinish.append(self.draw)

    def lineUp(self):
        self["list"].up()

    def lineDown(self):
        self["list"].down()

    def draw(self):
        self["list"].setList([[i, T(36, 0, 330, 56, k, 0, C_YELLOW, C_YELLOW),
                               T(380, 0, 1390, 56, fit(t, 1390, 24), 0, C_TEXT, C_WHITE)]
                              for i, (k, t) in enumerate(self.rows_)])


class BrowserScreen(StudioScreen):
    """Box folder browser: choose a folder (mode='dir') or a file (mode='file')."""

    def helpRows(self):
        return [("OK", _("Open the folder (or choose the file)")),
                (_("GREEN"), _("Select the highlighted folder, or the current one")),
                (_("YELLOW"), _("Bookmarks: /tmp, hdd, usb, Extensions, /etc/enigma2...")),
                (_("BLUE"), _("Parent folder")),
                (_("RED / EXIT"), _("Cancel"))]

    def __init__(
            self,
            session,
            start="/",
            mode="dir",
            pattern=None,
            title=None):
        self.skin = frame(
            "IPKStudioBrowser",
            (label(
                "path",
                36,
                92,
                1728,
                40,
                24,
                "#ffcc00") +
                '<widget name="filelist" position="20,140" size="1760,690" backgroundColor="#0e1626" '
                'backgroundColorSelected="#1e5aa8" foregroundColor="#e8edf5" foregroundColorSelected="#ffffff" '
                'scrollbarMode="showOnDemand" zPosition="2" />' +
                label(
                "hint",
                36,
                846,
                1728,
                44,
                22,
                "#8ea3c2")))
        Screen.__init__(self, session)
        self.mode = mode
        self.setupBase(
            title or _("Browse"),
            (_("Cancel"),
             _("Select") if mode == "dir" else "",
                _("Bookmarks"),
                _("Parent folder")))
        while start and start != "/" and not os.path.isdir(start):
            start = os.path.dirname(start.rstrip("/"))
        start = (start or "/").rstrip("/") + "/"
        # in folder mode files are shown too (dimmed choice), so you see what a
        # folder contains
        self["filelist"] = FileList(
            start,
            showDirectories=True,
            showFiles=True,
            matchingPattern=None if mode == "dir" else pattern)
        self["path"] = Label(start)
        self["hint"] = Label(
            _("OK: open folder") + DOT + _(
                "GREEN: select the highlighted folder (or the current "
                "one)") if mode == "dir" else _("OK: open folders and choose the file"))
        self.actions(["OkCancelActions", "ColorActions", "DirectionActions"], {
            "ok": self.ok, "cancel": self.cancel, "red": self.cancel, "green": self.select,
            "yellow": self.bookmarks, "blue": self.goParent,
            "up": self.lineUp, "down": self.lineDown,
            "left": self.pageUp, "right": self.pageDown,
        })
        self["filelist"].onSelectionChanged.append(self.showSelection)

    def lineUp(self):
        self["filelist"].up()

    def lineDown(self):
        self["filelist"].down()

    def pageUp(self):
        self["filelist"].pageUp()

    def pageDown(self):
        self["filelist"].pageDown()

    def current(self):
        return self["filelist"].getCurrentDirectory()

    def highlighted(self):
        """Full path of the highlighted entry and whether it is a folder."""
        fl = self["filelist"]
        sel = fl.getSelection() if hasattr(fl, "getSelection") else None
        if not sel or sel[0] is None:
            return None, False
        path, is_dir = sel[0], sel[1]
        if hasattr(path, "getPath"):
            path = path.getPath()
        if not is_dir and not os.path.isabs(path):
            path = os.path.join(self.current() or "/", path)
        return path, is_dir

    def showSelection(self):
        path, _d = self.highlighted()
        self["path"].setText(path or self.current() or "/")

    def ok(self):
        fl = self["filelist"]
        if fl.canDescent():
            fl.descent()
            self["path"].setText(self.current() or "/")
        elif self.mode == "file":
            path, is_dir = self.highlighted()
            if path and not is_dir:
                self.close(path)

    def select(self):
        if self.mode != "dir":
            return
        path, is_dir = self.highlighted()
        cur = self.current()
        # the ".." entry points to the parent: then the current folder is meant
        if is_dir and path and cur and len(
                path.rstrip("/")) > len(cur.rstrip("/")):
            self.close(path.rstrip("/"))
        elif cur:
            self.close(cur.rstrip("/") or "/")

    def goParent(self):
        cur = self.current()
        if cur and cur != "/":
            self.goTo(os.path.dirname(cur.rstrip("/")) or "/")

    def bookmarks(self):
        lst = [(p, p) for p in BOOKMARKS if os.path.isdir(p)]
        self.openCB(
            lambda c: c and self.goTo(
                c[1]),
            ChoiceBox,
            title=_("Bookmarks"),
            list=lst)

    def goTo(self, path):
        self["filelist"].changeDir(path.rstrip("/") + "/")
        self["path"].setText(self.current() or path)

    def cancel(self):
        self.close(None)


class ListEditorScreen(StudioScreen):
    """Depends / Conflicts / Replaces ... : + and -"""

    def helpRows(self):
        return [("OK", _("Edit the entry")), (_("GREEN"), _("Type a new entry")),
                (_("YELLOW"), _("Add an installed package")), (_("RED"), _("Remove the entry")),
                (_("BLUE / EXIT"), _("Confirm"))]

    def __init__(self, session, title, values):
        self.skin = frame("IPKStudioList", (
            list_widget("list", 2, 90, 1100, 806) + divider(1102) +
            label("help", 1130, 100, 640, 400, 24, "#d6e4f7")))
        Screen.__init__(self, session)
        self.setupBase(
            title,
            (_("- Remove"),
             _("+ Type"),
                _("+ From installed"),
                _("Done")))
        # never "values"/"items": Screen is a dict!
        self.values_ = list(values)
        self["list"] = Rows(48, (24,))
        self["help"] = Label(
            _(
                "OK: edit the highlighted entry.\nGREEN: type a name.\nYELLOW: choose among the "
                "installed packages.\nRED: remove the entry.\nBLUE or EXIT: confirm.\n\n"
                "Optional version, e.g.\nenigma2 (>= 2.0)"))
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions"],
                     {"ok": self.edit,
                      "cancel": self.done,
                      "red": self.removeEntry,
                      "green": self.add,
                      "yellow": self.pick,
                      "blue": self.done,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      })
        self.onLayoutFinish.append(self.draw)

    def lineUp(self):
        self["list"].up()

    def lineDown(self):
        self["list"].down()

    def draw(self):
        rows = [[i, T(32, 0, 1040, 48, fit(x, 1040, 24), 0)]
                for i, x in enumerate(self.values_)]
        if not rows:
            rows = [
                [-1, T(32, 0, 1040, 48, _("empty: GREEN to add"), 0, C_MUTED, C_LIGHT)]]
        idx = self["list"].getSelectedIndex() if self["list"].list else 0
        self["list"].setList(rows)
        self["list"].moveToIndex(min(idx, len(rows) - 1))
        self["headright"].setText(_("%d entries") % len(self.values_))

    def add(self):
        self.openCB(self.added, VirtualKeyBoard, title=_("New entry"), text="")

    def added(self, text):
        if text and text.strip():
            self.values_.append(text.strip())
            self.draw()
            self["list"].moveToIndex(len(self.values_) - 1)

    def edit(self):
        i = self["list"].key()
        if i is not None and i >= 0:
            self.openCB(
                lambda t: self.edited(
                    i,
                    t),
                VirtualKeyBoard,
                title=_("Edit entry"),
                text=self.values_[i])

    def edited(self, i, text):
        if text is None:
            return
        if text.strip():
            self.values_[i] = text.strip()
        else:
            del self.values_[i]
        self.draw()

    def pick(self):
        names = sorted(installed_packages().keys())
        if names:
            self.openCB(self.picked, ChoiceBox, title=_(
                "Choose a package"), list=[(n, n) for n in names])

    def picked(self, c):
        if c and c[1] not in self.values_:
            self.values_.append(c[1])
            self.draw()

    def removeEntry(self):
        i = self["list"].key()
        if i is not None and i >= 0:
            del self.values_[i]
            self.draw()

    def done(self):
        self.close(self.values_)


DEFAULT_ON = {
    "preinst": False,
    "postinst": False,
    "prerm": False,
    "postrm": True}
TEMPLATE_DIRS = [
    os.path.join(
        CFG_DIR, "scripts"), os.path.join(
            PLUGIN_DIR, "scripts")]  # user's first


def script_context(dest, package, version="", maintainer=""):
    dest = (dest or "/usr/lib/enigma2/python/Plugins/Extensions/MyPlugin").rstrip("/")
    name = os.path.basename(dest)
    return {
        "{PLUGIN_DIR}": dest,
        "{PLUGIN_NAME}": name,
        "{PLUGIN_LOWER}": name.lower(),
        "{PACKAGE}": package or "the package",
        "{VERSION}": version or "",
        "{MAINTAINER}": maintainer or ""}


def render_template(text, ctx):
    for k, val in ctx.items():
        text = text.replace(k, val)
    return text


def load_templates(name):
    """[(title, raw text)] from scripts/<name>/*.sh: the user's folder first, then the plugin's."""
    out, seen = [], set()
    for base in TEMPLATE_DIRS:
        folder = os.path.join(base, name)
        try:
            files = sorted(f for f in os.listdir(folder) if f.endswith(".sh"))
        except OSError:
            continue
        for f in files:
            if f in seen:
                continue
            seen.add(f)
            raw = _read(os.path.join(folder, f))
            title = f[:-3]
            lines = []
            for line in raw.split("\n"):
                if line.startswith("# @title:"):
                    title = line[9:].strip()
                else:
                    lines.append(line)
            out.append((title, "\n".join(lines).strip("\n") + "\n"))
    return out


def default_script(name, ctx):
    """The default script of a type: the first template of its folder."""
    t = load_templates(name)
    if t:
        return render_template(t[0][1], ctx)
    return "#!/bin/sh\nexit 0\n"


def script_templates(name, ctx):
    return [(render_template(title, ctx), render_template(text, ctx))
            for title, text in load_templates(name)]


class ScriptScreen(StudioScreen):
    """Line editor for preinst / postinst / prerm / postrm."""

    def helpRows(self):
        return [("OK",
                 _("Edit the line with the virtual keyboard")),
                (_("GREEN"),
                 _("New line below")),
                (_("RED"),
                 _("Delete the line")),
                (_("YELLOW"),
                 _("Templates (scripts/ folder of the plugin "
                    "and /etc/enigma2/ipkmaker/scripts)")),
                (_("BLUE"),
                 _("Load a .sh file, clear all")),
                (_("EXIT"),
                 _("Confirm"))]

    def __init__(self, session, name, content, ctx):
        self.skin = frame("IPKStudioScript", (
            list_widget("list", 2, 90, 1796, 750) +
            label("hint", 36, 850, 1728, 44, 21, "#8ea3c2")))
        Screen.__init__(self, session)
        self.setupBase(
            _("Script: %s") %
            name,
            (_("- Line"),
             _("+ Line"),
                _("Templates"),
                _("More...")))
        self.name, self.ctx = name, ctx
        self.lines = (
            content or "").rstrip("\n").split("\n") if (
            content or "").strip() else []
        self["list"] = Rows(40, (22,))
        self["hint"] = Label(
            _("OK: edit the line") +
            DOT +
            _("GREEN: new line below") +
            DOT +
            _("EXIT: confirm") +
            DOT +
            _("long scripts: write them on a PC and load them as .sh"))
        self.actions(["OkCancelActions",
                      "ColorActions",
                      "DirectionActions"],
                     {"ok": self.editLine,
                      "cancel": self.done,
                      "red": self.deleteLine,
                      "green": self.addLine,
                      "yellow": self.templates,
                      "blue": self.more,
                      "up": self.lineUp,
                      "down": self.lineDown,
                      "left": self.pageUp,
                      "right": self.pageDown,
                      })
        self.onLayoutFinish.append(self.draw)

    def lineUp(self):
        self["list"].up()

    def lineDown(self):
        self["list"].down()

    def pageUp(self):
        self["list"].pageUp()

    def pageDown(self):
        self["list"].pageDown()

    def draw(self, select=None):
        rows = []
        for i, line in enumerate(self.lines):
            col = C_MUTED if line.lstrip().startswith("#") else C_TEXT
            rows.append([i, T(20, 0, 70, 40, "%d" % (i + 1), 0, C_MUTED, C_LIGHT, RIGHT), T(
                110, 0, 1660, 40, fit(line.replace("\t", "    "), 1660, 22), 0, col, C_WHITE)])
        if not rows:
            rows = [[-1,
                     T(110,
                       0,
                       1660,
                       40,
                       _("empty: the script will not be included. YELLOW: templates, "
                         "GREEN: new line"),
                         0,
                         C_MUTED,
                         C_LIGHT)]]
        idx = self["list"].getSelectedIndex() if self["list"].list else 0
        self["list"].setList(rows)
        self["list"].moveToIndex(
            min(select if select is not None else idx, len(rows) - 1))
        self["headright"].setText(_("%d lines") %
                                  len(self.lines) if self.lines else _("empty"))

    def current(self):
        i = self["list"].key()
        return i if i is not None and i >= 0 else None

    def editLine(self):
        i = self.current()
        if i is None:
            self.addLine()
            return
        self.openCB(
            lambda t: self.lineEdited(
                i, t), VirtualKeyBoard, title=_("Line %d") %
            (i + 1), text=self.lines[i])

    def lineEdited(self, i, text):
        if text is not None:
            self.lines[i] = text
            self.draw()

    def addLine(self):
        i = self.current()
        pos = (i + 1) if i is not None else len(self.lines)
        if not self.lines:
            self.lines = ["#!/bin/sh", "exit 0"]
            pos = 1
        self.openCB(
            lambda t: self.lineAdded(
                pos,
                t),
            VirtualKeyBoard,
            title=_("New line"),
            text="")

    def lineAdded(self, pos, text):
        if text is not None:
            self.lines.insert(pos, text)
            self.draw(pos)

    def deleteLine(self):
        i = self.current()
        if i is not None:
            del self.lines[i]
            self.draw()

    def templates(self):
        lst = script_templates(self.name, self.ctx)
        if not lst:
            self.message(
                _("No templates found in %s") %
                " / ".join(TEMPLATE_DIRS))
            return
        self.openCB(
            self.templateChosen,
            ChoiceBox,
            title=_("Templates for %s") %
            self.name,
            list=lst)

    def templateChosen(self, c):
        if c:
            self.lines = c[1].rstrip("\n").split("\n")
            self.draw(0)

    def more(self):
        lst = [(_("Load a .sh file from the box..."), "load"),
               (_("Clear all"), "clear")]
        self.openCB(
            self.moreChosen,
            ChoiceBox,
            title=_("Script: %s") %
            self.name,
            list=lst)

    def moreChosen(self, c):
        if not c:
            return
        if c[1] == "load":
            self.openCB(
                self.loaded,
                BrowserScreen,
                start="/tmp/",
                mode="file",
                pattern=r"(?i)^.*\.(sh|txt)$",
                title=_("Load script %s") %
                self.name)
        elif c[1] == "clear":
            self.lines = []
            self.draw(0)

    def loaded(self, path):
        if path:
            self.lines = _read(path).rstrip("\n").split("\n")
            self.draw(0)

    def done(self):
        self.close("\n".join(self.lines) + "\n" if self.lines else "")


# ------------------------------------------------------------------ start

def main(session, **kwargs):
    session.open(IPKStudio)


def Plugins(**kwargs):
    return [
        PluginDescriptor(
            name=PLUGIN_NAME,
            description=_("Build, install and unpack .ipk packages"),
            where=[
                PluginDescriptor.WHERE_PLUGINMENU,
                PluginDescriptor.WHERE_EXTENSIONSMENU],
            icon="images/%s/logo.png" %
            os.path.basename(IMG),
            fnc=main)]
