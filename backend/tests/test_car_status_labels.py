"""كل تسمية حالة عربية قانونية — ومفيش قيمة إنجليزية قديمة بتوصل للشاشة.

الخلل اللي الملف ده بيمنعه: العربية اللي متخزّن لها «workshop» كانت بتظهر في قايمة
العربيات بشريحة عاشرة إنجليزي جانب «تحت الصيانة»، وشارة الصف كانت «workshop» كمان.
"""
from app.api.cars import LEGACY_CANON, STATUS_LABEL, STATUS_SUGGESTIONS, _canon_status, _status_label, statuses

ARABIC = __import__("re").compile(r"[\u0600-\u06FF]")
CANON = {k for k, _ in STATUS_SUGGESTIONS}


def test_every_canonical_label_is_arabic():
    for value, label in STATUS_SUGGESTIONS:
        assert ARABIC.search(label), f"{value} ملهاش تسمية عربية"


def test_legacy_values_map_to_canonical():
    for old in ("available", "workshop", "in_workshop", "under_repair", "maintenance",
                "stock", "in_stock", "sold_out", "purchased"):
        assert _canon_status(old) in CANON, f"{old} ما اتحوّلش لحالة قانونية"


def test_status_label_never_returns_english():
    for raw in ("workshop", "available", "in_workshop", "sold", "ready", "reserved",
                "under_purchase", "received", "inspection", "service", "delivered"):
        label = _status_label(raw)
        assert ARABIC.search(label), f"{raw} طلعت تسمية مش عربية: {label!r}"


def test_unknown_value_is_not_shown_raw():
    # قيمة إنجليزية مش في الخريطة ما تتسرّبش زي ما هي
    assert not ARABIC.search("weird_status")
    assert not __import__("re").match(r"^[a-z_]+$", _status_label("weird_status"))


def test_statuses_endpoint_is_canonical_only():
    out = statuses(db=None, user=None)["statuses"]
    assert [s["value"] for s in out] == [k for k, _ in STATUS_SUGGESTIONS]
    assert all(ARABIC.search(s["label"]) for s in out)


def test_every_legacy_label_is_arabic():
    for old, label in STATUS_LABEL.items():
        assert ARABIC.search(label), f"{old} ملهاش تسمية عربية"
