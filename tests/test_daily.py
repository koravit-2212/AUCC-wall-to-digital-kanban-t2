"""โหมดรายวัน (ผ่านสถานะงาน 3 จำลอง): ผลต้องเท่ารันทีเดียว ความจำต้องไม่ทำให้พังเมื่อหาย/เสีย/ไม่ตรงกับงาน 3"""
import copy
import json
import os

import pytest

from _paths import DATA, SCHEMAS
from temporal_sync.board_rules import fingerprint
from temporal_sync.config import DEFAULTS
from temporal_sync.daily import process_snapshot, run_daily
from temporal_sync.io_loader import load_docs
from temporal_sync.matcher import Matcher
from temporal_sync.memory import load_memory, save_memory
from temporal_sync.mock_track3 import ApiError, MockTrack3

CARDS = os.path.join(DATA, "variants", "cer10", "card-lists")
DOCS = load_docs(CARDS, lambda m: None)
BOARD = DOCS[0]["snapshot"]["board_id"]


def t3(path=None):
    return MockTrack3(BOARD, DOCS[0]["snapshot"]["project_id"], SCHEMAS, {d["snapshot"]["snapshot_id"]: d for d in DOCS}, path)


def key(events):
    """เทียบ event แบบไม่สนรหัส (รหัสต่างกันตามโหมด)"""
    return sorted((e["snapshot_id"], e["type"], e["note_id"], e["status"], bool(e.get("supersedes"))) for e in events)


@pytest.fixture(scope="module")
def batch_events():
    m = Matcher(DATA, dict(DEFAULTS), lambda s: None)
    m.run(DOCS)
    return m.events


def test_daily_with_memory_equals_batch(batch_events):
    ev, _, daily = run_daily(DOCS, DATA, dict(DEFAULTS), t3(), BOARD)
    assert key(ev) == key(batch_events)
    assert sum(d["memory_dropped"] for d in daily) == 0           # สถานะที่ทำนายไว้ตรงกับที่งาน 3 ถือจริงทุก card
    ids = [e["event_id"] for e in ev]
    assert len(ids) == len(set(ids))                               # รหัส event ไม่ซ้ำข้ามวัน


def test_without_memory_still_runs_and_validates():
    ev, _, daily = run_daily(DOCS, DATA, dict(DEFAULTS), t3(), BOARD, use_memory=False)
    assert ev and sum(d["memory_used"] for d in daily) == 0       # ผ่าน schema ของงาน 3 จำลองทุกวัน (mock ตรวจให้)


def test_corrupt_or_missing_memory_file(tmp_path):
    assert load_memory(str(tmp_path / "none.json"), BOARD)["cards"] == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    warns = []
    assert load_memory(str(bad), BOARD, warns.append)["cards"] == {} and warns
    other = tmp_path / "other.json"
    save_memory(str(other), {"version": 1, "board_id": "board-อื่น", "cards": {"x": {}}})
    assert load_memory(str(other), BOARD)["cards"] == {}           # ความจำของกระดานอื่นไม่ถูกใช้


def test_failed_put_does_not_save_memory_and_retry_matches_batch(tmp_path, batch_events):
    mem = str(tmp_path / "mem.json")
    track = t3()
    run_daily(DOCS[:4], DATA, dict(DEFAULTS), track, BOARD, None, on_save=lambda m: save_memory(mem, m))
    saved = open(mem, encoding="utf-8").read()
    track.fail_next = 1
    with pytest.raises(ApiError):
        run_daily(DOCS[4:], DATA, dict(DEFAULTS), track, BOARD, load_memory(mem, BOARD), on_save=lambda m: save_memory(mem, m))
    assert open(mem, encoding="utf-8").read() == saved             # ส่งไม่สำเร็จ -> ความจำไม่ขยับ
    ev2, _, _ = run_daily(DOCS[4:], DATA, dict(DEFAULTS), track, BOARD, load_memory(mem, BOARD), on_save=lambda m: save_memory(mem, m))
    first = run_daily(DOCS[:4], DATA, dict(DEFAULTS), t3(), BOARD)[0]
    assert key(first + ev2) == key(batch_events)                   # ปิดโปรแกรมแล้วทำต่อจากไฟล์ได้ ผลเท่ารันทีเดียว


def test_human_edit_in_track3_drops_only_that_cards_memory():
    track = t3()
    run_daily(DOCS[:5], DATA, dict(DEFAULTS), track, BOARD)
    state = track.get_state(BOARD)
    mem = _mem_for(state)
    assert process_snapshot(DOCS[5], state, mem, dict(DEFAULTS), DATA)[3]["memory_used"] == len(state["cards"])
    edited = copy.deepcopy(state)
    edited["cards"][0]["text"] = "คนแก้ข้อความในงาน 3"                      # งาน 3 ไม่ตรงกับที่งาน 2 จำไว้
    stats = process_snapshot(DOCS[5], edited, mem, dict(DEFAULTS), DATA)[3]
    assert stats["memory_dropped"] == 1 and stats["memory_used"] == len(state["cards"]) - 1


def _mem_for(state):
    """ความจำที่ตรงกับ state ทุก card (ไว้ทดสอบการทิ้งทีละ card)"""
    return {"version": 1, "board_id": BOARD, "cards": {
        c["card_id"]: {"fp": fingerprint(c), "text": c["text"], "text_conf": 0.9, "readings": [[c["text"], 0.9]],
                       "gallery": [], "col_unsure": False, "pending": None} for c in state["cards"]}}


def test_removed_review_daily_equals_batch_and_state_roundtrip():
    """REMOVED proposed ต้องไปกลับผ่านสถานะงาน 3 ได้ (งาน 3 ตั้ง removed ไว้ งาน 2 ยังถือว่ารอ) แล้วผลเท่ารันรวด"""
    params = dict(DEFAULTS, removed_review=1)
    m = Matcher(DATA, params, lambda s: None)
    m.run(DOCS)
    track = t3()
    ev, _, daily = run_daily(DOCS, DATA, params, track, BOARD)
    assert key(ev) == key(m.events)
    assert any(e["type"] == "REMOVED" and e["status"] == "rejected" for e in ev)    # มีกรณีถอนจริง ทดสอบทางผ่านสถานะ
    assert sum(d["memory_dropped"] for d in daily) == 0
    final = {c["card_id"]: c for c in track.get_state(BOARD)["cards"]}
    last = DOCS[-1]["snapshot"]["snapshot_id"]
    stale = [c["card_id"] for c in final.values() for x in c.get("pending_events", []) if x["type"] == "REMOVED" and x["snapshot_id"] != last]
    assert not stale                                                  # REMOVED ที่รอยืนยันเหลือได้เฉพาะที่เสนอในภาพสุดท้าย (ยังไม่มีภาพถัดไปมาตัดสิน)
