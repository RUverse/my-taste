"""Provider-neutral snapshots of saved items, shaped like items of the draft .taste format.

Portable IDs are independent of database row IDs. This module contains no catalog fetching
or archive I/O; ``collections/export.py`` builds the manifest and writes the ZIP container.

Provider facts go in ``meta`` with their source and scale, never in the user's ``tags``. An
image becomes a typed remote file only where its provider documents the format; otherwise it
stays a link rather than a file with a guessed media type.
"""

from __future__ import annotations

from typing import Any

from mytaste.collections.models import CollectionItem, SavedEntry
from mytaste.games.models import Game
from mytaste.music.models import Album

TMDB_WEB = "https://www.themoviedb.org"
_TMDB_IMAGES = "https://image.tmdb.org/t/p/w500"
# TMDB serves an image in the format named by its path's extension.
_TMDB_IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}
_COVER_ART = "https://coverartarchive.org"
# How MyTaste's saved kinds are named in the format. Songs are not saved yet; a kind without a
# name here is exported under ``x-mytaste.`` until the taste repository settles one.
_KINDS = {
    "movie": "movie",
    "tv": "tv",
    "game": "game",
    "album": "music.album",
    "track": "music.track",
}
# The ``ids`` name of each identity column. ``microsoft_store`` and ``soundcloud`` are MyTaste's
# proposals; the draft accepts any name.
_ID_NAMES = {
    "tmdb_id": "tmdb",
    "steam_appid": "steam",
    "xbox_id": "microsoft_store",
    "mbid": "musicbrainz",
    "spotify_id": "spotify",
    "soundcloud_urn": "soundcloud",
}


def title_snapshot(item: CollectionItem) -> dict[str, Any]:
    """A saved movie or series, from the TMDB details kept when it was saved."""

    value: dict[str, Any] = {
        "kind": item.media_type,
        "title": item.title,
        "year": _year(item.release_date),
        "summary": item.overview,
        "ids": {"tmdb": item.tmdb_id},
        "meta": {
            "genres": list(item.genres),
            "release_date": item.release_date,
            # TMDB scores a title nobody rated as 0.
            "ratings": {"tmdb": {"value": item.rating, "scale": 10}} if item.rating else {},
        },
        "links": [{"url": f"{TMDB_WEB}/{item.media_type}/{item.tmdb_id}", "label": "TMDB"}],
        "files": [],
    }
    poster = item.poster_path or ""
    media_type = _TMDB_IMAGE_TYPES.get(poster[poster.rfind(".") :].lower()) if poster else None
    if media_type and poster.startswith("/"):
        value["files"].append(
            {"id": "poster", "role": "poster", "url": _TMDB_IMAGES + poster, "type": media_type}
        )
    return _compact(value)


def game_snapshot(game: Game) -> dict[str, Any]:
    """A saved game. Each store's rating keeps its own scale; access (Game Pass, owned, play
    time) describes the user rather than the game and is left out."""

    ratings: dict[str, Any] = {}
    if game.steam_score is not None:
        ratings["steam"] = {"value": game.steam_score, "scale": 100, "count": game.steam_reviews}
    if game.rating is not None:
        ratings["microsoft_store"] = {"value": game.rating, "scale": 5, "count": game.rating_count}
    value: dict[str, Any] = {
        "kind": "game",
        "title": game.title,
        "year": _year(game.release_date),
        "summary": game.overview,
        "ids": {
            **({"steam": game.steam_appid} if game.steam_appid else {}),
            **({"microsoft_store": game.xbox_id} if game.xbox_id else {}),
        },
        "meta": {
            "developers": list(game.developers),
            "publisher": game.publisher,
            "genres": list(game.genres),
            "release_date": game.release_date,
            "ratings": ratings,
        },
        "links": [
            *([{"url": game.steam_url, "label": "Steam"}] if game.steam_url else []),
            *([{"url": game.xbox_url, "label": "Xbox"}] if game.xbox_url else []),
            # Until an asset's media type is known it remains a link, not an invalid typed file.
            *([{"url": game.poster_url, "label": "Cover"}] if game.poster_url else []),
        ],
    }
    return _compact(value)


def album_snapshot(album: Album) -> dict[str, Any]:
    """A saved album. ``ids.musicbrainz`` is its release group, which covers every edition."""

    names = [credit.name for credit in album.artists if credit.name]
    popularity = {"listens": album.listens, "listeners": album.listeners}
    value: dict[str, Any] = {
        "kind": "music.album",
        "title": album.title,
        "year": _year(album.release_date),
        "ids": {"musicbrainz": album.mbid},
        "meta": {
            "artists": names,
            # How the artists are credited together, such as "A feat. B".
            "artist_credit": album.artist if len(names) > 1 else "",
            "type": album.primary_type,
            "secondary_types": list(album.secondary_types),
            "genres": list(album.genres),
            "release_date": album.release_date,
            "popularity": {"listenbrainz": _compact(popularity)},
        },
        "links": [
            {"url": f"https://musicbrainz.org/release-group/{album.mbid}", "label": "MusicBrainz"}
        ],
        "files": [],
    }
    if album.cover_release and album.cover_id:
        # The Cover Art Archive's sized thumbnails are always JPEG.
        value["files"].append(
            {
                "id": "cover",
                "role": "cover",
                "url": f"{_COVER_ART}/release/{album.cover_release}/{album.cover_id}-500.jpg",
                "type": "image/jpeg",
            }
        )
    return _compact(value)


def entry_snapshot(entry: SavedEntry) -> dict[str, Any]:
    """Whatever a collection entry holds, as an item. A kind without an adapter keeps its
    title and catalog IDs, so it is still exported and can be matched by ID later."""

    if isinstance(entry.item, CollectionItem):
        value = title_snapshot(entry.item)
    elif isinstance(entry.item, Game):
        value = game_snapshot(entry.item)
    elif isinstance(entry.item, Album):
        value = album_snapshot(entry.item)
    else:
        value = _compact(
            {
                "kind": _KINDS.get(entry.kind, f"x-mytaste.{entry.kind}"),
                "title": entry.title,
                "year": _year(entry.release_date),
                "ids": {_ID_NAMES.get(name, name): number for name, number in entry.ids},
                "meta": {"release_date": entry.release_date},
            }
        )
    # The format requires a title.
    value.setdefault("title", "Untitled")
    return value


def _year(release_date: str) -> int | None:
    return int(release_date[:4]) if release_date[:4].isdigit() else None


def _compact(value: dict[str, Any]) -> dict[str, Any]:
    """Leave out what is unknown: missing values and empty text, lists, and objects."""

    cleaned: dict[str, Any] = {}
    for key, part in value.items():
        if isinstance(part, dict):
            part = _compact(part)
        if part is None or part == "" or part == [] or part == {}:
            continue
        cleaned[key] = part
    return cleaned
