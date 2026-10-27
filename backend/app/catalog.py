"""Local item catalog: IDs, names, rarity, category and icon mapping.

Provenance and licensing (read this before adding data)
-------------------------------------------------------
The catalog this module serves is **built by us** from public, openly licensed
sources. The importer (``backend/scripts/import-catalog.py``) records, per
entry, which source it came from and writes a manifest with a version and a
content hash. We do not bundle anyone else's database wholesale, and we do not
rehost their images: icon lookups are *references* (a documented CDN URL
pattern) resolved by the client, so the image licence stays with its host.

The reference catalog format we can ingest is the ``ItemID`` one (fields:
``itemID``, ``description``, ``Rare``, ``itemType``, ``collectionType``,
``icon``), which is MIT-with-conditions: non-commercial use, watermark intact,
attribution required. Those conditions are why we ingest *metadata* and point
at images by URL instead of copying files.

Everything here degrades honestly: with no catalog file present the module
reports ``available = False`` and lookups return ``None`` — it never fabricates
an item or an image.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from .player_profile import Slot, infer_slot

#: Documented public icon CDN pattern (see ff-catalog README). ``{id}`` is the
#: numeric item id. We only *reference* it; we never claim the file exists.
ICON_CDN_TEMPLATE = (
    "https://cdn.jsdelivr.net/gh/AfnanTawsif/ff-catalog@main/Item-icons/{id}.webp"
)

#: Shipped fallback when an item has no known image. A client renders this
#: instead of a broken image or a fabricated asset.
FALLBACK_ICON = "fallback"


@dataclass
class CatalogItem:
    """One catalog entry, normalized across source schemas."""

    item_id: str
    name: str
    category: str = ""
    collection_type: str = ""
    rarity: str = ""
    icon: str = ""
    slot: str = Slot.OTRO.value
    source: str = ""
    description: str = ""

    def to_dict(self, *, icon_base: str = "") -> dict:
        image = self.icon_url(icon_base) if icon_base else None
        return {
            "item_id": self.item_id,
            "name": self.name,
            "category": self.category,
            "collection_type": self.collection_type,
            "rarity": self.rarity,
            "slot": self.slot,
            "icon": self.icon,
            "image_url": image,
            # We reference images by a documented pattern; we cannot promise a
            # particular id has a file. The client falls back when it 404s.
            "image_status": "referencia" if image else "ausente",
            "fallback_icon": FALLBACK_ICON,
            "source": self.source,
        }

    def icon_url(self, base: str) -> str | None:
        if not self.item_id.isdigit():
            return None
        return f"{base.rstrip('/')}/{self.item_id}.webp"


@dataclass
class CatalogStats:
    available: bool
    version: str = ""
    item_count: int = 0
    sources: dict[str, int] = field(default_factory=dict)
    categories: dict[str, int] = field(default_factory=dict)
    slots: dict[str, int] = field(default_factory=dict)
    content_sha256: str = ""
    loaded_from: str = ""
    problems: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "available": self.available,
            "version": self.version,
            "item_count": self.item_count,
            "sources": dict(self.sources),
            "categories": dict(self.categories),
            "slots": dict(self.slots),
            "content_sha256": self.content_sha256,
            "loaded_from": self.loaded_from,
            "problems": list(self.problems),
        }


class ItemCatalog:
    """In-memory, read-only item catalog with O(1) id lookup.

    An in-memory dict is deliberate: the shipped catalog is a few tens of
    thousands of small records, which fits comfortably and makes every lookup a
    hash hit. A database would add a dependency and a migration for no benefit
    at this size. If the catalog ever grows past what fits in memory, the
    natural step is to keep this interface and back it with SQLite.
    """

    def __init__(
        self,
        items: dict[str, CatalogItem] | None = None,
        *,
        version: str = "",
        sources: dict[str, int] | None = None,
        content_sha256: str = "",
        loaded_from: str = "",
        problems: list[str] | None = None,
    ) -> None:
        self._items: dict[str, CatalogItem] = items or {}
        self._version = version
        self._sources = sources or {}
        self._sha = content_sha256
        self._loaded_from = loaded_from
        self._problems = problems or []
        #: Lowercased name -> item ids, built once, for substring search.
        self._name_index: dict[str, list[str]] = {}
        for item in self._items.values():
            self._name_index.setdefault(item.name.lower(), []).append(item.item_id)

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #
    @classmethod
    def empty(cls, problem: str = "") -> "ItemCatalog":
        return cls(problems=[problem] if problem else [])

    @classmethod
    def from_file(cls, path: str | Path) -> "ItemCatalog":
        """Load a normalized catalog JSON, or an empty catalog if unavailable.

        A relative path is resolved against both the current directory and the
        backend package root. The second attempt matters in practice: the path
        in the config is relative to ``backend/``, but ``uvicorn`` may be started
        from the repository root, and silently serving an empty catalog there
        would look like a data bug rather than a working-directory one.
        """
        candidates = [Path(path)]
        if not Path(path).is_absolute():
            candidates.append(Path(__file__).resolve().parent.parent / path)

        for p in candidates:
            if p.is_file():
                try:
                    raw = p.read_bytes()
                except OSError as exc:
                    return cls.empty(f"No se pudo leer el catalogo: {type(exc).__name__}.")
                return cls.from_bytes(raw, loaded_from=str(p))
        return cls.empty(f"Catalogo no encontrado en {path}.")

    @classmethod
    def from_bytes(cls, raw: bytes, *, loaded_from: str = "") -> "ItemCatalog":
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return cls.empty("El catalogo no es JSON valido.")
        return cls.from_payload(payload, loaded_from=loaded_from, raw=raw)

    @classmethod
    def from_payload(
        cls, payload: object, *, loaded_from: str = "", raw: bytes = b""
    ) -> "ItemCatalog":
        """Build a catalog from a ``{"items": [...]}`` or bare-list payload.

        Invalid entries are skipped and counted, never silently kept. Duplicate
        ids are resolved deterministically (first entry wins) so the result does
        not depend on dict ordering.
        """
        if isinstance(payload, dict):
            entries = payload.get("items")
            version = str(payload.get("version") or "")
            sources = payload.get("sources") or {}
        elif isinstance(payload, list):
            entries = payload
            version = ""
            sources = {}
        else:
            return cls.empty("Formato de catalogo no reconocido.")

        if not isinstance(entries, list):
            return cls.empty("El campo 'items' no es una lista.")

        items: dict[str, CatalogItem] = {}
        problems: list[str] = []
        skipped = 0
        duplicates = 0

        for entry in entries:
            if not isinstance(entry, dict):
                skipped += 1
                continue
            item = _parse_entry(entry)
            if item is None:
                skipped += 1
                continue
            if item.item_id in items:
                duplicates += 1
                continue
            items[item.item_id] = item

        if skipped:
            problems.append(f"{skipped} entradas invalidas omitidas.")
        if duplicates:
            problems.append(f"{duplicates} duplicados omitidos (gana el primero).")

        sha = hashlib.sha256(raw).hexdigest() if raw else ""
        source_counts: dict[str, int] = {}
        for item in items.values():
            if item.source:
                source_counts[item.source] = source_counts.get(item.source, 0) + 1

        return cls(
            items,
            version=version,
            sources=source_counts if not sources else dict(sources),
            content_sha256=sha,
            loaded_from=loaded_from,
            problems=problems,
        )

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    @property
    def available(self) -> bool:
        return bool(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def get(self, item_id: object) -> CatalogItem | None:
        return self._items.get(str(item_id))

    def search(
        self,
        query: str = "",
        *,
        category: str = "",
        rarity: str = "",
        slot: str = "",
        limit: int = 30,
        offset: int = 0,
    ) -> tuple[list[CatalogItem], int]:
        """Search by id prefix, name substring and/or filters.

        Returns ``(page, total)`` so a client can paginate without loading
        everything. ``total`` is the full match count, not the page size.
        """
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        needle = (query or "").strip().lower()
        category_upper = (category or "").strip().upper()
        rarity_upper = (rarity or "").strip().upper()
        slot_value = (slot or "").strip().lower()

        matches: list[CatalogItem] = []
        for item in self._items.values():
            if category_upper and item.category.upper() != category_upper:
                continue
            if rarity_upper and item.rarity.upper() != rarity_upper:
                continue
            if slot_value and item.slot != slot_value:
                continue
            if needle:
                if not (
                    item.item_id.startswith(needle)
                    or needle in item.name.lower()
                ):
                    continue
            matches.append(item)

        matches.sort(key=lambda i: i.item_id)
        return matches[offset : offset + limit], len(matches)

    def stats(self) -> CatalogStats:
        categories: dict[str, int] = {}
        slots: dict[str, int] = {}
        for item in self._items.values():
            categories[item.category] = categories.get(item.category, 0) + 1
            slots[item.slot] = slots.get(item.slot, 0) + 1
        return CatalogStats(
            available=self.available,
            version=self._version,
            item_count=len(self._items),
            sources=dict(self._sources),
            categories=categories,
            slots=slots,
            content_sha256=self._sha,
            loaded_from=self._loaded_from,
            problems=list(self._problems),
        )

    # ------------------------------------------------------------------ #
    # Enrichment
    # ------------------------------------------------------------------ #
    def enrich(self, item_id: object, *, slot: str = "") -> dict:
        """Catalog view of an item, with an explicit "unknown" shape when absent.

        A caller that renders equipment must be able to show *something* for an
        id the catalog does not know. Returning a fully-populated but fake item
        would be worse than returning ``known=False``.
        """
        item = self.get(item_id)
        if item is None:
            return {
                "item_id": str(item_id),
                "known": False,
                "name": None,
                "category": None,
                "rarity": None,
                "slot": slot or Slot.OTRO.value,
                "image_url": None,
                "image_status": "ausente",
                "fallback_icon": FALLBACK_ICON,
                "source": "",
            }
        data = item.to_dict(icon_base=ICON_CDN_TEMPLATE.rsplit("{id}", 1)[0].rstrip("/"))
        data["known"] = True
        if slot:
            data["slot"] = slot
        return data


def _parse_entry(entry: dict) -> CatalogItem | None:
    """Normalize one raw catalog record. Returns ``None`` when unusable.

    Accepts the ``ItemID`` field names (``itemID``/``description``/``Rare``/...)
    and the normalized ones (``item_id``/``name``/``rarity``/...), so the same
    code ingests both the source format and our own export.
    """
    raw_id = entry.get("itemID", entry.get("item_id"))
    if raw_id is None:
        return None
    item_id = str(raw_id).strip()
    if not item_id.isdigit():
        return None

    name = _first_text(
        entry.get("name"),
        entry.get("description"),
        entry.get("description2"),
        entry.get("itemName"),
    )
    category = str(entry.get("itemType") or entry.get("category") or "").strip()
    collection = str(entry.get("collectionType") or entry.get("collection_type") or "").strip()
    rarity = str(entry.get("Rare") or entry.get("rarity") or "").strip()
    icon = str(entry.get("icon") or "").strip()
    source = str(entry.get("source") or "").strip()
    description = str(entry.get("description2") or "").strip()

    slot = entry.get("slot") or infer_slot(
        item_type=category, collection_type=collection, icon_name=icon
    )
    slot_value = slot.value if isinstance(slot, Slot) else str(slot)

    return CatalogItem(
        item_id=item_id,
        name=name or f"Objeto {item_id}",
        category=category,
        collection_type=collection,
        rarity=rarity,
        icon=icon,
        slot=slot_value,
        source=source,
        description=description,
    )


def _first_text(*values: object) -> str:
    """First non-empty, non-placeholder string. ``NONE``/``Nulla`` are noise."""
    for value in values:
        if not isinstance(value, str):
            continue
        text = value.strip()
        if not text:
            continue
        if text.upper() in {"NONE", "NULL", "NULLA", "N/A", "NA"}:
            continue
        return text
    return ""
