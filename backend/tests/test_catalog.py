"""Tests for the item catalog.

Uses the real catalog code paths against small, explicit fixtures so a failure
points at our logic rather than at whatever data file happens to be present.
"""

from __future__ import annotations

import json

import pytest

from app.catalog import (
    FALLBACK_ICON,
    ICON_CDN_TEMPLATE,
    ItemCatalog,
    _parse_entry,
)


def _payload(*entries: dict) -> bytes:
    return json.dumps({"version": "test-1", "items": list(entries)}).encode()


class TestParsing:
    def test_accepts_itemid_field_names(self):
        item = _parse_entry(
            {
                "itemID": 205000051,
                "description": "White Sport",
                "Rare": "BLUE",
                "itemType": "CLOTHES",
                "collectionType": "NONE",
                "icon": "Icon_Avatar_shoe_cos_Sportswear_white",
            }
        )
        assert item is not None
        assert item.item_id == "205000051"
        assert item.name == "White Sport"
        assert item.rarity == "BLUE"
        assert item.slot == "zapatos"

    def test_accepts_normalized_field_names(self):
        item = _parse_entry(
            {"item_id": "1", "name": "X", "category": "PET", "rarity": "ORANGE"}
        )
        assert item is not None
        assert item.slot == "mascota"

    def test_rejects_non_numeric_id(self):
        assert _parse_entry({"itemID": "abc"}) is None

    def test_rejects_missing_id(self):
        assert _parse_entry({"description": "no id"}) is None

    def test_placeholder_names_are_ignored(self):
        item = _parse_entry({"itemID": "1", "description": "NONE", "description2": "Nulla"})
        # Falls back to a synthetic label rather than echoing "NONE" as a name.
        assert item is not None
        assert item.name == "Objeto 1"

    def test_second_description_used_when_first_is_placeholder(self):
        item = _parse_entry({"itemID": "1", "description": "NONE", "description2": "Real Name"})
        assert item is not None
        assert item.name == "Real Name"


class TestConstruction:
    def test_from_bytes_counts_items(self):
        catalog = ItemCatalog.from_bytes(_payload({"itemID": 1}, {"itemID": 2}))
        assert len(catalog) == 2
        assert catalog.available is True

    def test_invalid_entries_are_reported_not_silent(self):
        catalog = ItemCatalog.from_bytes(
            _payload({"itemID": 1}, {"itemID": "bad"}, "not a dict")
        )
        stats = catalog.stats()
        assert stats.item_count == 1
        assert any("invalidas" in p for p in stats.problems)

    def test_duplicates_are_dropped_and_reported(self):
        catalog = ItemCatalog.from_bytes(
            _payload({"itemID": 1, "description": "first"}, {"itemID": 1, "description": "second"})
        )
        assert len(catalog) == 1
        assert catalog.get("1").name == "first"
        assert any("duplicados" in p for p in catalog.stats().problems)

    def test_missing_file_yields_unavailable_catalog(self, tmp_path):
        catalog = ItemCatalog.from_file(tmp_path / "nope.json")
        assert catalog.available is False
        assert len(catalog) == 0
        assert catalog.stats().problems

    def test_bad_json_yields_unavailable_catalog(self, tmp_path):
        path = tmp_path / "bad.json"
        path.write_text("{not json")
        catalog = ItemCatalog.from_file(path)
        assert catalog.available is False
        assert "JSON" in catalog.stats().problems[0]

    def test_empty_catalog_is_usable(self):
        catalog = ItemCatalog.empty("sin datos")
        items, total = catalog.search("anything")
        assert items == []
        assert total == 0

    def test_relative_path_resolves_against_package_root(self, tmp_path, monkeypatch):
        """A relative path must work even when the cwd is not ``backend/``.

        The configured path is relative to ``backend/``, but the server is often
        started from the repository root. Without the fallback the catalog would
        silently come back empty, which reads as a data problem rather than a
        working-directory one.
        """
        monkeypatch.chdir(tmp_path)
        catalog = ItemCatalog.from_file("catalog/catalog.json")
        assert catalog.available is True
        assert len(catalog) > 0

    def test_missing_relative_path_reports_the_configured_path(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        catalog = ItemCatalog.from_file("catalog/no-existe.json")
        assert catalog.available is False
        assert "no-existe.json" in catalog.stats().problems[0]


class TestSearch:
    @pytest.fixture()
    def catalog(self) -> ItemCatalog:
        return ItemCatalog.from_bytes(
            _payload(
                {"itemID": 1001, "description": "Pug", "Rare": "ORANGE", "itemType": "PET"},
                {"itemID": 1002, "description": "Pug Skin", "Rare": "BLUE", "itemType": "PET"},
                {
                    "itemID": 2001,
                    "description": "AK Skin",
                    "Rare": "PURPLE",
                    "itemType": "CLOTHES",
                    "collectionType": "WEAPON_SKIN",
                },
            )
        )

    def test_search_by_name_substring(self, catalog):
        items, total = catalog.search("pug")
        assert total == 2
        assert {i.item_id for i in items} == {"1001", "1002"}

    def test_search_by_id_prefix(self, catalog):
        items, total = catalog.search("100")
        assert total == 2

    def test_filter_by_slot(self, catalog):
        items, total = catalog.search(slot="arma")
        assert total == 1
        assert items[0].item_id == "2001"

    def test_filter_by_rarity(self, catalog):
        _, total = catalog.search(rarity="orange")
        assert total == 1

    def test_pagination_reports_full_total(self, catalog):
        page, total = catalog.search(limit=1, offset=0)
        assert len(page) == 1
        assert total == 3
        page2, _ = catalog.search(limit=1, offset=1)
        assert page2[0].item_id != page[0].item_id

    def test_limit_is_clamped(self, catalog):
        page, _ = catalog.search(limit=99999)
        assert len(page) <= 200

    def test_negative_offset_clamped(self, catalog):
        page, _ = catalog.search(offset=-5)
        assert len(page) == 3


class TestEnrichment:
    def test_known_item_gets_reference_url(self):
        catalog = ItemCatalog.from_bytes(_payload({"itemID": 205000051, "description": "Shoe"}))
        data = catalog.enrich("205000051")
        assert data["known"] is True
        assert data["image_url"] == ICON_CDN_TEMPLATE.format(id="205000051")
        assert data["image_status"] == "referencia"

    def test_unknown_item_is_explicitly_unknown(self):
        catalog = ItemCatalog.empty()
        data = catalog.enrich("999")
        assert data["known"] is False
        assert data["name"] is None
        assert data["image_url"] is None
        assert data["fallback_icon"] == FALLBACK_ICON

    def test_slot_override_is_respected(self):
        catalog = ItemCatalog.empty()
        assert catalog.enrich("1", slot="torso")["slot"] == "torso"


class TestStats:
    def test_stats_include_hash_and_counts(self):
        raw = _payload(
            {"itemID": 1, "itemType": "PET"},
            {"itemID": 2, "itemType": "PET"},
        )
        catalog = ItemCatalog.from_bytes(raw)
        stats = catalog.stats()
        assert stats.item_count == 2
        assert stats.slots.get("mascota") == 2
        assert len(stats.content_sha256) == 64
        assert stats.version == "test-1"
