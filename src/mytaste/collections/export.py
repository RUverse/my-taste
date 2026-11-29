"""Exporting a user collection as a ``.taste`` file (format draft 0.1).

This is the only module that touches the reference library ``taste-format``: it builds the
manifest from what is stored and lets the library validate it and write the ZIP container.
Exports are lightweight: images stay remote references and no blobs are embedded. Nothing is
fetched here; where a title streams is the snapshot already stored, with the time it was checked.
"""

from __future__ import annotations

import re
import tempfile
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from taste import MIMETYPE, Taste, TasteError, slugify

from mytaste import __version__
from mytaste.collections.models import Collection, CollectionItem, SavedEntry
from mytaste.collections.portable import TMDB_WEB, entry_snapshot
from mytaste.storage.collections import CollectionRepository

MEDIA_TYPE = MIMETYPE
EXTENSION = ".taste"
_REGION = re.compile(r"^[A-Z]{2}$")

TitleKey = tuple[str, int]
# The subscription services carrying a title, and when that was checked.
StoredAvailability = Mapping[TitleKey, tuple[frozenset[int], str]]


class ExportError(RuntimeError):
    """A collection could not be written as a valid .taste file."""


@dataclass(frozen=True, slots=True)
class TasteFile:
    """A finished archive. ``name`` is safe in any header or file system; ``display_name``
    keeps the letters of every script for browsers that accept them."""

    name: str
    display_name: str
    content: bytes

    @property
    def content_disposition(self) -> str:
        header = f'attachment; filename="{self.name}"'
        if self.display_name != self.name:
            header += f"; filename*=UTF-8''{quote(self.display_name, safe='')}"
        return header


def export_collection(
    repository: CollectionRepository,
    collection_id: int,
    *,
    region: str = "",
    provider_names: Mapping[int, str] | None = None,
) -> TasteFile | None:
    """Write one of the current user's collections as a .taste file.

    Returns ``None`` when the user has no such collection. Reads SQLite and writes a temporary
    file, so callers on the event loop run it in a worker thread.
    """

    collection = repository.get(collection_id)
    if collection is None:
        return None
    entries = repository.entries(collection_id)
    titles = [entry.item.key for entry in entries if isinstance(entry.item, CollectionItem)]
    stored = repository.availability(region, titles) if _REGION.fullmatch(region) else {}
    manifest = collection_manifest(
        collection,
        entries,
        region=region,
        availability=stored,
        provider_names=provider_names or {},
    )
    ascii_name, display_name = file_names(collection.name)
    return TasteFile(ascii_name, display_name, write_archive(manifest))


def collection_manifest(
    collection: Collection,
    entries: Sequence[SavedEntry],
    *,
    region: str = "",
    availability: StoredAvailability | None = None,
    provider_names: Mapping[int, str] | None = None,
) -> dict[str, Any]:
    """The ``taste.json`` of one collection: its entries in saved order, each item once."""

    manifest = Taste.new(title=collection.name).manifest
    manifest["x-mytaste"] = {"version": __version__}
    record: dict[str, Any] = {"id": collection.portable_id, "name": collection.name}
    if collection.description:
        record["description"] = collection.description
    if collection.icon:
        record["icon"] = collection.icon
    _put_time(record, "created", collection.created_at)
    record["x-mytaste"] = {"default_sort": collection.default_sort}
    record["entries"] = []
    items: dict[str, dict[str, Any]] = manifest["items"]
    for entry in entries:
        if entry.portable_id not in items:
            item = entry_snapshot(entry)
            if isinstance(entry.item, CollectionItem):
                offers = _offers(entry.item, region, availability or {}, provider_names or {})
                if offers:
                    item["availability"] = offers
            items[entry.portable_id] = item
        placed: dict[str, Any] = {"item": entry.portable_id}
        _put_time(placed, "added", entry.added_at)
        record["entries"].append(placed)
    manifest["collections"].append(record)
    return manifest


def write_archive(manifest: dict[str, Any]) -> bytes:
    """Write ``manifest`` as a .taste archive and return its bytes.

    The reference library refuses an invalid manifest, writes the container atomically, and
    checks the written file again before it is handed out. Without blobs an archive is small,
    so it is read back whole and its temporary folder is gone before anything is sent.
    """

    with tempfile.TemporaryDirectory(prefix="mytaste-export-") as folder:
        path = Path(folder) / f"collection{EXTENSION}"
        try:
            with Taste(manifest) as document:
                document.save(path)
            with Taste.open(path) as written:
                problems = written.validate(deep=True)
        except TasteError as exc:
            raise ExportError(str(exc)) from exc
        if problems:
            raise ExportError("; ".join(str(problem) for problem in problems))
        return path.read_bytes()


def file_names(collection_name: str) -> tuple[str, str]:
    """``<collection-slug>.taste`` twice: in ASCII, and keeping letters of other scripts."""

    text = unicodedata.normalize("NFC", collection_name).casefold()
    # Letters, their marks, and digits stay; everything else separates words.
    kept = "".join(char if unicodedata.category(char)[0] in "LMN" else " " for char in text)
    ascii_slug = slugify(collection_name) or "collection"
    return f"{ascii_slug}{EXTENSION}", f"{'-'.join(kept.split()) or ascii_slug}{EXTENSION}"


def _offers(
    item: CollectionItem,
    region: str,
    availability: StoredAvailability,
    provider_names: Mapping[int, str],
) -> list[dict[str, Any]]:
    """Where a title streamed in ``region`` when last checked: a dated snapshot, not a promise.

    TMDB knows services by number; the name becomes the format's short service name and the
    number stays in an extension, so the offer can be matched exactly again.
    """

    providers, checked = availability.get(item.key, (frozenset(), ""))
    offers = []
    for provider_id in providers:
        name = provider_names.get(provider_id, "")
        offer: dict[str, Any] = {
            "service": slugify(name) or f"tmdb-{provider_id}",
            "region": region,
            "type": "subscription",
            "url": f"{TMDB_WEB}/{item.media_type}/{item.tmdb_id}/watch?locale={region}",
        }
        _put_time(offer, "checked", checked)
        offer["x-mytaste"] = {"tmdb_provider": provider_id, **({"name": name} if name else {})}
        offers.append(offer)
    return sorted(offers, key=lambda offer: (offer["service"], offer["x-mytaste"]["tmdb_provider"]))


def _put_time(target: dict[str, Any], key: str, stored: str) -> None:
    """Set a stored time as a UTC timestamp; a value that is not a time is left out."""

    try:
        moment = datetime.fromisoformat(stored)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        moment = moment.astimezone(UTC).replace(microsecond=0)
    except (ValueError, OverflowError):
        return
    target[key] = moment.isoformat().replace("+00:00", "Z")
