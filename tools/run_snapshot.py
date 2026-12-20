#!/usr/bin/env python3
"""
run_snapshot.py  ประมวลผล "ภาพเดียว" แล้วจบ เหมือนงานจริงที่งาน 3 เรียกทีละวัน (ความต่อเนื่องอยู่ที่ไฟล์ state/ความจำ)

  python tools/run_snapshot.py --card-list cards/day01.json --root data/synthetic --state work/state.json \\
         --memory-file work/memory.json --event-log work/event-log.jsonl --out work/result-day01.json

ทำอะไร: อ่าน card-list 1 ไฟล์ -> อ่านสถานะ (ไม่มีไฟล์ = กระดานว่าง) และความจำ -> process_snapshot
        -> เขียนผล (--out) -> ต่อท้าย event-log -> อัปเดตสถานะด้วย board_rules.apply_result (แทนงาน 3) -> บันทึกความจำ
ลำดับการเขียนเรียงให้ความจำถูกบันทึก "หลังสุด" ถ้าขั้นก่อนหน้าล้ม ความจำไม่ถูกบันทึก
ส่งภาพเดิมซ้ำจะหยุดพร้อมข้อความ (ใส่ --force เพื่อข้ามการตรวจ)
หมายเหตุ: นี่คือเครื่องมือทดสอบฝั่งงาน 2 ไม่ได้ทดแทนฐานข้อมูลของงาน 3
"""
import argparse
import json
import os
import sys

from _paths import SCHEMAS  # noqa: F401  (เพิ่ม src เข้า sys.path)
from temporal_sync.board_rules import apply_result
from temporal_sync.config import DEFAULTS, resolve_params
from temporal_sync.daily import process_snapshot
from temporal_sync.io_loader import load_doc
from temporal_sync.memory import load_memory, save_memory


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    json.dump(obj, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--card-list", required=True, help="card-list.json ของภาพวันนี้ (ไฟล์เดียว)")
    ap.add_argument("--root", default=".", help="root ที่ embedding.uri อ้างอิง")
    ap.add_argument("--state", required=True, help="ไฟล์สถานะกระดาน (ไม่มี = เริ่มกระดานว่าง) จะถูกอัปเดตหลังประมวลผล")
    ap.add_argument("--out", required=True, help="ไฟล์ผลของภาพนี้ (snapshot-result)")
    ap.add_argument("--event-log", help="ไฟล์ event-log.jsonl ที่ต่อท้าย")
    ap.add_argument("--memory-file", help="ไฟล์ความจำ (ไม่ระบุ = ไม่ใช้ความจำ)")
    ap.add_argument("--config")
    ap.add_argument("--quiet", action="store_true", help="ไม่แสดงรายการ event")
    ap.add_argument("--force", action="store_true", help="ประมวลผลต่อแม้ภาพนี้เคยประมวลผลแล้ว")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k, type=type(v), default=None)
    a = ap.parse_args(argv)
    params = resolve_params(a.config, {k: getattr(a, k) for k in DEFAULTS})
    warns = []
    warn = lambda m: (warns.append(m), print("WARN:", m, file=sys.stderr))  # noqa: E731

    try:
        doc = load_doc(a.card_list, warn)
    except ValueError as ex:
        sys.exit(str(ex))
    snap = doc["snapshot"]
    board, project, sid = snap["board_id"], snap["project_id"], snap["snapshot_id"]

    if os.path.exists(a.state):
        state = json.load(open(a.state, encoding="utf-8"))
        if state.get("board_id") != board:
            sys.exit(f"สถานะเป็นของกระดาน {state.get('board_id')} แต่ภาพนี้เป็นของ {board}")
    else:
        state = {"schema_version": "1.0", "board_id": board, "project_id": project, "as_of_snapshot_id": None,
                 "recent_snapshots": [], "cards": []}
    done = {s.get("snapshot_id") if isinstance(s, dict) else s for s in state.get("recent_snapshots", [])}
    if (sid in done or state.get("as_of_snapshot_id") == sid) and not a.force:
        sys.exit(f"ภาพ {sid} ประมวลผลไปแล้ว (ใส่ --force ถ้าต้องการทำซ้ำ)")

    use_memory = bool(a.memory_file)
    memory = load_memory(a.memory_file, board, warn) if use_memory else None
    result, new_memory, _, stats = process_snapshot(doc, state, memory, params, os.path.abspath(a.root), warn, use_memory)

    write_json(a.out, result)
    if a.event_log:
        os.makedirs(os.path.dirname(os.path.abspath(a.event_log)), exist_ok=True)
        with open(a.event_log, "a", encoding="utf-8") as f:
            for e in result["events"]:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    write_json(a.state, apply_result(state, result, doc))
    if use_memory:
        save_memory(a.memory_file, new_memory)
    used = stats.get("memory_used")
    print(f"{sid}: events={len(result['events'])} matches={len(result['matches'])}"
          + (f" ความจำถูกใช้ {used}/{stats.get('cards')} card" if use_memory else " (ไม่ใช้ความจำ)"))
    if not a.quiet:
        for e in result["events"]:
            print("  " + describe(e))


def describe(e):
    """1 บรรทัดต่อ event: ชนิด card สถานะ รายละเอียด (ย้ายคอลัมน์/ข้อความ) และความมั่นใจ"""
    t = e["type"]
    if t == "MOVED":
        detail = f"{e.get('from_column_id')} -> {e.get('to_column_id')}"
    elif t == "EDITED":
        detail = f"\"{e.get('text_before')}\" -> \"{e.get('text_after')}\""
    elif t in ("NEW", "RESTORED"):
        detail = f"ที่ {e.get('to_column_id')}  \"{e.get('text_after') or ''}\""
    else:
        detail = f"จาก {e.get('from_column_id')}"
    conf = e.get("confidence")
    return (f"{t:<8} {e['card_id']}  [{e['status']}]  {detail}"
            + (f"  conf={conf:.2f}" if isinstance(conf, (int, float)) else ""))


if __name__ == "__main__":
    main()
