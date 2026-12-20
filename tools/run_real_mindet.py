#!/usr/bin/env python3
"""
run_real_mindet.py  วิเคราะห์เชิงสำรวจ: กรองวัตถุที่ตรวจเจอด้วย detection_confidence (min_det) ก่อนจับคู่
  python tools/run_real_mindet.py --emb data/real_prj02=data/t1_norm/prj02 --emb data/real_prj05=data/t1_norm/prj05 --out runs/mindet
หมายเหตุ: ค่าเหล่านี้วัดบนข้อมูลชุดเดียวกับที่ใช้ดูผล (ไม่ได้แยก tune/test) จึงเป็นการวิเคราะห์เชิงสำรวจ ไม่ใช่ค่าที่ปรับอย่างถูกวิธี
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_real import run, line  # noqa: E402

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--emb", action="append", required=True, help="โฟลเดอร์ข้อมูล=ฐาน embedding  (ใส่ซ้ำได้หลายโปรเจกต์)")
ap.add_argument("--out", required=True)
ap.add_argument("--values", default="0.55,0.8,0.9,0.95,0.98")
a = ap.parse_args()
res = {}
for pair in a.emb:
    data, emb = pair.split("=")
    name = os.path.basename(os.path.normpath(data))
    res[name] = {}
    for v in [float(x) for x in a.values.split(",")]:
        e = run(data, emb, os.path.join(a.out, name, f"md_{v}"), ["--min_det", str(v)])
        t, m = line(f"{name} min_det={v}", e)
        ev = e["events"]
        m.update(NEW_pred=ev["NEW"]["pred"], REMOVED_pred=ev["REMOVED"]["pred"], id_switches=e["id_switches"],
                 auto=e["auto_share"], applied_P=e["by_status"]["applied"]["correct"] / max(1, e["by_status"]["applied"]["n"]))
        res[name][str(v)] = m
        print(t)
json.dump(res, open(os.path.join(a.out, "mindet_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
