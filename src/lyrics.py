'''
    implements:
        - fetching synced/plain lyrics using ytmusic_client
        - convert the lyrics fetched as text into .lrc files
        - save them alongside the song with the same name
        - symlink the lyrics just like the song (if song already done)
'''
from ytmusic_client import yt


def convert_milliseconds_to_lrc_timestamp(milliseconds):
    minutes, remainder_ms = divmod(milliseconds, 60_000)
    seconds, centiseconds = divmod(remainder_ms, 1_000)
    centiseconds //= 10
    return f"[{minutes:02d}:{seconds:02d}.{centiseconds:02d}]"


def get_lyrics_for_song(song_id, song_title, song_directory):
    track_watch_list = yt.get_watch_playlist(song_id)
    lyrics_id = track_watch_list["lyrics"]
    if lyrics_id is None:
        print(f"\x1b[31m Did not find any lyrics for this song: {song_title} \x1b[0m")
        return "Not Found"
    lyric_dict = yt.get_lyrics(lyrics_id)
    lyric_file_path = song_directory / f"{song_title}.lrc"
    with open(lyric_file_path, "w") as lyric_file:
        if not lyric_dict["hasTimestamps"]:
            lyric_string = lyric_dict["lyrics"]
            lyric_list = lyric_string.split("\n")
            lyric_file.writelines(lyric_line + "\n" for lyric_line in lyric_list)
        else:
            lyric_list = lyric_dict["lyrics"]
            for lyric_line in lyric_list:
                lyric_text = lyric_line.text
                start_ms = lyric_line.start_time
                start_timestamp = convert_milliseconds_to_lrc_timestamp(start_ms)
                lyric_file.write("[" + start_timestamp + "] " + lyric_text + "\n")


