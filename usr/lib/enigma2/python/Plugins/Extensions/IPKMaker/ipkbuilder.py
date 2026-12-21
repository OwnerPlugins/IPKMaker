# -*- coding: utf-8 -*-
"""
ipkbuilder - build, read and unpack .ipk (opkg) packages in pure Python.
Works on the Enigma2 box and on a PC (Linux/Windows).

An .ipk is an "ar" archive with:  debian-binary, control.tar.gz, data.tar.gz

Command line (also on a PC):
  python ipkbuilder.py build  <root_dir_with_CONTROL> [output_dir]
  python ipkbuilder.py unpack <file.ipk> <dest_dir>
  python ipkbuilder.py info   <file.ipk>
  python ipkbuilder.py index  <dir_with_ipks>        (writes Packages and Packages.gz)
"""
from __future__ import absolute_import, print_function

import gzip
import hashlib
import io
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
from collections import OrderedDict

CONTROL_ORDER = ["Package", "Version", "Description", "Section", "Priority",
                 "Maintainer", "License", "Architecture", "OE", "Homepage",
                 "Depends", "Recommends", "Conflicts", "Replaces", "Provides",
                 "Source"]
REQUIRED = ["Package", "Version", "Description", "Maintainer", "Architecture"]
SCRIPT_NAMES = ["preinst", "postinst", "prerm", "postrm"]
# fields added by opkg at runtime: never copied into a new package
RUNTIME_FIELDS = ["Status", "Installed-Time", "Installed-Size", "Filename",
                  "Size", "MD5Sum", "MD5sum", "SHA256sum", "Auto-Installed"]
SKIP_DIRS_ALWAYS = (".git", ".svn", ".hg", ".idea", ".vscode")
SKIP_DIRS_PYC = ("__pycache__",)
SKIP_EXT_PYC = (".pyc", ".pyo")
CONTROL_DIRS = ("CONTROL", "DEBIAN")


class IPKError(Exception):
    pass


# ---------------------------------------------------------------- text

def _to_text(s):
    if s is None:
        return u""
    if isinstance(s, bytes):
        return s.decode("utf-8", "replace")
    try:
        return u"" + s
    except UnicodeDecodeError:  # py2 non-ascii str
        return s.decode("utf-8", "replace")


def _to_bytes(s):
    if isinstance(s, bytes):
        return s
    return s.encode("utf-8")


def normalize_newlines(text):
    """CRLF/CR -> LF (scripts written on Windows do not run on the box)."""
    return _to_text(text).replace(u"\r\n", u"\n").replace(u"\r", u"\n")


# ---------------------------------------------------------------- control

def parse_control(text):
    fields = OrderedDict()
    last = None
    for line in normalize_newlines(text).split(u"\n"):
        if not line.strip():
            continue
        if line[0] in u" \t" and last:
            fields[last] += u"\n" + line.strip()
            continue
        if u":" in line:
            k, v = line.split(u":", 1)
            k = k.strip()
            fields[k] = v.strip()
            last = k
    return fields


def format_control(fields):
    keys = [k for k in CONTROL_ORDER if k in fields]
    keys += [k for k in fields if k not in CONTROL_ORDER]
    out = []
    for k in keys:
        v = normalize_newlines(fields.get(k)).strip()
        if not v:
            continue
        lines = v.split(u"\n")
        out.append(u"%s: %s" % (k, lines[0].strip()))
        for extra in lines[1:]:
            out.append(u" " + extra.strip() if extra.strip() else u" .")
    return u"\n".join(out) + u"\n"


def validate_control(fields, required=None):
    """Returns (errors, warnings)."""
    errors, warnings = [], []
    for k in (REQUIRED if required is None else required):
        if not _to_text(fields.get(k)).strip():
            errors.append(u"Missing required field: %s" % k)
    pkg = _to_text(fields.get("Package")).strip()
    if pkg and not re.match(u"^[a-z0-9][a-z0-9.+-]*$", pkg):
        errors.append(
            u"Invalid package name: use only lowercase letters, "
            u"digits and . + -  (e.g. enigma2-plugin-extensions-myplugin)")
    ver = _to_text(fields.get("Version")).strip()
    if ver and not re.match(u"^[0-9A-Za-z.+~:-]+$", ver):
        errors.append(
            u"Invalid version: no spaces or '_' (e.g. 1.0 or 1.0-r1)")
    elif ver and not re.match(u"^([0-9]+:)?[0-9]", ver):
        warnings.append(u"The version does not start with a digit: opkg may "
                        u"compare it badly when updating")
    if pkg and not pkg.startswith(u"enigma2-"):
        warnings.append(
            u"The name does not start with 'enigma2-': fine for libraries and "
            u"binaries, plugins use enigma2-plugin-<type>-<name>")
    return errors, warnings


def ipk_filename(fields):
    ver = _to_text(fields.get("Version")).strip()
    # the epoch is not part of the file name
    ver = re.sub(u"^[0-9]+:", u"", ver)
    return u"%s_%s_%s.ipk" % (_to_text(fields.get("Package")).strip(), ver,
                              _to_text(fields.get("Architecture")).strip())


# ---------------------------------------------------------------- collecting files

def _skip_dir(name, exclude_pyc):
    return name in SKIP_DIRS_ALWAYS or (exclude_pyc and name in SKIP_DIRS_PYC)


def _skip_file(name, exclude_pyc):
    return exclude_pyc and name.lower().endswith(SKIP_EXT_PYC)


def _pjoin(*parts):
    p = u"/".join(_to_text(x).strip(u"/")
                  for x in parts if x and x not in (u".", "."))
    return u"/" + p if p else u"/"


def collect_folder(src, dest, exclude_pyc=True):
    """Folder `src` (on disk) that will be installed in `dest` on the box."""
    src = os.path.abspath(src)
    if not os.path.isdir(src):
        raise IPKError(u"Source folder not found: %s" % _to_text(src))
    dest = _pjoin(dest)
    if dest == u"/":
        raise IPKError(u"The install path on the box cannot be the root '/'")
    entries = [(src, dest)]
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if not _skip_dir(d, exclude_pyc))
        rel = os.path.relpath(root, src).replace(os.sep, "/")
        for d in dirs:
            entries.append((os.path.join(root, d), _pjoin(dest, rel, d)))
        for f in sorted(files):
            if _skip_file(f, exclude_pyc):
                continue
            entries.append((os.path.join(root, f), _pjoin(dest, rel, f)))
    return entries


def find_control_dir(root):
    for name in CONTROL_DIRS:
        p = os.path.join(root, name)
        if os.path.isfile(os.path.join(p, "control")):
            return p
    return None


def collect_rootdir(root, exclude_pyc=True):
    """opkg-build style folder: CONTROL/ + filesystem tree (usr/, etc/ ...)."""
    root = os.path.abspath(root)
    entries = []
    for name in sorted(os.listdir(root)):
        if name in CONTROL_DIRS or _skip_dir(name, exclude_pyc):
            continue
        p = os.path.join(root, name)
        if os.path.isdir(p) and not os.path.islink(p):
            entries.extend(collect_folder(p, _pjoin(name), exclude_pyc))
        elif not _skip_file(name, exclude_pyc):
            entries.append((p, _pjoin(name)))
    return entries


def collect_paths(paths):
    """Absolute paths taken as they are (e.g. from the .list of an installed package)."""
    entries = []
    for p in paths:
        p = _to_text(p).strip()
        if p and os.path.lexists(p):
            entries.append((p, _pjoin(p)))
    return entries


def read_control_dir(root):
    """Reads CONTROL/ (or DEBIAN/): returns (fields, scripts, conffiles)."""
    cdir = find_control_dir(root)
    if not cdir:
        return None, {}, []
    with open(os.path.join(cdir, "control"), "rb") as f:
        fields = parse_control(f.read())
    scripts = {}
    for n in SCRIPT_NAMES:
        p = os.path.join(cdir, n)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                scripts[n] = normalize_newlines(f.read())
    conffiles = []
    p = os.path.join(cdir, "conffiles")
    if os.path.isfile(p):
        with open(p, "rb") as f:
            conffiles = [
                line.strip() for line in normalize_newlines(
                    f.read()).split(u"\n") if line.strip()]
    return fields, scripts, conffiles


# ---------------------------------------------------------------- tar / ar

def _root_info(ti, mtime=None):
    ti.uid = ti.gid = 0
    ti.uname = ti.gname = "root"
    if mtime is not None:
        ti.mtime = mtime
    return ti


def _tar_dir(t, name, mtime):
    ti = tarfile.TarInfo(name)
    ti.type = tarfile.DIRTYPE
    ti.mode = 0o755
    t.addfile(_root_info(ti, mtime))


def _tar_bytes(t, name, data, mode, mtime):
    data = _to_bytes(data)
    ti = tarfile.TarInfo(name)
    ti.size = len(data)
    ti.mode = mode
    t.addfile(_root_info(ti, mtime), io.BytesIO(data))


def _guess_exec(arcpath):
    a = arcpath.lower()
    return a.endswith(
        ".sh") or "/bin/" in a or "/sbin/" in a or "/init.d/" in a


def _ar_header(name, size, mtime):
    h = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, mtime, 0, 0, "100644", size)
    return h.encode("ascii")


def _ar_member(f, name, data, mtime):
    f.write(_ar_header(name, len(data), mtime))
    f.write(data)
    if len(data) % 2:
        f.write(b"\n")


def build_ipk(fields, entries, out_dir, scripts=None, conffiles=None,
              filename=None, fix_modes=None, required=None):
    """
    fields   : control fields
    entries  : list of (source_path, path_on_box) from collect_*()
    out_dir  : folder where the .ipk is written
    scripts  : dict {"postinst": "...", ...}
    fix_modes: force 755/644 permissions (automatic on Windows)
    Returns the path of the new .ipk.
    """
    errors, _w = validate_control(fields, required)
    if errors:
        raise IPKError(u"\n".join(errors))
    if not entries:
        raise IPKError(u"No files to put in the package")
    if fix_modes is None:
        fix_modes = (os.name == "nt")
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    clean = OrderedDict((k, v) for k, v in fields.items()
                        if k not in RUNTIME_FIELDS and _to_text(v).strip())
    mtime = int(time.time())

    # --- control.tar.gz
    cbio = io.BytesIO()
    t = tarfile.open(fileobj=cbio, mode="w:gz", format=tarfile.GNU_FORMAT)
    try:
        _tar_dir(t, "./", mtime)
        _tar_bytes(t, "./control", format_control(clean), 0o644, mtime)
        for n in SCRIPT_NAMES:
            s = normalize_newlines((scripts or {}).get(n, u""))
            if not s.strip():
                continue
            if not s.startswith(u"#!"):
                s = u"#!/bin/sh\n" + s
            if not s.endswith(u"\n"):
                s += u"\n"
            _tar_bytes(t, "./" + n, s, 0o755, mtime)
        if conffiles:
            cf = u"\n".join(_to_text(c).strip()
                            for c in conffiles if _to_text(c).strip())
            if cf:
                _tar_bytes(t, "./conffiles", cf + u"\n", 0o644, mtime)
    finally:
        t.close()
    control_data = cbio.getvalue()

    # --- data.tar.gz (temporary file: it can be large)
    fd, tmpdata = tempfile.mkstemp(prefix=".ipkdata-", dir=out_dir)
    os.close(fd)
    out_path = os.path.join(out_dir, filename or ipk_filename(clean))
    try:
        t = tarfile.open(tmpdata, mode="w:gz", format=tarfile.GNU_FORMAT)
        try:
            _tar_dir(t, "./", mtime)
            added = set()
            for src, arc in entries:
                arc = _pjoin(arc)
                parts = arc.strip(u"/").split(u"/")
                for i in range(1, len(parts)):
                    d = u"./" + u"/".join(parts[:i])
                    if d not in added:
                        _tar_dir(t, d, mtime)
                        added.add(d)
                name = u"." + arc
                if name in added:
                    continue
                ti = t.gettarinfo(src, name)
                if ti is None:  # socket, fifo...
                    continue
                _root_info(ti)
                if fix_modes:
                    ti.mode = 0o755 if (
                        ti.isdir() or _guess_exec(arc)) else 0o644
                if ti.isreg():
                    with open(src, "rb") as f:
                        t.addfile(ti, f)
                else:
                    t.addfile(ti)
                added.add(name)
        finally:
            t.close()

        with open(out_path, "wb") as f:
            f.write(b"!<arch>\n")
            _ar_member(f, "debian-binary", b"2.0\n", mtime)
            _ar_member(f, "control.tar.gz", control_data, mtime)
            size = os.path.getsize(tmpdata)
            f.write(_ar_header("data.tar.gz", size, mtime))
            with open(tmpdata, "rb") as d:
                shutil.copyfileobj(d, f)
            if size % 2:
                f.write(b"\n")
    finally:
        try:
            os.remove(tmpdata)
        except OSError:
            pass
    return out_path


# ---------------------------------------------------------------- reading

def _read_members(path, wanted=None):
    """Members of the .ipk archive. With `wanted` (prefixes) only those are read."""
    def ok(name):
        return wanted is None or any(name.startswith(w) for w in wanted)
    with open(path, "rb") as f:
        magic = f.read(8)
        if magic == b"!<arch>\n":
            members = OrderedDict()
            while True:
                hdr = f.read(60)
                if len(hdr) < 60:
                    break
                name = hdr[:16].decode("ascii", "replace").strip().rstrip("/")
                size = int(hdr[48:58].decode("ascii").strip() or 0)
                if ok(name):
                    members[name] = f.read(size)
                else:
                    f.seek(size, 1)
                if size % 2:
                    f.seek(1, 1)
            return members
    # old ipkg format: outer tar.gz
    try:
        t = tarfile.open(path, "r:*")
    except tarfile.TarError:
        raise IPKError(u"Not a valid .ipk package")
    members = OrderedDict()
    for m in t.getmembers():
        n = os.path.basename(m.name)
        if m.isfile() and ok(n):
            members[n] = t.extractfile(m).read()
    t.close()
    return members


def _open_inner(members, prefix):
    for name, data in members.items():
        if name.startswith(prefix):
            try:
                return tarfile.open(fileobj=io.BytesIO(data), mode="r:*")
            except tarfile.TarError:
                raise IPKError(u"Cannot open %s (compression not supported "
                               u"by this Python?)" % name)
    raise IPKError(u"%s not found in the package" % prefix)


def read_ipk_control(path):
    t = _open_inner(_read_members(path, ["control.tar"]), "control.tar")
    try:
        for m in t.getmembers():
            if m.name.lstrip("./") == "control":
                return parse_control(t.extractfile(m).read())
    finally:
        t.close()
    raise IPKError(u"Missing control file")


def read_ipk_scripts(path):
    """Names of the scripts inside control.tar."""
    t = _open_inner(_read_members(path, ["control.tar"]), "control.tar")
    try:
        return [n for n in SCRIPT_NAMES
                if any(m.name.lstrip("./") == n for m in t.getmembers())]
    finally:
        t.close()


def list_ipk_files(path):
    """Paths (on the box) of the files in the package, folders excluded."""
    t = _open_inner(_read_members(path, ["data.tar"]), "data.tar")
    try:
        return [u"/" + _to_text(m.name).lstrip(u"./")
                for m in t.getmembers() if not m.isdir()]
    finally:
        t.close()


def _safe_extract(t, dest):
    dest_real = os.path.realpath(dest)
    for m in t.getmembers():
        name = m.name.replace("\\", "/").lstrip("/")
        while name.startswith("./"):
            name = name[2:]
        if not name or name == ".":
            continue
        if ".." in name.split("/"):
            continue
        target = os.path.join(dest, *name.split("/"))
        parent = os.path.dirname(target)
        if m.isdir():
            if not os.path.isdir(target):
                os.makedirs(target)
            continue
        if not os.path.isdir(parent):
            os.makedirs(parent)
        if not os.path.realpath(parent).startswith(dest_real):
            continue  # would go through a link outside the folder
        if os.path.lexists(target):
            os.remove(target)
        if m.issym():
            try:
                os.symlink(m.linkname, target)
            except (OSError, AttributeError, NotImplementedError):
                pass
        elif m.isfile():
            with open(target, "wb") as out:
                shutil.copyfileobj(t.extractfile(m), out)
            try:
                os.chmod(target, m.mode & 0o777)
            except OSError:
                pass


def unpack_ipk(path, dest):
    """Unpacks into dest/ : CONTROL/ + file tree (ready to be rebuilt)."""
    members = _read_members(path)
    if not os.path.isdir(dest):
        os.makedirs(dest)
    for prefix, sub in (("control.tar", "CONTROL"), ("data.tar", "")):
        t = _open_inner(members, prefix)
        try:
            _safe_extract(t, os.path.join(dest, sub) if sub else dest)
        finally:
            t.close()
    return dest


def make_index(folder):
    """Writes Packages and Packages.gz (opkg feed) for all .ipk in the folder."""
    blocks = []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".ipk"):
            continue
        p = os.path.join(folder, name)
        fields = read_ipk_control(p)
        for k in RUNTIME_FIELDS:
            fields.pop(k, None)
        md5, sha = hashlib.md5(), hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                md5.update(chunk)
                sha.update(chunk)
        fields["Filename"] = _to_text(name)
        fields["Size"] = u"%d" % os.path.getsize(p)
        fields["MD5Sum"] = _to_text(md5.hexdigest())
        fields["SHA256sum"] = _to_text(sha.hexdigest())
        blocks.append(format_control(fields))
    text = _to_bytes(u"\n".join(blocks))
    with open(os.path.join(folder, "Packages"), "wb") as f:
        f.write(text)
    g = gzip.open(os.path.join(folder, "Packages.gz"), "wb")
    try:
        g.write(text)
    finally:
        g.close()
    return len(blocks)


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return (u"%d %s" if unit == "B" else u"%.1f %s") % (n, unit)
        n /= 1024.0


# ---------------------------------------------------------------- CLI

def _main(argv):
    if len(argv) < 3 or argv[1] not in ("build", "unpack", "info", "index"):
        print(__doc__)
        return 1
    cmd = argv[1]
    try:
        if cmd == "build":
            root = argv[2]
            out = argv[3] if len(argv) > 3 else os.getcwd()
            fields, scripts, conffiles = read_control_dir(root)
            if fields is None:
                raise IPKError(
                    u"Missing CONTROL/control in %s" %
                    _to_text(root))
            errors, warnings = validate_control(fields)
            for w in warnings:
                print(u"Warning: " + w)
            p = build_ipk(
                fields,
                collect_rootdir(root),
                out,
                scripts,
                conffiles)
            print(
                u"Created: %s (%s)" %
                (_to_text(p), human_size(
                    os.path.getsize(p))))
        elif cmd == "unpack":
            print(
                u"Unpacked into: %s" %
                _to_text(
                    unpack_ipk(
                        argv[2],
                        argv[3])))
        elif cmd == "info":
            sys.stdout.write(format_control(read_ipk_control(argv[2])))
        elif cmd == "index":
            print(u"Indexed packages: %d" % make_index(argv[2]))
    except (IPKError, OSError, IOError) as e:
        print(u"Error: %s" % _to_text(str(e)))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
