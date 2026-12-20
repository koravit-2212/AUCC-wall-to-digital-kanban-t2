#!/usr/bin/env python3
"""รัน matcher + evaluate ทุก variant (E1 = cer00, E3 = cer05/10/20) แล้วสรุปเป็นตารางเดียว
   python tools/run_experiments.py [--grace 2 --edit_ratio 0.10 ...]  (พารามิเตอร์ส่งต่อให้ตัวจับคู่)"""
import json, subprocess, sys, os
from _paths import ROOT, DATA, RUNS, TOOLS  # noqa: E402
root = ROOT


def sh(cmd):
    """รันโปรแกรมลูก ถ้าล้มให้แสดงข้อความ error จริงแล้วหยุด (เดิมซ่อนไว้ ทำให้ debug ยาก)"""
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
    if r.returncode != 0:
        print("\nคำสั่งนี้ล้ม:", " ".join(map(str, cmd[1:])), "\n--- ข้อความ error ---\n" + (r.stderr or r.stdout).strip()[-1500:])
        sys.exit(1)
    return r
extra = sys.argv[1:]
rows = []
for v in ("cer00", "cer05", "cer10", "cer20"):
    out = os.path.join(RUNS, v)
    sh([sys.executable, os.path.join(TOOLS, "run_matcher.py"), "--cards", os.path.join(DATA, "variants", v, "card-lists"),
        "--root", DATA, "--out", out] + extra)
    sh([sys.executable, os.path.join(TOOLS, "evaluate.py"), "--run", out, "--variant", os.path.join(DATA, "variants", v), "--save"])
    rows.append((v, json.load(open(os.path.join(out, "eval.json")))))
print(f"{'variant':7s} {'assoc':>6s} {'IDsw':>4s} | " + " ".join(f"{t:>8s}" for t in ("NEW", "MOVED", "EDITED", "REMOVED", "RESTORED", "ALL")) + " | auto%  applied-P  schema-err")
for v, e in rows:
    ev = e["events"]; tp = sum(x["tp"] for x in ev.values()); npd = sum(x["pred"] for x in ev.values()); nt = sum(x["truth"] for x in ev.values())
    p, r = tp / max(1, npd), tp / max(1, nt); f = 2 * p * r / max(1e-9, p + r)
    a = e["by_status"]["applied"]
    print(f"{v:7s} {e['assoc_acc']:6.3f} {e['id_switches']:4d} | " + " ".join(f"{ev[t]['f1']:8.2f}" for t in ("NEW", "MOVED", "EDITED", "REMOVED", "RESTORED")) +
          f" {f:8.2f} | {e['auto_share']:4.0%}   {a['correct'] / max(1, a['n']):.2f}      {e['schema_errors']}")
print("(ตัวเลขใต้ชนิด event คือ F1; assoc = สัดส่วนการต่อ card ข้ามภาพถูก)")
