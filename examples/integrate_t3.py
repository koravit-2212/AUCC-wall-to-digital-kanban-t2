#!/usr/bin/env python3
"""ตัวอย่างที่งาน 3 ใช้เรียกงาน 2 ต่อ 1 ภาพ (ไม่ใช่ main ของงานจริง คัดลอกไปปรับได้)

ที่นี่ "DB ของงาน 3" จำลองด้วย dict ในหน่วยความจำ ให้ดูแค่ลำดับ:
  1) โหลดสถานะกระดาน (board-state) จาก DB          -> state
  2) โหลดความจำของงาน 2 ของกระดานนี้ (ไม่มี = None)  -> memory
  3) result, memory, _, _ = process_snapshot(doc, state, memory, params, root)
  4) ธุรกรรมเดียว: บันทึก events ลง event log, อัปเดตกระดานตามกฎ (apply_result), บันทึกความจำ
     ถ้าขั้น 4 ล้มเหลว ห้ามบันทึกความจำ (วันถัดไปจะเริ่มจากสถานะของงาน 3 เอง ไม่เสียหาย)

รัน:  python examples/integrate_t3.py --cards data/synthetic/variants/cer10/card-lists --root data/synthetic
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))  # ไม่ต้องติดตั้ง

from temporal_sync.board_rules import apply_result   # กฎอัปเดตกระดานเดียวกับข้อ 3 ของ api/PROPOSAL.md
from temporal_sync.config import DEFAULTS
from temporal_sync.daily import process_snapshot
from temporal_sync.io_loader import load_doc


def empty_state(board_id, project_id):
    """วันแรก: กระดานยังไม่เคยมีภาพ"""
    return {"schema_version": "1.0", "board_id": board_id, "project_id": project_id, "as_of_snapshot_id": None,
            "recent_snapshots": [], "cards": []}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cards", required=True, help="โฟลเดอร์ card-list ของงาน 1 (จำลองที่เก็บไฟล์ร่วม)")
    ap.add_argument("--root", default=".", help="root ที่ embedding.uri อ้างอิง (ทั้งสามงานต้องเห็น path เดียวกัน)")
    a = ap.parse_args()
    # งานจริง: ไม่ต้องอ่านทั้งโฟลเดอร์ แค่เรียก load_doc(path หรือ dict) กับ card-list ของภาพที่ T1 เพิ่งทำเสร็จ
    files = sorted(os.path.join(a.cards, f) for f in os.listdir(a.cards) if f.endswith(".json"))
    docs = sorted((load_doc(f) for f in files), key=lambda d: d["_dt"])      # ตัวอย่างนี้อ่านหลายวันมาวนให้ดูผลเท่านั้น
    s0 = docs[0]["snapshot"]

    db = {"state": empty_state(s0["board_id"], s0["project_id"]), "memory": None, "event_log": []}   # <- DB ของงาน 3

    for doc in docs:                                           # งานจริง: ทีละภาพ เมื่องาน 1 ประมวลผลภาพเสร็จ
        state, memory = db["state"], db["memory"]              # 1) และ 2)
        result, new_memory, _, stats = process_snapshot(doc, state, memory, dict(DEFAULTS), os.path.abspath(a.root))   # 3)
        # 4) ---- ธุรกรรมเดียว ----
        db["event_log"] += result["events"]                    #   event-log.jsonl ต่อท้ายอย่างเดียว
        db["state"] = apply_result(state, result, doc)         #   (งาน 3 ใช้กฎของตัวเองได้ ต้องให้ผลเหมือนกัน)
        db["memory"] = new_memory                              #   บันทึกหลังสำเร็จเท่านั้น
        # ---------------------
        print(doc["snapshot"]["snapshot_id"], f"events={len(result['events'])}", f"matches={len(result['matches'])}")

    cards = db["state"]["cards"]
    print(f"เสร็จ: {len(docs)} ภาพ, {len(cards)} cards, {len(db['event_log'])} event lines")


if __name__ == "__main__":
    main()
