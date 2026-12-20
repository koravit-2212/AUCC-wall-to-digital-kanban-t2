"""สร้างและจัดการ event (ตาม event.schema.json)"""
import json


def make_event(n_evt, snap, prev_snap, typ, tr, note, **kw):
    """สร้าง event หนึ่งบรรทัดตาม event.schema.json (ค่าอื่นส่งผ่าน kw แทนค่าเริ่มต้น)"""
    e = {"schema_version": "1.0", "event_id": f"evt-{n_evt:05d}", "project_id": snap["project_id"],
         "board_id": snap["board_id"], "snapshot_id": snap["snapshot_id"],
         "prev_snapshot_id": prev_snap, "occurred_at": snap["captured_at"],
         "recorded_at": snap["captured_at"], "type": typ, "card_id": tr["card_id"],
         "note_id": note["note_id"] if note else None,
         "from_column_id": None, "to_column_id": None, "text_before": None, "text_after": None,
         "color": None, "match": None, "confidence": 1.0, "status": "applied",
         "decision": {"source": "auto"}}
    e.update(kw)
    return e


def effective_events(events):
    """event ที่ยังมีผลจริง: ตัดบรรทัดที่ถูกแทนที่ด้วย supersedes และบรรทัดที่ถูก rejected"""
    replaced = {e["supersedes"] for e in events if e.get("supersedes")}
    return [e for e in events if e["event_id"] not in replaced and e["status"] != "rejected"]


def write_event_log(path, events):
    """event-log.jsonl เพิ่มต่อท้ายอย่างเดียว (หนึ่ง event ต่อบรรทัด)"""
    with open(path, "w", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
