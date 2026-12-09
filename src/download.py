import os
import re
import subprocess
import tempfile
from pathlib import Path

from mutagen import MutagenError

import config
from audio_tags import AUDIO_HANDLERS, read_youtube_id, write_youtube_id
from lyrics import get_lyrics_for_song
from ytmusic_client import yt

AUDIO_EXTENSIONS = set(AUDIO_HANDLERS)


def sanitize(name):
    """Make a single, nonempty filesystem component (including dot-only names)."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', '_', str(name)).strip().rstrip('. ')
    return name or "Unknown"


def artist_names(artists):
    if isinstance(artists, str):
        artists = [artists]
    names = []
    for artist in artists or []:
        name = artist.get("name") if isinstance(artist, dict) else artist
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
    return names


def primary_artist(artists):
    return next(iter(artist_names(artists)), "Unknown Artist")


def find_downloaded(video_id):
    """Find real audio, ignoring feature links, artwork and incomplete downloads."""
    candidates = []
    for path in config.music_dir.rglob("*"):
        if (path.suffix.lower() not in AUDIO_EXTENSIONS or path.is_symlink() or not path.is_file()):
            continue
        stored_id = read_youtube_id(path)
        if stored_id == video_id or (not stored_id and f"[{video_id}]" in path.name):
            candidates.append(path)
    candidates.sort(key=str)
    return candidates[0].resolve() if candidates else None


def is_already_downloaded(video_id):
    return find_downloaded(video_id) is not None


def remove_filename_id(source, video_id):
    """Remove our filename suffix without overwriting another track."""
    stem = source.stem.removesuffix(f" [{video_id}]")
    if stem == source.stem:
        return source
    number = 1
    while True:
        suffix = f" ({number})" if number > 1 else ""
        destination = source.with_name(f"{stem}{suffix}{source.suffix}")
        try:
            # Creating a hard link fails if the destination already exists.
            os.link(source, destination)
        except FileExistsError:
            number += 1
            continue
        source.unlink()
        return destination


common_args = [
    "yt-dlp",
    "-x",
    "--audio-format", config.audio_format,
    "--audio-quality", config.audio_quality,
]

if config.cookies_from_browser:
    common_args += ["--cookies-from-browser", config.cookies_from_browser]
if config.keep_video:
    common_args += ["--keep-video"]
if config.embed_thumbnail:
    common_args += ["--embed-thumbnail"]
if config.embed_metadata:
    common_args += ["--embed-metadata"]


def performers(track):
    """Credits are optional; older APIs and failed requests use existing artists."""
    if track.get("creditsBrowseId"):
        try:
            credits = yt.get_song_credits(track["creditsBrowseId"])
            names = artist_names((credits.get("performed_by") or {}).get("data"))
            if names:
                return names
        except Exception:
            print("\x1b[31m Encountered failure during credit resolution.\x1b[0m")
    return artist_names(track.get("artists"))


def link_performers(track, source, canonical_artist, collection):
    seen = {sanitize(canonical_artist)}
    for name in performers(track):
        artist = sanitize(name)
        if artist in seen:
            continue
        seen.add(artist)
        directory = config.music_dir / artist / "Features" / collection
        directory.mkdir(parents=True, exist_ok=True)
        link = directory / source.name
        if link.is_symlink():
            if link.resolve() == source.resolve():
                continue
            link.unlink()
        elif link.exists():
            print(f"\x1b[32m Leaving existing file untouched: {link} \x1b[0m")
            continue
        link.symlink_to(os.path.relpath(source, directory.resolve()))


def _download_track(track, directory, canonical_artist, collection, force, link_features,
                    track_number=None):
    video_id = track.get("videoId") or track["id"]
    source = find_downloaded(video_id)
    if source and not force:
        print(f"\x1b[32m {track['title']} already downloaded. \x1b[0m")
    else:
        directory.mkdir(parents=True, exist_ok=True)
        title = sanitize(track["title"])
        prefix = f"{int(track_number):02d}." if track_number is not None else ""
        # Escape literal percent signs in metadata before using a yt-dlp template.
        filename = f"{prefix}{title} [{video_id}]".replace("%", "%%") + ".%(ext)s"
        # after_move reports the final audio path after extraction/embedding, avoiding
        # guesses that might pick a thumbnail or a retained intermediate video.
        with tempfile.TemporaryDirectory(prefix="ytmpnd-") as temporary:
            record = Path(temporary) / "downloaded.txt"
            subprocess.run(
                common_args + ["--no-simulate", "--print-to-file", "after_move:filepath",
                               str(record), "-o", filename,
                               f"https://youtube.com/watch?v={video_id}"],
                cwd=directory, check=True,
            )
            get_lyrics_for_song(video_id, title, directory)
            source = None
            if record.is_file():
                for line in record.read_text().splitlines():
                    candidate = Path(line)
                    if not candidate.is_absolute():
                        candidate = directory / candidate
                    if candidate.is_file() and not candidate.is_symlink():
                        source = candidate.resolve()
        if source:
            try:
                if write_youtube_id(source, video_id):
                    if read_youtube_id(source) != video_id:
                        raise ValueError("YouTube ID tag could not be verified")
                    source = remove_filename_id(source, video_id)
            except (MutagenError, OSError, ValueError) as error:
                print(f"\x1b[31m Could not finish tagging or naming {source}: {error} \x1b[0m")
    if link_features and source:
        link_performers(track, source, canonical_artist, collection)
    return source


def download_song(item, force, link_features=False):
    artist = primary_artist(item.get("artists"))
    directory = config.music_dir / sanitize(artist) / "Singles"
    _download_track(item, directory, artist, "Singles", force, link_features)


def download_selected_songs(selected_songs, force, link_features=False):
    for song in selected_songs:
        download_song(song, force, link_features)


def download_selected_songs_in_album(selected_tracks, album_dir, force, link_features=False):
    for track in selected_tracks:
        _download_track(track, album_dir, album_dir.parent.name, album_dir.name,
                        force, link_features, track.get("trackNumber"))

def get_track_directory(track):
    album = track.get("album")
    if isinstance(album, dict):
        album_name = album.get("name")
    elif isinstance(album, str):
        album_name = album
    else:
        album_name = None
    artist = primary_artist(track.get("artists"))
    if album_name:
        album_artist = artist
        if isinstance(album, dict) and album.get("artists"):
            album_artist = primary_artist(album["artists"])
        directory = (
            config.music_dir
            / sanitize(album_artist)
            / sanitize(album_name)
        )
        return directory, album_artist, album_name
    directory = config.music_dir / sanitize(artist) / "Singles"
    return directory, artist, "Singles"

def download_selected_songs_in_playlist(selected_tracks, playlist_name, force, link_features=False):
    playlist_path = config.music_dir / f"{sanitize(playlist_name)}.m3u"
    existing_entries = set()
    if playlist_path.exists():
        for line in playlist_path.read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#"):
                existing_entries.add(line)

    playlist_entries = []
    for track in selected_tracks:
        directory, artist, collection = get_track_directory(track)
        source = _download_track(track,directory, artist, collection,
                                 force, link_features, track.get("trackNumber"))
        if source and source.is_file():
            relative_path = os.path.relpath(source, config.music_dir)
            if relative_path not in existing_entries:
                playlist_entries.append((track, relative_path))
                existing_entries.add(relative_path)

    # Rewrite the complete playlist, preserving previous entries.
    with playlist_path.open("w", encoding="utf-8") as playlist:
        playlist.write("#EXTM3U\n")
        for relative_path in existing_entries:
            source = config.music_dir / relative_path
            playlist.write(f"#EXTINF:-1,{source.stem}\n")
            playlist.write(f"{relative_path}\n")
