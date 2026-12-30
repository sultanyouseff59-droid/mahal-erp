"""الـ١٠ حالات وانتقالاتها: كل انتقال لازم يكون معرّف، والانتقال الغلط بيترفض.

القواعد اللي الملف ده بيحرسها: الشراء ≠ الاستلام، والاستلام ≠ جاهز للبيع.
"""
import pytest

from app.api.cars import STATUS_LABEL, STATUS_SUGGESTIONS, TRANSITIONS, _canon_status, _status_label, statuses

CANON = {k for k, _ in STATUS_SUGGESTIONS}


def test_ten_statuses():
    assert len(STATUS_SUGGESTIONS) == 10
    assert len(CANON) == 10


def test_every_status_has_transitions_and_targets_exist():
    for k, _ in STATUS_SUGGESTIONS:
        assert k in TRANSITIONS, f"{k} ملوش انتقالات"
        for nxt in TRANSITIONS[k]:
            assert nxt in CANON, f"{k} بيشاور على حالة مش موجودة: {nxt}"


def test_purchase_is_not_receipt_and_receipt_is_not_ready():
    assert "ready" not in TRANSITIONS["under_purchase"], "الشراء مينفعش يبقى جاهز للبيع على طول"
    assert "sold" not in TRANSITIONS["received"], "الاستلام مينفعش يبيع"
    assert "ready" in TRANSITIONS["received"]


def test_sold_goes_to_delivery_or_return_only():
    assert set(TRANSITIONS["sold"]) == {"delivered", "returned"}


def test_no_status_transitions_to_itself():
    for k, vs in TRANSITIONS.items():
        assert k not in vs, f"{k} بيرجع لنفسه"


def test_endpoint_exposes_next_for_every_status():
    out = statuses(db=None, user=None)["statuses"]
    assert len(out) == 10
    for row in out:
        assert isinstance(row["next"], list) and row["next"], f"{row['value']} مفيهوش خطوة تالية"
        assert all(n in CANON for n in row["next"])


def test_legacy_values_land_on_canonical_statuses():
    assert _canon_status("available") == "ready"
    assert _canon_status("workshop") == "service"
    assert _status_label("returned") == "مرتجعة"
