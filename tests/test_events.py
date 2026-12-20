"""กฎอนุมาน event ด้วย card-list เล็ก ๆ ที่เขียนมือ (1-2 card ต่อภาพ ไม่ใช้ embedding จึงตัดสินจากข้อความ สี ตำแหน่ง)
ดูว่าแต่ละสถานการณ์ได้ event ชนิดและสถานะที่ถูกต้อง ไม่ใช่แค่ F1 รวม"""
from datetime import datetime, timedelta, timezone

from temporal_sync.config import DEFAULTS
from temporal_sync.events import effective_events
from temporal_sync.io_loader import clean_card
from temporal_sync.matcher import Matcher

COL_X = {"backlog": 0.05, "todo": 0.25, "doing": 0.45, "review": 0.65, "done": 0.85}
START = datetime(2026, 11, 2, 9, 0, tzinfo=timezone(timedelta(hours=7)))


def note(nid, col, text, color="yellow", conf=0.99, y=0.3):
    return clean_card({"note_id": nid, "bbox": [COL_X[col], y, 0.085, 0.12], "color": {"name": color, "hex": "#FFDF5D"},
                       "column_id": col, "column_confidence": conf, "text": text, "text_confidence": 0.99,
                       "detection_confidence": 0.95, "flags": []})


def doc(day, *notes):
    t = START + timedelta(days=day)
    sid = f"snap-d{day}"
    return {"snapshot": {"snapshot_id": sid, "project_id": "p", "board_id": "b", "captured_at": t.isoformat()},
            "cards": list(notes), "_dt": t}


def run(*docs):
    m = Matcher(".", dict(DEFAULTS), lambda s: None)
    m.run(list(docs))
    return m.events


def kinds(events, day=None):
    return [(e["type"], e["status"]) for e in events if day is None or e["snapshot_id"] == f"snap-d{day}"]


T = "เขียน API สมาชิก"


def test_first_snapshot_creates_cards():
    ev = run(doc(0, note("a", "todo", T), note("b", "doing", "ออกแบบหน้าจอ", "pink", y=0.6)))
    assert kinds(ev) == [("NEW", "applied")] * 2


def test_unchanged_card_gives_no_event():
    ev = run(doc(0, note("a", "todo", T)), doc(1, note("a", "todo", T)))
    assert kinds(ev, 1) == []


def test_move_gives_moved_applied():
    ev = run(doc(0, note("a", "todo", T)), doc(1, note("a", "doing", T)))
    m = [e for e in ev if e["type"] == "MOVED"]
    assert len(m) == 1 and m[0]["status"] == "applied"
    assert (m[0]["from_column_id"], m[0]["to_column_id"]) == ("todo", "doing")
    assert m[0]["card_id"] == ev[0]["card_id"]                      # card เดิม ไม่ใช่ NEW ใหม่


def test_text_change_gives_edited():
    ev = run(doc(0, note("a", "todo", T)), doc(1, note("a", "todo", T + " และ test")))
    assert kinds(ev, 1) == [("EDITED", "applied")]
    e = ev[-1]
    assert e["text_before"] == T and e["text_after"] == T + " และ test"


def test_move_and_edit_same_day_gives_two_events():
    ev = run(doc(0, note("a", "todo", T)), doc(1, note("a", "doing", T + " ด่วน")))
    assert sorted(t for t, _ in kinds(ev, 1)) == ["EDITED", "MOVED"]


def test_removed_only_after_grace_then_restored():
    other = lambda d: note("b", "done", "ปิดงาน", "pink", y=0.7)       # noqa: E731  มี card อื่นอยู่ เพื่อไม่ให้ภาพว่าง
    ev = run(doc(0, note("a", "todo", T), other(0)), doc(1, other(1)), doc(2, other(2)), doc(3, note("a", "todo", T), other(3)))
    assert kinds(ev, 1) == []                                          # หายภาพแรก ยังไม่ตัดสิน
    assert [t for t, _ in kinds(ev, 2)] == ["REMOVED"]                 # หายครบ grace=2
    assert [t for t, _ in kinds(ev, 3)] == ["RESTORED"]                # กลับมา ไม่ใช่ NEW
    assert next(e for e in ev if e["type"] == "RESTORED")["card_id"] == next(e for e in ev if e["type"] == "REMOVED")["card_id"]


def test_unsure_move_is_proposed_then_confirmed():
    ev = run(doc(0, note("a", "todo", T)), doc(1, note("a", "doing", T, conf=0.5)), doc(2, note("a", "doing", T)))
    first = next(e for e in ev if e["type"] == "MOVED" and not e.get("supersedes"))
    assert first["status"] == "proposed"
    conf = next(e for e in ev if e.get("supersedes") == first["event_id"])
    assert conf["status"] == "applied" and conf["snapshot_id"] == first["snapshot_id"]    # คง snapshot ของเหตุการณ์จริง
    eff = effective_events(ev)
    assert [e["event_id"] for e in eff if e["type"] == "MOVED"] == [conf["event_id"]]


def test_unsure_move_is_rejected_when_next_snapshot_disagrees():
    ev = run(doc(0, note("a", "todo", T)), doc(1, note("a", "doing", T, conf=0.5)), doc(2, note("a", "todo", T)))
    first = next(e for e in ev if e["type"] == "MOVED" and not e.get("supersedes"))
    rej = next(e for e in ev if e.get("supersedes") == first["event_id"])
    assert rej["status"] == "rejected"
    assert not [e for e in effective_events(ev) if e["type"] == "MOVED"]       # ไม่มีการย้ายที่มีผลจริง


def test_unsure_first_column_is_corrected_not_moved():
    ev = run(doc(0, note("a", "todo", T, conf=0.4)), doc(1, note("a", "doing", T)))
    assert "MOVED" not in [e["type"] for e in ev]                      # คอลัมน์แรกอ่านไม่มั่นใจ ภาพถัดไปแก้ค่าเดิม ไม่ใช่การย้าย


# ---------------------------------------------------------------- v2.2: ให้คนช่วยยืนยันในจังหวะที่น่าสงสัย
def run_p(*docs, **params):
    m = Matcher(".", dict(DEFAULTS, **params), lambda s: None)
    m.run(list(docs))
    return m.events


def test_new_entry_columns_default_keeps_old_behavior():
    ev = run(doc(0, note("a", "todo", T)), doc(1, note("a", "todo", T), note("b", "review", "ปิดงานใหม่", "pink", y=0.7)))
    assert kinds(ev, 1) == [("NEW", "applied")]                       # ไม่ตั้งค่า = เหมือนเดิม


def test_new_outside_entry_columns_is_proposed_but_inside_is_applied():
    d0 = doc(0, note("a", "todo", T))
    d1 = doc(1, note("a", "todo", T), note("b", "review", "ปิดงานใหม่", "pink", y=0.7), note("c", "backlog", "ไอเดียใหม่", "green", y=0.5))
    ev = run_p(d0, d1, new_entry_columns="backlog,todo")
    st = {e["note_id"]: e["status"] for e in ev if e["type"] == "NEW" and e["snapshot_id"] == "snap-d1"}
    assert st == {"b": "proposed", "c": "applied"}


def test_new_entry_columns_does_not_touch_first_snapshot():
    ev = run_p(doc(0, note("a", "review", T)), new_entry_columns="backlog,todo")
    assert kinds(ev) == [("NEW", "applied")]                          # ภาพแรก: ทุกใบเป็น NEW อยู่แล้ว ไม่ต้องถาม


def other(d):
    return note("b", "done", "ปิดงาน", "pink", y=0.7)


def test_removed_review_off_is_old_behavior():
    ev = run(doc(0, note("a", "todo", T), other(0)), doc(1, other(1)), doc(2, other(2)))
    assert kinds(ev, 1) == [] and kinds(ev, 2) == [("REMOVED", "applied")]


def test_removed_review_proposes_at_first_miss_and_confirms_at_second():
    ev = run_p(doc(0, note("a", "todo", T), other(0)), doc(1, other(1)), doc(2, other(2)), removed_review=1)
    assert [(e["type"], e["status"]) for e in ev if e["snapshot_id"] == "snap-d1" and not e.get("supersedes")] == [("REMOVED", "proposed")]
    conf = next(e for e in ev if e.get("supersedes"))
    assert conf["status"] == "applied" and conf["snapshot_id"] == "snap-d1"      # คงวันที่เกิดเหตุ = ภาพแรกที่หาย
    assert [e["status"] for e in effective_events(ev) if e["type"] == "REMOVED"] == ["applied"]


def test_removed_review_is_withdrawn_when_card_returns_and_no_restored():
    ev = run_p(doc(0, note("a", "todo", T), other(0)), doc(1, other(1)), doc(2, note("a", "todo", T), other(2)), removed_review=1)
    sup = next(e for e in ev if e.get("supersedes"))
    assert sup["type"] == "REMOVED" and sup["status"] == "rejected"
    assert "RESTORED" not in [e["type"] for e in ev]                  # กลับมาในช่วงรอ = ไม่เคยหาย ไม่ใช่ RESTORED
    assert not [e for e in effective_events(ev) if e["type"] in ("REMOVED", "RESTORED")]


def test_removed_review_needs_grace_above_one():
    ev = run_p(doc(0, note("a", "todo", T), other(0)), doc(1, other(1)), removed_review=1, grace=1)
    assert kinds(ev, 1) == [("REMOVED", "applied")]                   # grace=1 ตัดสินทันที ไม่มีช่วงรอให้เสนอ
