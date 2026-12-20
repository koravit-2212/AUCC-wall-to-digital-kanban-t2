"""โหมดรายวันของงาน 2: ขอสถานะจากงาน 3 -> จับคู่ภาพวันนี้ -> ส่งผลกลับ (ความจำเสริมใช้เฉพาะเมื่อยังตรงกับสถานะงาน 3)

    state = t3.get_state(board)                                  # งาน 3 เป็นแหล่งความจริง
    result, memory = process_snapshot(doc, state, memory, params, root)
    t3.put_result(board, snapshot_id, result)                    # ส่งสำเร็จแล้วค่อยบันทึกความจำ
"""
from datetime import datetime, timezone

import numpy as np

from .board_rules import apply_result, fingerprint
from .config import DEFAULTS
from .cues import center, hex_rgb
from .io_loader import parse_dt
from .matcher import Matcher
from .memory import pack_track, unpack_into

PRODUCER = {"name": "temporal-sync", "version": "2.1"}
STATE_TEXT_CONF = 0.8       # งาน 3 ไม่เก็บความมั่นใจของ OCR -> สมมติค่ากลาง ๆ เมื่อไม่มีความจำ


def tracks_from_state(state, memory, m, use_memory=True):
    """สร้าง track ของตัวจับคู่จากสถานะงาน 3 (+ ความจำที่ยังตรงกัน) คืน (tracks, สรุปการใช้ความจำ)"""
    recent = state.get("recent_snapshots") or []
    stats = {"cards": len(state["cards"]), "memory_used": 0, "memory_dropped": 0, "memory_absent": 0}
    tracks = []
    for c in state["cards"]:
        last = parse_dt(c["last_seen_at"])
        miss = sum(1 for r in recent if parse_dt(r["captured_at"]) > last)    # กี่ภาพที่ผ่านมาแล้วไม่เห็น card นี้
        col = c.get("color") or {}
        tr = dict(card_id=c["card_id"], state="removed" if c["state"] == "removed" else ("missing" if miss else "active"),
                  column=c.get("column_id"), text=c.get("text") or "", text_conf=STATE_TEXT_CONF,
                  color=col.get("name") or "other", rgb=hex_rgb(col.get("hex")),
                  center=center({"bbox": c["bbox"]}) if c.get("bbox") else np.array([0.5, 0.5]),
                  readings=[(c.get("text") or "", STATE_TEXT_CONF)], gallery=[], miss=miss, last_dt=last,
                  pending=None, col_unsure=(c.get("column_confidence") or 1.0) < m.p["col_conf_min"])
        if c.get("embedding"):
            e, _ = m.load_emb({"embedding": c["embedding"]})
            if e is not None:
                tr["gallery"] = [e]
        entry = (memory or {}).get("cards", {}).get(c["card_id"]) if use_memory else None
        if entry is None:
            stats["memory_absent"] += 1
        elif entry["fp"] == fingerprint(c):
            unpack_into(tr, entry)
            stats["memory_used"] += 1
        else:
            stats["memory_dropped"] += 1                 # สถานะงาน 3 ไม่ตรงกับที่เราจำ -> เชื่องาน 3
        pr = [x for x in c.get("pending_events", []) if x["type"] == "REMOVED"]
        if pr:                                           # มี REMOVED ที่รอยืนยัน: งาน 3 ตั้ง state=removed ไว้แล้ว แต่ฝั่งเราถือว่ายังรอ
            when = next((r["captured_at"] for r in recent if r["snapshot_id"] == pr[-1]["snapshot_id"]), c["last_seen_at"])
            tr["state"], tr["miss"] = "missing", max(miss, 1)
            tr["pending_rm"] = {"event_id": pr[-1]["event_id"], "snapshot_id": pr[-1]["snapshot_id"], "prev": None,
                                "occurred_at": when}
        if tr["pending"] is None or tr["pending"].get("event_id") not in {x["event_id"] for x in c.get("pending_events", [])}:
            tr["pending"] = None
            pm = [x for x in c.get("pending_events", []) if x["type"] == "MOVED"]
            if pm:                                       # กู้ MOVED ที่รอยืนยันจากสถานะงาน 3
                x = pm[-1]
                when = next((r["captured_at"] for r in recent if r["snapshot_id"] == x["snapshot_id"]), c["last_seen_at"])
                tr["pending"] = {"event_id": x["event_id"], "from": x.get("from_column_id"), "to": x.get("to_column_id"),
                                 "snapshot_id": x["snapshot_id"], "prev": None, "occurred_at": when, "note_id": None}
        tracks.append(tr)
    return tracks, stats


def process_snapshot(doc, state, memory, params, root, warn=None, use_memory=True):
    """ประมวลผลภาพเดียว คืน (result ตาม snapshot-result.schema.json, ความจำใหม่)  ไม่มีผลข้างเคียงกับ state/memory ที่รับมา"""
    p = dict(DEFAULTS, **params)
    m = Matcher(root, p, warn, id_mode="snapshot")
    m.tracks, stats = tracks_from_state(state, memory, m, use_memory)
    m.prev_snap = state.get("as_of_snapshot_id")
    m.step(doc)
    snap = doc["snapshot"]
    result = {"schema_version": "1.0", "snapshot_id": snap["snapshot_id"], "base_snapshot_id": state.get("as_of_snapshot_id"),
              "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "producer": dict(PRODUCER, params=p, memory=stats if use_memory else {"disabled": True}),
              "events": m.events, "matches": m.matches}
    predicted = apply_result(state, result, doc)           # สถานะที่งาน 3 ควรมีหลังรับผล -> ทำ fingerprint
    cards = {c["card_id"]: c for c in predicted["cards"]}
    new_mem = {"version": 1, "board_id": state["board_id"], "cards": {}}
    for tr in m.tracks:
        c = cards.get(tr["card_id"])
        if c is not None:
            new_mem["cards"][tr["card_id"]] = pack_track(tr, fingerprint(c))
    return result, new_mem, dict(m.matching), stats


def run_daily(docs, root, params, t3, board_id, memory=None, use_memory=True, on_save=None, warn=None):
    """วนทีละภาพกับงาน 3: ถ้าส่งไม่สำเร็จจะไม่บันทึกความจำของรอบนั้น แล้วโยนข้อผิดพลาดต่อ
    คืน (events ทั้งหมด, matching, สรุปความจำรายวัน)"""
    memory = memory or {"version": 1, "board_id": board_id, "cards": {}}
    events, matching, daily = [], {}, []
    for doc in docs:
        state = t3.get_state(board_id)
        result, new_mem, mp, stats = process_snapshot(doc, state, memory, params, root, warn, use_memory)
        t3.put_result(board_id, doc["snapshot"]["snapshot_id"], result)        # ล้ม -> ออกจากฟังก์ชันก่อนบันทึกความจำ
        memory = new_mem
        if on_save:
            on_save(memory)
        events += result["events"]
        matching.update(mp)
        daily.append(dict(snapshot_id=doc["snapshot"]["snapshot_id"], **stats))
    return events, matching, daily
