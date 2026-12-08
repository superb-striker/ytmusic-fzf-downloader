import sys

import questionary

import config
from download import primary_artist
from metadata import _album_text, _artists_text, _metadata, _thumbnail_url
from style import style_settings
from ytmusic_client import yt


def get_all_songs(artist):
    songs_section = artist.get("songs", {})
    if songs_section.get("browseId"):
        all_songs = yt.get_playlist(
            songs_section["browseId"],
            limit = None,
        )["tracks"]
    else:
        all_songs = songs_section.get("results", [])
    items = []
    for s in all_songs:
        album = s["album"]["name"] if s.get("album") else ""
        items.append({
            "type": "song", 
            "title": s["title"], 
            "sub": album,
            "id": s["videoId"],
            "artists": s.get("artists") or [{"name": artist.get("name", "Unknown Artist")}],
            "creditsBrowseId": s.get("creditsBrowseId"),
            "thumbnail": _thumbnail_url(s),
            "metadata": {
                key: value for key, value in {
                    "title": s.get("title"),
                    "artists": _artists_text(s.get("artists") or s.get("author") or s.get("artist")),
                    "album": album or None,
                    "release year": s.get("year"),
                    "duration": s.get("duration") or s.get("length"),
                }.items() if value is not None and value != ""
            },
        })
    return items

def get_all_albums(artist):
    albums_section = artist.get("albums", {})
    if albums_section.get("browseId"):
        sort_choices = ["Recent first", "Popular first", "A-Z", "Don't care"]
        chosen = questionary.select(
            "How would you like the album list to be sorted?",
            choices = sort_choices,
            instruction = "(Use arrow or j/k keys)",
            qmark = "-",
            use_arrow_keys = True,
            use_jk_keys = True,
            style = style_settings,
        ).ask()
        if chosen is None:
            sys.exit(1)
        order_idx = sort_choices.index(chosen)
        order_opts = ["Recency", "Popularity", "Alphabetical order", None]
        all_albums = yt.get_artist_albums(
            albums_section["browseId"],
            albums_section["params"],
            limit = None,
            order = order_opts[order_idx] 
        )
    else:
        all_albums = albums_section.get("results", [])
    items = []
    for a in all_albums:
        items.append(
            _metadata({
                "type": "album", 
                "title": a["title"], 
                "sub": a.get("year", ""), 
                "id": a["browseId"]
            },
            artists=a.get("artists"),
            year=a.get("year"),
            duration=a.get("duration"),
            thumbnail=_thumbnail_url(a)
        ))
    return items

def get_all_singles(artist):
    singles_section = artist.get("singles", {})
    if singles_section.get("browseId"):
        sort_choices = ["Recent first", "Popular first", "A-Z", "Don't care"]
        chosen = questionary.select(
            "How would you like the singles list to be sorted?",
            choices = sort_choices,
            instruction = "(Use arrow or j/k keys)",
            qmark = "-",
            use_arrow_keys = True,
            use_jk_keys = True,
            style = style_settings,
        ).ask()
        if chosen is None:
            sys.exit(1)
        order_idx = sort_choices.index(chosen)
        order_opts = ["Recency", "Popularity", "Alphabetical order", None]
        all_singles = yt.get_artist_albums(
            singles_section["browseId"],
            singles_section["params"],
            limit = None,
            order = order_opts[order_idx] 
        )
    else:
        all_singles = singles_section.get("results", [])
    items = []
    for si in all_singles:
        items.append(
            _metadata({
                "type": "single", 
                "title": si["title"], 
                "sub": si.get("year", "single"), 
                "id": si["browseId"]
            }, 
            artists=si.get("artists"),
            year=si.get("year"), 
            duration=si.get("duration"), 
            thumbnail=_thumbnail_url(si)
        ))
    return items

def get_tracks_from_album(album_id):
    album = yt.get_album(album_id)
    tracks = album["tracks"]
    playlist_title = album["title"] 
    artwork = _thumbnail_url(album)
    album_artists = album.get("artists")
    artist_name = primary_artist(album_artists)
    for track in tracks:
        track_artists = track.get("artists") or album_artists
        metadata = {
            key: value for key, value in {
                "title": track.get("title"),
                "artists": _artists_text(track_artists),
                "album": playlist_title,
                "release year": album.get("year"),
                "duration": track.get("duration") or track.get("length"),
            }.items() if value is not None and value != ""
        }
        track["artists"] = track_artists or []
        track["metadata"] = metadata
        track["thumbnail"] = _thumbnail_url(track) or artwork
    return tracks, playlist_title, artist_name 

def get_tracks_from_playlist(playlist_id):
    playlist = yt.get_playlist(playlist_id, limit = None)
    tracks = playlist["tracks"]
    artwork = _thumbnail_url(playlist)
    album_artists = playlist.get("artists")
    for track in tracks:
        track_artists = track.get("artists") or album_artists
        metadata = {
            key: value for key, value in {
                "title": track.get("title"),
                "artists": _artists_text(track_artists),
                "album": _album_text(track.get("album")),
                "duration": track.get("duration") or track.get("length"),
            }.items() if value is not None and value != ""
        }
        track["artists"] = track_artists or []
        track["metadata"] = metadata
        track["thumbnail"] = _thumbnail_url(track) or artwork
    return tracks

def get_items(category, query, own):
    items = []
    match category:
        case "album":
            albums = yt.search(query, filter="albums", limit=10)
            if len(albums) == 0:
                print(f"\x1b[31m Did not find any albums for this query: {query} \x1b[0m")
                sys.exit(1)
            for album in albums:
                items.append(
                    _metadata({
                        "type": "album", 
                        "title": album["title"], 
                        "sub": album.get("year", ""), 
                        "id": album["browseId"]
                    }, 
                    artists=album.get("artists"), 
                    year=album.get("year"),
                    duration=album.get("duration"),
                    thumbnail=_thumbnail_url(album)
                ))
        case "artist":
            search_results = yt.search(query, filter="artists", limit=1)
            if search_results:
                artist_hit = search_results[0]
            else:
                print(f"\x1b[31m Did not find artist by the name: {query} \x1b[0m")
                sys.exit(1)
            artist = yt.get_artist(artist_hit["browseId"])
            chosen = []
            while len(chosen) == 0:
                chosen = questionary.checkbox(
                    f"What would you like to download from {artist["name"]}?",
                    choices = [
                        "Album",
                        "Single",
                        "Song"
                    ],
                    qmark = "-",
                    instruction = "(Use arrow or j/k keys to move, <space> to select/deselect, <a> to select/deselect all)",
                    use_arrow_keys = True,
                    use_jk_keys = True,
                    style = style_settings,
                ).ask()
                if chosen is None:
                    sys.exit(1)
            downloaders = {
                "Album" : get_all_albums,
                "Single" : get_all_singles,
                "Song" : get_all_songs,
            }
            for option in chosen:
                items.extend(downloaders[option](artist))
        case "song":
            songs = yt.search(query, filter="songs", limit=10)
            if len(songs) == 0:
                print(f"\x1b[31m Did not find any songs for this query: {query} \x1b[0m")
                sys.exit(1)
            for s in songs:
                song = yt.get_song(s["videoId"])["videoDetails"]
                album_name = _album_text(song.get("album"))
                artists = s.get("artists") or song.get("artists") or song.get("author")
                items.append(
                    _metadata({
                        "type" : "song",
                        "title" : song["title"],
                        "sub" : song["author"],
                        "id" : song["videoId"],
                        "artists": artists,
                        "creditsBrowseId": s.get("creditsBrowseId") or song.get("creditsBrowseId")
                    }, 
                    artists=artists, 
                    album=album_name or _album_text(s.get("album")),
                    year=song.get("year") or s.get("year"),
                    duration=song.get("length") or song.get("lengthSeconds") or s.get("duration"),
                    thumbnail=_thumbnail_url(song) or _thumbnail_url(s)
                ))
        case "playlist":
            if own:
                user = yt.get_user(config.channel_id)
                if "playlists" not in user:
                    print("\x1b[31m The configured user has no public playlists or they are not accessible yet. \x1b[0m")
                    sys.exit(1)
                public_playlists = user["playlists"]["results"]
                for playlist_info in public_playlists:
                    playlist = yt.get_playlist(playlist_info["playlistId"], limit = None)
                    count = "Count not specified"
                    if playlist["trackCount"]:
                        count = str(playlist["trackCount"]) + " tracks"
                    items.append(
                        _metadata({
                            "type" : "playlist",
                            "id" : playlist["id"],
                            "title" : playlist["title"],
                            "sub" : count,
                        },
                        year = playlist["year"],
                        duration = playlist["duration_seconds"],
                        thumbnail = _thumbnail_url(playlist)
                    ))
            else:
                community_playlists = yt.search(query, filter="community_playlists", limit=30, ignore_spelling=True)
                featured_playlists = yt.search(query, filter="featured_playlists", limit=30, ignore_spelling=True)
                playlists = community_playlists + featured_playlists
                if len(playlists) == 0:
                    print(f"\x1b[31m Did not find any playlists for this query: {query} \x1b[0m")
                    sys.exit(1)
                for playlist in playlists:
                    count = "Count not specified"
                    if playlist["itemCount"]:
                        count = str(playlist["itemCount"]) + " tracks"
                    items.append(
                        _metadata({
                            "type" : playlist["category"],
                            "id" : playlist["browseId"],
                            "title" : playlist["title"],
                            "sub" : count,
                        },
                        author = playlist.get("author"),
                        thumbnail = _thumbnail_url(playlist)
                    ))
        case _:
            print("will never reach this")
    return items
