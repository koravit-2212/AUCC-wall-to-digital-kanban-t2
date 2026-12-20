"""บรรทัดคำสั่ง: python tools/run_matcher.py --cards <โฟลเดอร์ card-list> --root <โฟลเดอร์ embedding> --out <ผลลัพธ์>

ผลใน --out:  event-log.jsonl, matching.json, board_state.json, params.json, warnings.txt
"""
import argparse
import json
import os
import sys

from .config import DEFAULTS, resolve_params
from .events import write_event_log
from .io_loader import load_docs
from .matcher import Matcher


def main(argv=None):
    ap = argparse.ArgumentParser(description="จับคู่ card ข้ามภาพแล้วออก event-log.jsonl")
    ap.add_argument("--cards", required=True, help="โฟลเดอร์ card-list ของงาน 1")
    ap.add_argument("--root", default=".", help="โฟลเดอร์ที่ใช้ต่อกับ embedding.uri")
    ap.add_argument("--out", required=True)
    ap.add_argument("--config", help="ไฟล์ JSON กำหนดน้ำหนัก/เกณฑ์ (คีย์ตรงกับพารามิเตอร์ด้านล่าง) "
                                     "ค่าจาก --config ถูกแทนด้วยตัวเลือกที่พิมพ์ในบรรทัดคำสั่งอีกที")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k, type=type(v), default=None, help=f"(ค่าเริ่มต้น {v})")
    a = ap.parse_args(argv)
    try:
        params = resolve_params(a.config, {k: getattr(a, k) for k in DEFAULTS})
    except ValueError as ex:
        ap.error(str(ex))

    warns = []

    def warn(msg):
        warns.append(msg)
        print("WARN:", msg, file=sys.stderr)

    docs = load_docs(a.cards, warn)
    if not docs:
        sys.exit(f"ไม่พบ card-list ที่ใช้ได้ใน {a.cards}")
    m = Matcher(os.path.abspath(a.root), params, warn)
    m.run(docs)
    os.makedirs(a.out, exist_ok=True)
    write_event_log(os.path.join(a.out, "event-log.jsonl"), m.events)
    json.dump(m.matching, open(os.path.join(a.out, "matching.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    state = [{k: t[k] for k in ("card_id", "state", "column", "text", "color", "miss")} for t in m.tracks]
    json.dump(state, open(os.path.join(a.out, "board_state.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    json.dump(params, open(os.path.join(a.out, "params.json"), "w"), indent=1)
    open(os.path.join(a.out, "warnings.txt"), "w", encoding="utf-8").write("\n".join(warns) + ("\n" if warns else ""))
    print(f"{len(docs)} ภาพ, {len(m.tracks)} cards, {len(m.events)} event lines, {len(warns)} คำเตือน -> {a.out}")
