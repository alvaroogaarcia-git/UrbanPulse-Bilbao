"""Semantic search helpers (no model needed)."""
from app.semantic import CATEGORY_LABELS, cosine, normalise, poi_text, text_hash


def test_poi_text_is_multilingual_and_deduplicated():
    t = poi_text({"name": "Zubizuri", "description": "Puente peatonal", "category": "bridge",
                  "names": {"es": "Zubizuri", "en": "Zubizuri"}, "descriptions": {"en": "Footbridge"}})
    assert t.startswith("Zubizuri. Puente peatonal. Footbridge.")
    assert t.count("Zubizuri") == 1
    assert "puente sobre la ría" in t and "zubia" in t


def test_hash_changes_with_model_and_text():
    assert text_hash("a", "m1") != text_hash("a", "m2") != text_hash("b", "m2")
    assert len(text_hash("a", "m")) == 64


def test_vectors():
    v = normalise([3, 4])
    assert abs(v[0] - 0.6) < 1e-9 and abs(v[1] - 0.8) < 1e-9
    assert abs(cosine([1, 0], [2, 0]) - 1) < 1e-9 and abs(cosine([1, 0], [0, 5])) < 1e-9
    assert normalise([0, 0]) == [0.0, 0.0]


def test_every_category_has_three_languages():
    assert all(set(v) == {"es", "eu", "en"} for v in CATEGORY_LABELS.values())
