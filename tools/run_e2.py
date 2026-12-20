#!/usr/bin/env python3
"""
E2 Ablation ตามคู่มือ: ข้อความอย่างเดียว / ตำแหน่งอย่างเดียว / ลายมืออย่างเดียว / รวมทุกอย่าง
(เพิ่ม สีอย่างเดียว และแบบ "ตัดทีละอย่าง" เป็นข้อมูลประกอบ)   ตัวชี้วัด: matching F1 และจำนวน ID switch
   python tools/run_e2.py [cer00 cer10 ...]      (ค่าเริ่มต้น: cer10)

matching F1 = F1 ระดับคู่ note: นับคู่ note (ข้ามทุกภาพ) ที่ระบบให้ card_id เดียวกัน เทียบกับคู่ที่เป็น card จริงใบเดียวกัน
หมายเหตุ: ใช้เกณฑ์ --thr เดิม (0.5) ทุกแถว ไม่ได้ปรับใหม่ต่อหลักฐาน
"""
import itertools, json, os, subprocess, sys
from _paths import ROOT, DATA, RUNS, TOOLS  # noqa: E402
root = ROOT


def sh(cmd):
    """รันโปรแกรมลูก ถ้าล้มให้แสดงข้อความ error จริงแล้วหยุด (เดิมซ่อนไว้ ทำให้ debug ยาก)"""
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
    if r.returncode != 0:
        print("\nคำสั่งนี้ล้ม:", " ".join(map(str, cmd[1:])), "\n--- ข้อความ error ---\n" + (r.stderr or r.stdout).strip()[-1500:])
        sys.exit(1)
    return r
CONFIGS = [
    ("ข้อความอย่างเดียว",   ["--w_visual", "0", "--w_color", "0", "--w_pos", "0"]),
    ("ตำแหน่งอย่างเดียว",   ["--w_text", "0", "--w_visual", "0", "--w_color", "0"]),
    ("ลายมืออย่างเดียว",    ["--w_text", "0", "--w_color", "0", "--w_pos", "0"]),
    ("สีอย่างเดียว",        ["--w_text", "0", "--w_visual", "0", "--w_pos", "0"]),
    ("รวมทุกอย่าง",         []),
    ("รวม ตัดข้อความ",      ["--w_text", "0"]),
    ("รวม ตัดลายมือ",       ["--w_visual", "0"]),
    ("รวม ตัดสี",           ["--w_color", "0"]),
    ("รวม ตัดตำแหน่ง",      ["--w_pos", "0"]),
]

def pair_f1(pred, truth):
    pp, tp_ = set(), set()
    byp, byt = {}, {}
    for s in truth:
        for n, g in truth[s].items():
            if g: byt.setdefault(g, []).append((s, n))
            c = pred.get(s, {}).get(n)
            if c: byp.setdefault(c, []).append((s, n))
    for d, out in ((byp, pp), (byt, tp_)):
        for lst in d.values():
            out.update(itertools.combinations(sorted(lst), 2))
    tp = len(pp & tp_)
    p, r = tp / max(1, len(pp)), tp / max(1, len(tp_))
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)

for v in (sys.argv[1:] or ["cer10"]):
    truth = json.load(open(os.path.join(DATA, "variants", v, "truth_matching.json"), encoding="utf-8"))
    print(f"\n=== E2 บนชุด {v} ===")
    print(f"{'หลักฐาน':20s} {'match P':>7s} {'match R':>7s} {'match F1':>8s} {'IDsw':>5s} {'แตก ID':>6s} {'ปน ID':>6s} {'event F1':>8s}")
    for name, args in CONFIGS:
        out = os.path.join(RUNS, "e2", v, str(CONFIGS.index((name, args))))
        sh([sys.executable, os.path.join(TOOLS, "run_matcher.py"), "--cards", os.path.join(DATA, "variants", v, "card-lists"),
            "--root", DATA, "--out", out] + args)
        sh([sys.executable, os.path.join(TOOLS, "evaluate.py"), "--run", out, "--variant", os.path.join(DATA, "variants", v), "--save"])
        e = json.load(open(os.path.join(out, "eval.json")))
        pred = json.load(open(os.path.join(out, "matching.json"), encoding="utf-8"))
        p, r, f = pair_f1(pred, truth)
        ev = e["events"]; tp = sum(x["tp"] for x in ev.values()); n = sum(x["pred"] for x in ev.values()); t = sum(x["truth"] for x in ev.values())
        ep, er = tp / max(1, n), tp / max(1, t)
        ef = 2 * ep * er / (ep + er) if ep + er else 0.0
        print(f"{name:20s} {p:7.2f} {r:7.2f} {f:8.2f} {e['id_switches']:5d} {e['fragmented']:6d} {e['merged']:6d} {ef:8.2f}")
