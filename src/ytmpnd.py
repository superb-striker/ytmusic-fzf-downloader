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
while query == "":
    query = " ".join(sys.argv[2:]) or questionary.text(f"{category.capitalize()} name: ", qmark = "-").ask()
    if query == "":
        print("Please enter a valid name.")
    elif query is None:
        sys.exit(1)

items = browse.get_items(category, query)

decide_and_download(category, items, config.force, config.link_features) 

