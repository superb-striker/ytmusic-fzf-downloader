"""Render one fzf metadata preview and its cached thumbnail, when available."""

import hashlib
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import time
import tty
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def _supports_kitty_graphics():
    if os.environ.get("KITTY_WINDOW_ID") or \
       os.environ.get("GHOSTTY_RESOURCES_DIR") or \
       os.environ.get("WEZTERM_PANE") or \
       os.environ.get("WEZTERM_EXECUTABLE"):
        return True
    term = os.environ.get("TERM", "").lower()
    if "kitty" in term or "ghostty" in term:
        return True
    term_program = os.environ.get("TERM_PROGRAM", "").lower()
    if term_program in {"kitty", "ghostty", "wezterm"}:
        return True
    konsole_version = os.environ.get("KONSOLE_VERSION", "")
    return bool(konsole_version.isdigit() and int(konsole_version) >= 220400)


def _supports_sixels():
    if os.environ.get("WT_SESSION"):
        return True
    term = os.environ.get("TERM", "").lower()
    if any(name in term for name in ("foot", "sixel", "mlterm", "yaft", "contour")):
        return True
    term_program = os.environ.get("TERM_PROGRAM", "").lower()
    return term_program in {"foot", "mintty", "contour"}


_DA1_SIXEL_RE = re.compile(rb"\x1b\[\?(?:[0-9]*;)*4(?:;[0-9]*)*c")
_DA1_REPLY_RE = re.compile(rb"\x1b\[\?[0-9;]*c")


def _probe_terminal_graphics(timeout=0.15):
    try:
        tty_fd = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return b""
    old_attrs = None
    try:
        old_attrs = termios.tcgetattr(tty_fd)
        tty.setraw(tty_fd)
        # Query Kitty graphics support first, then DA1 so VT terminals reply immediately.
        os.write(tty_fd, b"\x1b_Gi=31,s=1,v=1,a=q,t=d,f=24;AAAA\x1b\\\x1b[c")

        response = bytearray()
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            readable, _, _ = select.select([tty_fd], [], [], remaining)
            if not readable:
                break
            chunk = os.read(tty_fd, 4096)
            if not chunk:
                break
            response.extend(chunk)
            if _DA1_REPLY_RE.search(response):
                break
        return bytes(response)
    except (OSError, termios.error):
        return b""
    finally:
        if old_attrs is not None:
            try:
                termios.tcsetattr(tty_fd, termios.TCSADRAIN, old_attrs)
            except (OSError, termios.error):
                pass
        os.close(tty_fd)


def detect_image_protocol(probe=False):
    if _supports_kitty_graphics():
        return "kitty"
    probed = _probe_terminal_graphics() if probe else b""
    if b"\x1b_Gi=31;OK" in probed:
        return "kitty"
    if _supports_sixels() or _DA1_SIXEL_RE.search(probed):
        return "sixels"
    return "symbols"


def cached_thumbnail(url):
    if not url:
        return None
    cache_dir = Path.home() / ".cache" / "ytmusic-fzf-downloader" / "thumbnails"
    cache_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(url.split("?", 1)[0]).suffix
    if suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".img"
    target = cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}{suffix}"
    if target.is_file():
        return target

    temporary = None
    try:
        request = Request(url, headers={"User-Agent": "ytmusic-fzf-downloader/1.0"})
        with urlopen(request, timeout=3) as response:
            data = response.read(5 * 1024 * 1024 + 1)
        if len(data) > 5 * 1024 * 1024:
            return None
        with tempfile.NamedTemporaryFile(dir=cache_dir, delete=False) as image_file:
            temporary = Path(image_file.name)
            image_file.write(data)
        temporary.replace(target)
        return target
    except (OSError, URLError, ValueError):
        if temporary:
            temporary.unlink(missing_ok=True)
        return None


def main(args):
    labels = ("Title", "Type", "Author", "Artists", "Album", "Release year", "Duration")
    values = args[:7]
    thumbnail_url = args[7] if len(args) > 7 else ""
    image_protocol = os.environ.get("YTMUSIC_PREVIEW_IMAGE_PROTOCOL") or detect_image_protocol()
    if image_protocol not in {"kitty", "sixels", "symbols"}:
        image_protocol = detect_image_protocol()
    if image_protocol == "kitty":
        print("\x1b_Ga=d,d=A,q=2\x1b\\", end="")
    for label, value in zip(labels, values):
        if value.strip():
            print(f"{label}: {value}")

    image_path = cached_thumbnail(thumbnail_url)
    chafa = shutil.which("chafa")
    if image_path and chafa:
        result = subprocess.run(
            [chafa, "--format", image_protocol, "--size", "50x10", str(image_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0 and result.stdout:
            print(result.stdout, end="")


if __name__ == "__main__":
    main(sys.argv[1:])
