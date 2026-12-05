#!/usr/bin/env python3
import sys
from pathlib import Path

import questionary

sys.path.insert(0, str(Path(__file__).resolve().parent))

import browse
import config
from handoff import decide_and_download
from style import style_settings

if len(sys.argv) > 1 and sys.argv[1].lower() in config.categories:
    category = sys.argv[1].lower()
elif len(sys.argv) > 1 and sys.argv[1].lower() not in config.categories:
    print("\x1b[31m You entered an invalid category.\x1b[0m")
    print("\x1b[32m usage : ytmpnd <category> [item name].\x1b[0m")
    print("\x1b[32m category can be : album, artist, song, playlist.\x1b[0m")
    sys.exit(1)
else:
    category = ""
    while category not in config.categories:
        category = questionary.select(
            message = "Select a category:",
            choices = [
                "Album",
                "Artist",
                "Song",
                "Playlist"
            ],
            instruction = "(Use arrow or j/k keys)",
            qmark = "-",
            use_arrow_keys = True,
            use_jk_keys = True,
            style = style_settings,
        ).ask()
        if category is None:
            sys.exit(1)
        category = category.lower()

query = ""
own = False

if category == "playlist":
    own = questionary.confirm(
        "Do you want to download a playlist created by you?",
        default = False,
        qmark = "-",
        auto_enter = True,
        style = style_settings,
    ).ask()
    if own and (not config.channel_selected or config.channel_id == ""):
        print("\x1b[31m Please configure config.ini with a channel_id and set channel_selected to True. \x1b[0m")
        sys.exit(1)
    elif not own:
        while query == "":
            query = " ".join(sys.argv[2:]) or questionary.text(
                                                message = f"{category.capitalize()} name: ",
                                                qmark = "-",
                                                style = style_settings,
                                                ).ask()
            if query == "":
                print("\x1b[31m Please enter a valid name. \x1b[0m")
            elif query is None:
                sys.exit(1)
else:
    while query == "":
        query = " ".join(sys.argv[2:]) or questionary.text(
                                            message = f"{category.capitalize()} name: ",
                                            qmark = "-",
                                            style = style_settings,
                                            ).ask()
        if query == "":
            print("\x1b[31m Please enter a valid name. \x1b[0m")
        elif query is None:
            sys.exit(1)

items = browse.get_items(category, query, own)

decide_and_download(category, items, config.force, config.link_features) 

