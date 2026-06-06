"""Tests for photo_tag_parser: parse_and_strip() and PhotoTagFilter."""
import pytest

from app.services.photo_tag_parser import PhotoTagFilter, parse_and_strip


# ── parse_and_strip (batch, persistence safety net) ─────────────────────

class TestParseAndStrip:
    def test_basic_extraction(self):
        cleaned, meta = parse_and_strip("look at me :) [PHOTO: tier=0, mood=casual]")
        assert cleaned == "look at me :)"
        assert meta["tier"] == 0
        assert meta["mood"] == "casual"
        assert meta["placeholder"] is True

    def test_no_tag(self):
        cleaned, meta = parse_and_strip("just regular text")
        assert cleaned == "just regular text"
        assert meta is None

    def test_multiple_tags_strips_all_uses_first(self):
        text = "first [PHOTO: tier=1, mood=flirty] second [PHOTO: tier=3, mood=sexy]"
        cleaned, meta = parse_and_strip(text)
        assert "[PHOTO" not in cleaned
        assert meta["tier"] == 1
        assert meta["mood"] == "flirty"

    def test_invalid_mood_defaults_to_casual(self):
        _, meta = parse_and_strip("hey [PHOTO: tier=2, mood=banana]")
        assert meta["mood"] == "casual"

    def test_tier_clamped_to_5(self):
        _, meta = parse_and_strip("hey [PHOTO: tier=9, mood=sexy]")
        assert meta["tier"] == 5

    def test_tag_mid_sentence(self):
        cleaned, _ = parse_and_strip("look at this [PHOTO: tier=0, mood=casual] sunset")
        assert cleaned == "look at this sunset"

    def test_case_insensitive(self):
        _, meta = parse_and_strip("hey [photo: Tier=2, Mood=Flirty]")
        assert meta["tier"] == 2
        assert meta["mood"] == "flirty"

    def test_whitespace_tolerant(self):
        _, meta = parse_and_strip("hey [PHOTO:  tier = 1 , mood = sleepy ]")
        assert meta["tier"] == 1
        assert meta["mood"] == "sleepy"

    def test_empty_string(self):
        cleaned, meta = parse_and_strip("")
        assert cleaned == ""
        assert meta is None

    def test_tag_only(self):
        cleaned, meta = parse_and_strip("[PHOTO: tier=2, mood=flirty]")
        assert cleaned == ""
        assert meta["tier"] == 2


# ── PhotoTagFilter (streaming, the critical path) ──────────────────────

class TestPhotoTagFilter:
    def test_swallows_tag(self):
        f = PhotoTagFilter()
        out = f.feed("hey :) [PHOTO: tier=2, mood=flirty]")
        out += f.flush()
        assert "[PHOTO" not in out
        assert "hey :)" in out
        assert f.photo_meta["tier"] == 2
        assert f.photo_meta["mood"] == "flirty"

    def test_passes_normal_brackets(self):
        f = PhotoTagFilter()
        out = f.feed("the price is [$50] ok")
        out += f.flush()
        assert out == "the price is [$50] ok"
        assert f.photo_meta is None

    def test_char_by_char_streaming(self):
        f = PhotoTagFilter()
        text = "hey [PHOTO: tier=1, mood=casual] bye"
        collected = [f.feed(ch) for ch in text]
        collected.append(f.flush())
        result = "".join(collected)
        assert "[PHOTO" not in result
        assert "hey" in result
        assert "bye" in result
        assert f.photo_meta["tier"] == 1

    def test_realistic_chunks(self):
        f = PhotoTagFilter()
        chunks = ["slow down ", "cowboy. ", "earn it ", ":) [PHO", "TO: tier=", "3, mood=fl", "irty]"]
        collected = [f.feed(c) for c in chunks]
        collected.append(f.flush())
        result = "".join(collected)
        assert result.strip() == "slow down cowboy. earn it :)"
        assert f.photo_meta["tier"] == 3
        assert f.photo_meta["mood"] == "flirty"

    def test_no_tag(self):
        f = PhotoTagFilter()
        out = f.feed("just normal text nothing special")
        out += f.flush()
        assert out == "just normal text nothing special"
        assert f.photo_meta is None

    def test_long_bracket_not_swallowed(self):
        f = PhotoTagFilter()
        long_bracket = "[" + "x" * 60 + "]"
        out = f.feed(long_bracket)
        out += f.flush()
        assert long_bracket in out
        assert f.photo_meta is None

    def test_nested_brackets(self):
        f = PhotoTagFilter()
        out = f.feed("[broken [PHOTO: tier=1, mood=casual]")
        out += f.flush()
        assert "[broken " in out
        assert "[PHOTO" not in out
        assert f.photo_meta["tier"] == 1

    def test_stream_ends_mid_tag(self):
        f = PhotoTagFilter()
        out = f.feed("hey [PHOTO: tier=2, mood=fli")
        out += f.flush()
        assert "[PHOTO: tier=2, mood=fli" in out
        assert f.photo_meta is None

    def test_second_tag_uses_first_meta(self):
        f = PhotoTagFilter()
        out = f.feed("a [PHOTO: tier=1, mood=casual] b [PHOTO: tier=4, mood=sexy]")
        out += f.flush()
        assert "[PHOTO" not in out
        assert f.photo_meta["tier"] == 1
        assert f.photo_meta["mood"] == "casual"

    def test_tag_as_first_token(self):
        f = PhotoTagFilter()
        out = f.feed("[PHOTO: tier=0, mood=casual] hello")
        out += f.flush()
        assert "[PHOTO" not in out
        assert "hello" in out
        assert f.photo_meta["tier"] == 0

    def test_empty_feed(self):
        f = PhotoTagFilter()
        out = f.feed("")
        out += f.flush()
        assert out == ""
        assert f.photo_meta is None
