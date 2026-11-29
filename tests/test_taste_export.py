from __future__ import annotations

import asyncio
import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import pytest
import taste
from fastapi.testclient import TestClient
from taste import Taste
from test_accounts import add_person
from test_collections import FakeCatalog, FakeLibrary, item, make_repository
from test_web import make_client

from mytaste.accounts.context import acting_as
from mytaste.catalog.models import BrowseQuery, Provider
from mytaste.catalog.tmdb import TMDBError
from mytaste.collections.export import (
    MEDIA_TYPE,
    ExportError,
    TasteFile,
    collection_manifest,
    export_collection,
    file_names,
    write_archive,
)
from mytaste.collections.portable import album_snapshot, game_snapshot, title_snapshot
from mytaste.collections.service import CollectionService
from mytaste.games.models import Game
from mytaste.music.models import Album, ArtistCredit
from mytaste.storage.collections import CollectionRepository

XBOX = "9NPDN9R45JX4"
MBID = "00000000-0000-4000-8000-000000000001"
RELEASE = "00000000-0000-4000-8000-000000000002"


class Catalog(FakeCatalog):
    """The collections fake, which also names the services of a region like TMDB does."""

    def __init__(self, *, down: bool = False) -> None:
        super().__init__()
        self.down = down

    async def providers(self, region: str) -> tuple[Provider, ...]:
        if self.down:
            raise TMDBError("TMDB is down")
        return (Provider(8, "Netflix"), Provider(337, "Disney Plus"))


def portal(**values: Any) -> Game:
    defaults: dict[str, Any] = {
        "steam_appid": 620,
        "xbox_id": XBOX,
        "release_date": "2011-04-18",
        "overview": "Thinking with portals.",
        "developers": ("Valve",),
        "genres": ("Puzzle",),
        "steam_score": 98,
        "steam_reviews": 1200,
        "rating": 4.5,
        "rating_count": 40,
        "poster_url": "https://example.com/portal",
        # Access describes the user, so none of it belongs in a file.
        "game_pass": True,
        "owned": True,
        "playtime": 90,
    }
    return Game("steam-620", "Portal 2", **(defaults | values))


def kid_a(**values: Any) -> Album:
    defaults: dict[str, Any] = {
        "artists": (ArtistCredit("Radiohead", "00000000-0000-4000-8000-000000000900"),),
        "release_date": "2000-10-02",
        "primary_type": "Album",
        "genres": ("art rock",),
        "cover_release": RELEASE,
        "cover_id": 12,
        "listens": 5000,
        "listeners": 300,
    }
    return Album(MBID, "Kid A", **(defaults | values))


def read(exported: TasteFile | bytes | None) -> dict[str, Any]:
    """Open an archive with the reference library; it must be valid, blob hashes included."""

    assert exported is not None
    content = exported if isinstance(exported, bytes) else exported.content
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "export.taste"
        path.write_bytes(content)
        with Taste.open(path) as document:
            assert document.validate(deep=True) == []
            return document.manifest


def mixed_collection(repository: CollectionRepository) -> int:
    """A movie, a game, a series, and an album, saved in that order."""

    watchlist = repository.list()[0]
    repository.add_item(
        watchlist.id,
        item(
            "movie",
            12,
            "A Film",
            added_at="2026-10-01T10:00:00+00:00",
            release_date="2003-09-12",
            overview="A fading actor drifts through Tokyo.",
            rating=7.4,
            poster_path="/poster.jpg",
            genres=("Drama", "Romance"),
        ),
    )
    repository.add_game(watchlist.id, portal(), "2026-10-02T10:00:00+00:00")
    repository.add_item(
        watchlist.id, item("tv", 12, "A Series", added_at="2026-10-03T10:00:00+00:00")
    )
    repository.add_album(watchlist.id, kid_a(), "2026-10-04T12:30:00+02:00")
    return watchlist.id


def test_the_pinned_library_reads_draft_0_1() -> None:
    assert taste.VERSION == "0.1"
    assert taste.__version__ == "0.1.0"
    assert MEDIA_TYPE == "application/vnd.ruverse.taste+zip"


def test_the_adapter_can_be_the_first_module_imported() -> None:
    """The catalog and ``collections.models`` import each other; neither order may fail."""

    for module in ("mytaste.collections.export", "mytaste.collections.models", "mytaste.catalog"):
        subprocess.run([sys.executable, "-c", f"import {module}"], check=True, timeout=120)


def test_a_collection_is_exported_with_every_kind_in_saved_order(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    collection_id = mixed_collection(repository)
    updated = repository.update(
        collection_id, name="Rainy Sunday", description="Quiet.", icon="heart", default_sort="title"
    )
    assert updated is not None

    exported = export_collection(repository, collection_id)
    manifest = read(exported)

    assert exported is not None and exported.name == "rainy-sunday.taste"
    assert manifest["taste"] == "0.1" and manifest["title"] == "Rainy Sunday"
    assert manifest["generator"] == f"taste-format {taste.__version__}"
    assert manifest["x-mytaste"]["version"]
    (collection,) = manifest["collections"]
    assert collection["id"] == updated.portable_id, "the stable ID, not the name or row ID"
    assert collection["id"].startswith("collection-")
    assert (collection["name"], collection["description"], collection["icon"]) == (
        "Rainy Sunday",
        "Quiet.",
        "heart",
    )
    assert collection["x-mytaste"] == {"default_sort": "title"}
    assert collection["created"].endswith("Z")
    assert collection["entries"] == [
        {"item": "movie-tmdb-12", "added": "2026-10-01T10:00:00Z"},
        {"item": "game-steam-620", "added": "2026-10-02T10:00:00Z"},
        {"item": "tv-tmdb-12", "added": "2026-10-03T10:00:00Z"},
        {"item": f"album-mb-{MBID}", "added": "2026-10-04T10:30:00Z"},
    ], "saved order, with times in UTC"
    items = manifest["items"]
    assert list(items) == [entry["item"] for entry in collection["entries"]], "each item once"

    movie = items["movie-tmdb-12"]
    assert movie == {
        "kind": "movie",
        "title": "A Film",
        "year": 2003,
        "summary": "A fading actor drifts through Tokyo.",
        "ids": {"tmdb": 12},
        "meta": {
            "genres": ["Drama", "Romance"],
            "release_date": "2003-09-12",
            "ratings": {"tmdb": {"value": 7.4, "scale": 10}},
        },
        "links": [{"url": "https://www.themoviedb.org/movie/12", "label": "TMDB"}],
        "files": [
            {
                "id": "poster",
                "role": "poster",
                "url": "https://image.tmdb.org/t/p/w500/poster.jpg",
                "type": "image/jpeg",
            }
        ],
    }
    series = items["tv-tmdb-12"]
    assert (series["kind"], series["ids"]) == ("tv", {"tmdb": 12}), "same number, another title"
    assert series["links"] == [{"url": "https://www.themoviedb.org/tv/12", "label": "TMDB"}]
    assert not {"year", "summary", "meta", "files"} & set(series), "unknown facts are left out"

    game = items["game-steam-620"]
    assert game["kind"] == "game" and game["year"] == 2011
    assert game["ids"] == {"steam": 620, "microsoft_store": XBOX}
    assert game["meta"]["ratings"] == {
        "steam": {"value": 98, "scale": 100, "count": 1200},
        "microsoft_store": {"value": 4.5, "scale": 5, "count": 40},
    }, "each store's rating keeps its scale"
    assert {"url": "https://store.steampowered.com/app/620/", "label": "Steam"} in game["links"]
    assert {"url": "https://example.com/portal", "label": "Cover"} in game["links"]
    assert "files" not in game, "a cover of unknown type stays a link"

    album = items[f"album-mb-{MBID}"]
    assert album["kind"] == "music.album" and album["year"] == 2000
    assert album["ids"] == {"musicbrainz": MBID}
    assert album["meta"]["artists"] == ["Radiohead"]
    assert album["meta"]["popularity"] == {"listenbrainz": {"listens": 5000, "listeners": 300}}
    assert album["links"] == [
        {"url": f"https://musicbrainz.org/release-group/{MBID}", "label": "MusicBrainz"}
    ]
    assert album["files"] == [
        {
            "id": "cover",
            "role": "cover",
            "url": f"https://coverartarchive.org/release/{RELEASE}/12-500.jpg",
            "type": "image/jpeg",
        }
    ]

    text = json.dumps(manifest)
    for private in ("game_pass", "owned", "playtime", "tags", "added_by", "blob"):
        assert f'"{private}"' not in text, "no access facts, invented tags, or embedded files"


def test_series_without_details_has_no_empty_meta(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    watchlist = repository.list()[0]
    repository.add_item(watchlist.id, item("tv", 7, "Bare", added_at="2026-10-01T10:00:00+00:00"))

    (bare,) = read(export_collection(repository, watchlist.id))["items"].values()

    assert bare == {
        "kind": "tv",
        "title": "Bare",
        "ids": {"tmdb": 7},
        "links": [{"url": "https://www.themoviedb.org/tv/7", "label": "TMDB"}],
    }


def test_the_archive_follows_the_container_rules(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    exported = export_collection(repository, mixed_collection(repository))
    assert exported is not None

    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        entries = archive.infolist()
        assert [entry.filename for entry in entries] == ["mimetype", "taste.json"], "no blobs"
        assert entries[0].compress_type == zipfile.ZIP_STORED and not entries[0].extra
        assert archive.read("mimetype") == b"application/vnd.ruverse.taste+zip"
        assert {entry.date_time for entry in entries} == {(1980, 1, 1, 0, 0, 0)}
        manifest = json.loads(archive.read("taste.json"))
    assert exported.content[30:38] == b"mimetype", "identifiable from the first bytes"
    assert taste.validate_manifest(manifest, blobs=set()) == []


def test_an_empty_collection_exports_a_valid_file(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    watchlist = repository.list()[0]

    manifest = read(export_collection(repository, watchlist.id))

    assert manifest["items"] == {}
    assert manifest["collections"][0]["name"] == "Watchlist"
    assert manifest["collections"][0]["entries"] == []


def test_export_keeps_titles_the_page_leaves_out(tmp_path: Path) -> None:
    """Saved titles that are not on the user's services, or that cannot be checked, and a game
    the user can no longer play are hidden when browsing but always exported."""

    repository = make_repository(tmp_path)
    catalog = Catalog()
    service = CollectionService(repository, catalog, FakeLibrary())
    watchlist = repository.list()[0]

    async def scenario() -> tuple[Any, TasteFile | None, TasteFile | None]:
        for media_type, tmdb_id in (("movie", 1), ("movie", 5), ("tv", 20), ("movie", 404)):
            await service.add_item(watchlist.id, media_type, tmdb_id, region="DE")  # type: ignore[arg-type]
        service.add_game(watchlist.id, portal())

        async def left_game_pass(games: list[Game]) -> tuple[list[Game], bool]:
            return games, True  # a game service is set up, and it has none of them

        page = await service.browse(
            watchlist,
            BrowseQuery(provider_ids=(8,), sort="added", descending=False),
            region="DE",
            provider_ids=(8,),
            library_ids=(),
            game_access=left_game_pass,
        )
        calls = list(catalog.availability_calls)
        exported = await service.export(watchlist.id, region="DE")
        assert catalog.availability_calls == calls, "exporting checks nothing again"
        return page, exported, await service.export(999, region="DE")

    page, exported, unknown = asyncio.run(scenario())
    manifest = read(exported)

    # Movie 404 could not be checked, so the page shows it rather than hiding it.
    assert [title.id for title in page.page.items] == [1, 404]
    assert (page.available, page.total) == (2, 5)
    entries = [entry["item"] for entry in manifest["collections"][0]["entries"]]
    assert entries == [
        "movie-tmdb-1",
        "movie-tmdb-5",
        "tv-tmdb-20",
        "movie-tmdb-404",
        "game-steam-620",
    ]
    items = manifest["items"]
    (offer,) = items["movie-tmdb-1"]["availability"]
    assert offer["checked"].endswith("Z")
    assert {key: value for key, value in offer.items() if key != "checked"} == {
        "service": "netflix",
        "region": "DE",
        "type": "subscription",
        "url": "https://www.themoviedb.org/movie/1/watch?locale=DE",
        "x-mytaste": {"tmdb_provider": 8, "name": "Netflix"},
    }
    assert [offer["service"] for offer in items["tv-tmdb-20"]["availability"]] == ["disney-plus"]
    assert "availability" not in items["movie-tmdb-5"], "checked: on no service"
    assert "availability" not in items["movie-tmdb-404"], "never checked"
    assert "availability" not in items["game-steam-620"]
    assert unknown is None


def test_services_keep_their_tmdb_number_when_names_are_unavailable(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    service = CollectionService(repository, Catalog(down=True), FakeLibrary())
    watchlist = repository.list()[0]
    repository.add_item(watchlist.id, item("movie", 1, "Stored"))
    repository.save_availability(
        "DE", [(("movie", 1), frozenset({337, 8}))], checked_at="2026-10-01T09:00:00+00:00"
    )
    repository.save_availability("US", [(("movie", 1), frozenset({99}))])

    with_region = read(asyncio.run(service.export(watchlist.id, region="DE")))
    without_region = read(asyncio.run(service.export(watchlist.id)))

    offers = with_region["items"]["movie-tmdb-1"]["availability"]
    assert [(offer["service"], offer["x-mytaste"]) for offer in offers] == [
        ("tmdb-337", {"tmdb_provider": 337}),
        ("tmdb-8", {"tmdb_provider": 8}),
    ]
    assert {offer["region"] for offer in offers} == {"DE"}, "only the user's region"
    assert {offer["checked"] for offer in offers} == {"2026-10-01T09:00:00Z"}
    assert "availability" not in without_region["items"]["movie-tmdb-1"]


def test_export_is_limited_to_the_users_own_collections(tmp_path: Path) -> None:
    repository = make_repository(tmp_path)
    owner_collection = mixed_collection(repository)
    with acting_as(2):
        kid_collection = repository.create("Kid's picks")
        repository.add_item(kid_collection.id, item("movie", 99, "Kid's film"))

        assert export_collection(repository, owner_collection) is None
        assert repository.entries(owner_collection) == ()
        kid_manifest = read(export_collection(repository, kid_collection.id))

    assert export_collection(repository, kid_collection.id) is None
    assert list(kid_manifest["items"]) == ["movie-tmdb-99"]
    assert len(read(export_collection(repository, owner_collection))["items"]) == 4


def test_odd_stored_values_still_export(tmp_path: Path) -> None:
    """Times that are not times are left out; a game keeps the portable ID it was first saved
    with; kinds that cannot be saved yet keep their title and catalog IDs."""

    repository = make_repository(tmp_path)
    watchlist = repository.list()[0]
    repository.add_game(watchlist.id, Game(f"xbox-{XBOX}", "Portal 2", xbox_id=XBOX), "now")
    # The Steam listing is matched later: the saved item learns it and keeps its first ID.
    repository.add_game(watchlist.id, portal())
    with sqlite3.connect(repository.database_path) as connection:
        connection.execute(
            "UPDATE collections SET created_at = 'now' WHERE id = ?", (watchlist.id,)
        )
        connection.execute(
            "INSERT INTO saved_items (portable_id, kind, soundcloud_urn, title, release_date) "
            "VALUES ('track-soundcloud-7', 'track', 'soundcloud:tracks:7', 'A Song', '2019')"
        )
        connection.execute(
            "INSERT INTO saved_items (portable_id, kind, spotify_id, title) "
            "VALUES ('playlist-spotify-x1', 'playlist', 'x1', '')"
        )
        connection.execute(
            "INSERT INTO saved_items (portable_id, kind, steam_appid, title, snapshot) "
            "VALUES ('game-steam-9', 'game', 9, 'Broken', 'not json')"
        )
        connection.execute(
            "INSERT INTO collection_entries (collection_id, item_id, position, added_at) "
            "SELECT ?, id, 10 + id, '2026-10-05 08:00:00' FROM saved_items WHERE kind != 'game' "
            "OR steam_appid = 9",
            (watchlist.id,),
        )

    manifest = read(export_collection(repository, watchlist.id))

    collection = manifest["collections"][0]
    assert "created" not in collection
    assert collection["entries"] == [
        {"item": f"game-xbox-{XBOX}"},
        {"item": "track-soundcloud-7", "added": "2026-10-05T08:00:00Z"},
        {"item": "playlist-spotify-x1", "added": "2026-10-05T08:00:00Z"},
        {"item": "game-steam-9", "added": "2026-10-05T08:00:00Z"},
    ]
    items = manifest["items"]
    assert items[f"game-xbox-{XBOX}"]["ids"] == {"steam": 620, "microsoft_store": XBOX}
    assert items["track-soundcloud-7"] == {
        "kind": "music.track",
        "title": "A Song",
        "year": 2019,
        "ids": {"soundcloud": "soundcloud:tracks:7"},
        "meta": {"release_date": "2019"},
    }
    assert items["playlist-spotify-x1"] == {
        "kind": "x-mytaste.playlist",
        "title": "Untitled",
        "ids": {"spotify": "x1"},
    }
    assert items["game-steam-9"]["ids"] == {"steam": 9}


def test_snapshots_type_only_images_whose_format_is_known() -> None:
    assert "files" not in title_snapshot(item("movie", 1, "No poster"))
    assert "files" not in title_snapshot(item("movie", 1, "Odd poster", poster_path="/poster.bin"))
    png = title_snapshot(item("movie", 1, "PNG poster", poster_path="/poster.PNG"))
    assert png["files"][0]["type"] == "image/png"
    assert "ratings" not in title_snapshot(item("movie", 1, "Unrated")).get("meta", {})

    assert "files" not in album_snapshot(kid_a(cover_release="", cover_id=0))
    duet = album_snapshot(
        kid_a(artists=(ArtistCredit("A", join=" feat. "), ArtistCredit("B")), listens=None)
    )
    assert duet["meta"]["artists"] == ["A", "B"]
    assert duet["meta"]["artist_credit"] == "A feat. B"
    assert duet["meta"]["popularity"] == {"listenbrainz": {"listeners": 300}}

    unreleased = game_snapshot(Game("steam-1", "Soon", steam_appid=1, release_date="TBA"))
    assert unreleased == {
        "kind": "game",
        "title": "Soon",
        "ids": {"steam": 1},
        "meta": {"release_date": "TBA"},
        "links": [{"url": "https://store.steampowered.com/app/1/", "label": "Steam"}],
    }


def test_file_names_are_slugs_in_ascii_and_in_the_collections_script() -> None:
    assert file_names("Watchlist") == ("watchlist.taste", "watchlist.taste")
    assert file_names("My favourites!") == ("my-favourites.taste", "my-favourites.taste")
    assert file_names('Amélie & "friends"') == ("amelie-friends.taste", "amélie-friends.taste")
    assert file_names("../etc/passwd") == ("etc-passwd.taste", "etc-passwd.taste")
    # A zero-width non-joiner inside a Persian word separates like a space.
    assert file_names("فیلم\u200cهای خوب") == ("collection.taste", "فیلم-های-خوب.taste")
    assert file_names("★★★") == ("collection.taste", "collection.taste")

    plain = TasteFile("watchlist.taste", "watchlist.taste", b"")
    assert plain.content_disposition == 'attachment; filename="watchlist.taste"'
    accented = TasteFile(*file_names("Amélie"), b"")
    assert accented.content_disposition == (
        "attachment; filename=\"amelie.taste\"; filename*=UTF-8''am%C3%A9lie.taste"
    )


def test_an_invalid_manifest_is_refused_and_nothing_is_left_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository = make_repository(tmp_path)
    watchlist = repository.list()[0]
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))

    manifest = collection_manifest(watchlist, repository.entries(watchlist.id))
    assert read(write_archive(manifest))["collections"][0]["name"] == "Watchlist"
    broken = collection_manifest(watchlist, repository.entries(watchlist.id))
    broken["collections"][0]["id"] = "not a valid id"
    broken["collections"][0]["entries"].append({"item": "missing"})
    with pytest.raises(ExportError, match="invalid collection id"):
        write_archive(broken)

    assert list(scratch.iterdir()) == [], "temporary files are removed either way"


# The route ------------------------------------------------------------------------------


def test_a_collection_downloads_as_a_taste_file(tmp_path: Path) -> None:
    with make_client(tmp_path) as client:
        client.post("/settings/services", data={"region": "DE", "provider_ids": "8"})
        client.put("/api/collections/1/items/movie/12")
        client.put("/api/collections/1/items/tv/13")
        page = client.get("/collections/1")
        with acting_as(1):
            repository = client.app.state.collections.repository
            repository.add_game(1, portal(), "2026-10-02T10:00:00+00:00")
            repository.add_album(1, kid_a(), "2026-10-03T10:00:00+00:00")
        response = client.get("/api/collections/1/export")
        smart = client.get("/collections/popular")
        search = client.get("/collections/1?q=film")
        missing = client.get("/api/collections/99/export")
        not_a_number = client.get("/api/collections/popular/export")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.ruverse.taste+zip"
    assert response.headers["content-disposition"] == 'attachment; filename="watchlist.taste"'
    assert response.headers["cache-control"] == "no-store"
    manifest = read(response.content)
    collection = manifest["collections"][0]
    assert "1 of 2 titles are on your services" in page.text, "the series is not on Netflix"
    assert [entry["item"] for entry in collection["entries"]] == [
        "movie-tmdb-12",
        "tv-tmdb-13",
        "game-steam-620",
        f"album-mb-{MBID}",
    ], "everything saved, not only what the page lists"
    kinds = [manifest["items"][entry["item"]]["kind"] for entry in collection["entries"]]
    assert kinds == ["movie", "tv", "game", "music.album"]
    movie_services = [
        offer["service"] for offer in manifest["items"]["movie-tmdb-12"]["availability"]
    ]
    assert movie_services == ["disney-plus", "netflix", "tmdb-99"], "named like the fake TMDB"

    assert 'href="/api/collections/1/export" download data-export-collection' in page.text
    assert "Export .taste" in page.text
    assert "data-export-collection" not in smart.text, "smart collections are not exported"
    assert "data-export-collection" not in search.text
    assert missing.status_code == 404 and missing.json() == {"error": "Unknown collection"}
    assert not_a_number.status_code == 422


def test_another_persons_collection_is_not_found(tmp_path: Path) -> None:
    owner = make_client(tmp_path)
    add_person(owner, "Kid")
    kid = TestClient(owner.app)
    kid.post("/login", data={"user": 2})
    created = owner.post("/api/collections", json={"name": "Owner's picks"})
    owner_collection = created.json()["collection"]["id"]
    owner.put(f"/api/collections/{owner_collection}/items/movie/12")
    kid_watchlist = kid.get("/api/collections").json()["collections"][0]["id"]

    theirs = kid.get(f"/api/collections/{owner_collection}/export")
    own = kid.get(f"/api/collections/{kid_watchlist}/export")
    mine = owner.get(f"/api/collections/{owner_collection}/export")
    signed_out = TestClient(owner.app).get(f"/api/collections/{owner_collection}/export")

    assert theirs.status_code == 404 and theirs.json() == {"error": "Unknown collection"}
    assert own.status_code == 200
    assert read(own.content)["items"] == {}, "none of the owner's titles"
    assert mine.headers["content-disposition"] == 'attachment; filename="owner-s-picks.taste"'
    assert list(read(mine.content)["items"]) == ["movie-tmdb-12"]
    assert signed_out.status_code == 401


def test_a_failed_export_is_an_error_not_a_broken_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise ExportError("cannot save an invalid document")

    monkeypatch.setattr("mytaste.collections.service.export_collection", refuse)
    with make_client(tmp_path) as client:
        response = client.get("/api/collections/1/export")

    assert response.status_code == 500
    assert response.json() == {"error": "This collection could not be exported"}
    assert "content-disposition" not in response.headers
