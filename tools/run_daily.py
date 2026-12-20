#!/usr/bin/env python3
"""
run_daily.py  จำลองวงรายวันของงาน 2 ↔ งาน 3 (mock) ทีละภาพ แล้วเก็บผลเหมือน run_matcher.py จึงใช้ evaluate.py วัดต่อได้

  python tools/run_daily.py --cards data/synthetic/variants/cer10/card-lists --root data/synthetic --out runs/daily_cer10
  python tools/run_daily.py ... --no-memory          # ไม่ใช้ความจำเสริม (ใช้แค่สถานะที่งาน 3 ส่งมา)
  python tools/run_daily.py ... --memory-file m.json # เก็บความจำลงไฟล์ (ต่อวันถัดไปได้แม้ปิดโปรแกรม)
"""
import argparse
import json
import os
import sys

from _paths import SCHEMAS  # noqa: F401  (เพิ่ม src เข้า sys.path)
from temporal_sync.config import DEFAULTS, resolve_params
from temporal_sync.daily import run_daily
from temporal_sync.events import write_event_log
from temporal_sync.io_loader import load_docs
from temporal_sync.memory import load_memory, save_memory
from temporal_sync.mock_track3 import MockTrack3


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cards", required=True)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--config")
    ap.add_argument("--no-memory", action="store_true")
    ap.add_argument("--memory-file", help="ไฟล์ความจำ (ไม่ระบุ = ไว้ในหน่วยความจำเฉพาะรอบนี้)")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k, type=type(v), default=None)
    a = ap.parse_args(argv)
    params = resolve_params(a.config, {k: getattr(a, k) for k in DEFAULTS})
    warns = []
    warn = lambda m: (warns.append(m), print("WARN:", m, file=sys.stderr))  # noqa: E731
    docs = load_docs(a.cards, warn)
    if not docs:
        sys.exit(f"ไม่พบ card-list ที่ใช้ได้ใน {a.cards}")
    s0 = docs[0]["snapshot"]
    board, project = s0["board_id"], s0["project_id"]
    t3 = MockTrack3(board, project, SCHEMAS, {d["snapshot"]["snapshot_id"]: d for d in docs})
    memory = None if a.no_memory else load_memory(a.memory_file, board, warn)
    events, matching, daily = run_daily(docs, os.path.abspath(a.root), params, t3, board, memory,
                                        use_memory=not a.no_memory,
                                        on_save=None if a.no_memory else (lambda m: save_memory(a.memory_file, m)), warn=warn)
    os.makedirs(a.out, exist_ok=True)
    write_event_log(os.path.join(a.out, "event-log.jsonl"), events)
    json.dump(matching, open(os.path.join(a.out, "matching.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(t3.state, open(os.path.join(a.out, "board_state_track3.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(daily, open(os.path.join(a.out, "memory_usage.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(params, open(os.path.join(a.out, "params.json"), "w"), indent=1)
    open(os.path.join(a.out, "warnings.txt"), "w", encoding="utf-8").write("\n".join(warns) + ("\n" if warns else ""))
    used = sum(d["memory_used"] for d in daily)
    tot = sum(d["cards"] for d in daily)
    print(f"{len(docs)} ภาพ, {len(t3.state['cards'])} cards, {len(events)} event lines, ความจำถูกใช้ {used}/{tot} card-วัน -> {a.out}")


if __name__ == "__main__":
    main()
