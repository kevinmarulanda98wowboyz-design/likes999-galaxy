"""Tests for the normalized player profile model.

These exercise the real parsing and normalization code — no mocks of our own
logic. The payloads mirror the documented public shape so the field-mapping
paths are actually run.
"""

from __future__ import annotations

import datetime as dt

import pytest

from app.player_profile import (
    MISSING,
    Field,
    FieldStatus,
    PlayerProfile,
    ProfileFetch,
    ProfileFetchStatus,
    Slot,
    infer_slot,
    pick,
    pick_int,
)


class TestCaseTolerantLookup:
    """Providers disagree on key casing; lookups must not care."""

    def test_exact_key(self):
        assert pick({"nickname": "A"}, "nickname") == "A"

    def test_snake_case_alias(self):
        assert pick({"basic_info": "B"}, "basicInfo") == "B"

    def test_upper_case_alias(self):
        assert pick({"NICKNAME": "C"}, "nickname") == "C"

    def test_missing_returns_sentinel(self):
        assert pick({}, "nope") is MISSING

    def test_non_dict_returns_default(self):
        assert pick("not a dict", "x") is MISSING

    def test_first_present_wins(self):
        assert pick({"b": 2, "a": 1}, "a", "b") == 1

    def test_pick_int_coerces_numeric_string(self):
        assert pick_int({"level": "65"}, "level") == 65

    def test_pick_int_rejects_bool(self):
        # bool is an int subclass; a True level would be nonsense.
        assert pick_int({"level": True}, "level") is MISSING

    def test_pick_int_rejects_junk(self):
        assert pick_int({"level": "sixty"}, "level") is MISSING


class TestSlotInference:
    """Slots come from catalog metadata, so they must be evidence-driven."""

    @pytest.mark.parametrize(
        ("icon", "expected"),
        [
            ("Icon_Avatar_shoe_cos_Sportswear_white", Slot.ZAPATOS),
            ("Icon_avatar_accessory_cos_bandana_7", Slot.ACCESORIO),
            ("Icon_avatar_headadditive_cos_facepaint_ind1", Slot.ROSTRO),
            ("Icon_face_male_head_sc_Professor", Slot.AVATAR),
            ("Icon_Pet_Pug", Slot.MASCOTA),
            ("Icon_Avatar_hair_1", Slot.CABEZA),
        ],
    )
    def test_icon_hints(self, icon, expected):
        assert infer_slot(icon_name=icon) == expected

    def test_collection_type_wins(self):
        assert infer_slot(collection_type="WEAPON_SKIN") == Slot.ARMA
        assert infer_slot(collection_type="BANNER") == Slot.BANNER

    def test_item_type_pet(self):
        assert infer_slot(item_type="PET") == Slot.MASCOTA

    def test_unknown_stays_otro(self):
        # The honest answer for something we cannot classify.
        assert infer_slot(item_type="MYSTERY", icon_name="weird") == Slot.OTRO

    def test_empty_inputs(self):
        assert infer_slot() == Slot.OTRO


class TestFieldStatus:
    def test_known_requires_value(self):
        assert Field("x", FieldStatus.DISPONIBLE).known is True
        assert Field(None, FieldStatus.DISPONIBLE).known is False
        assert Field("x", FieldStatus.AUSENTE).known is False

    def test_to_dict_shape(self):
        assert Field(5, FieldStatus.DISPONIBLE).to_dict() == {
            "value": 5,
            "status": "disponible",
            "note": "",
        }


class TestProfileSerialization:
    def test_to_dict_has_all_sections(self):
        profile = PlayerProfile(uid="123", source="test")
        data = profile.to_dict()
        for section in (
            "basic",
            "social",
            "ranks",
            "cosmetics",
            "clan",
            "pet",
            "equipped",
            "sections",
        ):
            assert section in data, section

    def test_unknown_fields_are_not_disponible(self):
        profile = PlayerProfile(uid="123")
        data = profile.to_dict()
        # A fresh profile knows nothing; nothing may claim to be available.
        assert data["basic"]["nickname"]["status"] != "disponible"
        assert data["basic"]["likes"]["value"] is None

    def test_fetch_found_property(self):
        assert ProfileFetch("1", ProfileFetchStatus.COMPLETA).found is True
        assert ProfileFetch("1", ProfileFetchStatus.PARCIAL).found is True
        assert ProfileFetch("1", ProfileFetchStatus.ERROR).found is False
        assert ProfileFetch("1", ProfileFetchStatus.NO_CONSULTADO).found is False
