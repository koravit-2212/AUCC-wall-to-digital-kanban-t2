"""กฎอัปเดตสถานะกระดานเมื่อได้รับผลของภาพ 1 ภาพ (ตามกฎการอัปเดตสถานะที่ตกลงกับงาน 3)

ใช้ 2 ที่: (1) mock งาน 3 ใช้อัปเดตสถานะจริง  (2) งาน 2 ใช้ "ทำนาย" สถานะที่งาน 3 จะมีหลังรับผล
เพื่อทำลายนิ้วมือ (fingerprint) ของความจำ ถ้างาน 3 ทำต่างจากที่ทำนาย ความจำของ card นั้นจะถูกทิ้งเองในรอบถัดไป (ปลอดภัย)
"""
import copy

RECENT_KEEP = 5


def fingerprint(card):
    """ค่าที่งาน 2 ใช้ตรวจว่าความจำของ card ยังตรงกับสถานะที่งาน 3 ถืออยู่"""
    return {"last_seen_snapshot_id": card.get("last_seen_snapshot_id"), "text": card.get("text"),
            "column_id": card.get("column_id"), "state": card.get("state")}


def apply_result(state, result, card_list_doc):
    """คืนสถานะใหม่ (ไม่แก้ state เดิม) หลังรับ result ของภาพ result['snapshot_id']
    card_list_doc = card-list ของงาน 1 ของภาพนั้น (ใช้ copy bbox/color/embedding ตาม matches)"""
    st = copy.deepcopy(state)
    cards = {c["card_id"]: c for c in st["cards"]}
    sid = result["snapshot_id"]
    snap = card_list_doc["snapshot"]
    notes = {c["note_id"]: c for c in card_list_doc["cards"]}
    by_event = {}
    for e in result["events"]:
        c = cards.get(e["card_id"])
        by_event[e["event_id"]] = e
        t = e["type"]
        sup = e.get("supersedes")
        if sup:
            old = next((x for c2 in cards.values() for x in c2.get("pending_events", []) if x["event_id"] == sup), None)
            for c2 in cards.values():
                c2["pending_events"] = [x for x in c2.get("pending_events", []) if x["event_id"] != sup]
            if e["status"] == "rejected" and c is not None and t == "MOVED":
                c["column_id"] = e.get("from_column_id")
            elif e["status"] == "rejected" and c is not None and t == "REMOVED":
                c["state"] = "active"                 # คนหรือระบบปฏิเสธการดึงออก -> card กลับมาเป็น active
            continue                                  # applied: ผลถูกใช้ไปแล้ว ไม่ต้องทำซ้ำ
        if e["status"] == "rejected":
            continue
        if t == "NEW":
            c = {"card_id": e["card_id"], "state": "active", "column_id": e.get("to_column_id"),
                 "text": e.get("text_after") or "", "color": {"name": e.get("color") or "other", "hex": None},
                 "bbox": None, "embedding": None, "column_confidence": None,
                 "created_snapshot_id": sid, "last_seen_snapshot_id": sid,
                 "last_seen_at": snap["captured_at"], "pending_events": []}
            cards[c["card_id"]] = c
            st["cards"].append(c)
        elif c is None:
            continue
        elif t == "MOVED":
            c["column_id"] = e.get("to_column_id")
        elif t == "EDITED":
            c["text"] = e.get("text_after")
        elif t == "REMOVED":
            c["state"] = "removed"
        elif t == "RESTORED":
            c["state"], c["column_id"] = "active", e.get("to_column_id")
        if e["status"] == "proposed":
            c.setdefault("pending_events", []).append(
                {"event_id": e["event_id"], "type": t, "snapshot_id": e["snapshot_id"],
                 "from_column_id": e.get("from_column_id"), "to_column_id": e.get("to_column_id")})
    for m in result["matches"]:
        c, n = cards.get(m["card_id"]), notes.get(m["note_id"])
        if c is None or n is None:
            continue
        c["bbox"], c["color"] = n["bbox"], {"name": n["color"]["name"], "hex": n["color"].get("hex")}
        c["embedding"] = n.get("embedding")
        c["column_confidence"] = n.get("column_confidence")
        if m.get("column_id"):                        # งาน 2 แก้คอลัมน์ที่เคยอ่านไม่มั่นใจ (ไม่ใช่การย้าย)
            c["column_id"] = m["column_id"]
        c["last_seen_snapshot_id"], c["last_seen_at"] = sid, snap["captured_at"]
    st["as_of_snapshot_id"], st["as_of_captured_at"] = sid, snap["captured_at"]
    st["recent_snapshots"] = ([{"snapshot_id": sid, "captured_at": snap["captured_at"]}]
                              + [r for r in st["recent_snapshots"] if r["snapshot_id"] != sid])[:RECENT_KEEP]
    return st
