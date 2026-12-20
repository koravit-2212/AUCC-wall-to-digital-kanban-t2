#!/usr/bin/env python3
"""
compare_review.py  วัดผลก่อน/หลังของกฎให้คนยืนยัน (new_entry_columns, removed_review) บนชุดข้อมูลหลาย seed

  python tools/compare_review.py [--data data/synthetic data_seed11 ...] [--variants cer00 cer10 cer20]

ต่อหนึ่งชุด/ตัวเลือก แสดง  event F1 | precision ของ applied | % ที่ตัดสินเอง | จำนวน proposed | ID switch | NEW แบบ proposed | REMOVED ที่เสนอแล้วถูกถอน
(F1 ไม่เปลี่ยนเมื่อ REMOVED proposed ถูกยืนยันภายหลัง เพราะตัวประเมินนับผลสุดท้าย ผลของตัวเลือกนี้จึงดูที่คอลัมน์ "ถูกถอน" = งานที่คนต้องเห็นเพิ่ม)
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

from _paths import DATA, TOOLS

SETTINGS = [("เดิม", []),
            ("NEW นอก backlog/todo = proposed", ["--new_entry_columns", "backlog,todo"]),
            ("REMOVED proposed ภาพแรกที่หาย", ["--removed_review", "1"]),
            ("ทั้งสองอย่าง", ["--new_entry_columns", "backlog,todo", "--removed_review", "1"])]


def measure(data, v, extra, tmp):
    out = tempfile.mkdtemp(dir=tmp)
    env = dict(os.environ, KANBAN_DATA=data)
    subprocess.run([sys.executable, os.path.join(TOOLS, "run_matcher.py"), "--cards", os.path.join(data, "variants", v, "card-lists"),
                    "--root", data, "--out", out, *extra], check=True, capture_output=True, env=env)
    subprocess.run([sys.executable, os.path.join(TOOLS, "evaluate.py"), "--run", out, "--variant",
                    os.path.join(data, "variants", v), "--save"], check=True, capture_output=True, env=env)
    e = json.load(open(os.path.join(out, "eval.json")))
    ev = e["events"]
    tp = sum(x["tp"] for x in ev.values())
    p, r = tp / max(1, sum(x["pred"] for x in ev.values())), tp / max(1, sum(x["truth"] for x in ev.values()))
    a = e["by_status"].get("applied", {"n": 0, "correct": 0})
    pr = e["by_status"].get("proposed", {"n": 0})
    evs = [json.loads(l) for l in open(os.path.join(out, "event-log.jsonl"), encoding="utf-8") if l.strip()]
    withdrawn = sum(1 for x in evs if x["type"] == "REMOVED" and x["status"] == "rejected")      # เสนอ REMOVED แล้วถูกล้มล้าง = ภาระคนที่เพิ่มขึ้น
    new_p = sum(1 for x in evs if x["type"] == "NEW" and x["status"] == "proposed")
    return dict(withdrawn=withdrawn, new_p=new_p, f1=2 * p * r / (p + r) if p + r else 0.0, ap=a["correct"] / max(1, a["n"]), auto=e["auto_share"],
                prop=pr["n"], sw=e["id_switches"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", nargs="+", default=[DATA])
    ap.add_argument("--variants", nargs="+", default=["cer00", "cer05", "cer10", "cer20"])
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        for d in a.data:
            print(f"\n## {d}")
            print(f"{'ชุด':6s} {'ตัวเลือก':34s} {'F1':>6s} {'applied-P':>10s} {'auto%':>6s} ")
            for v in a.variants:
                for name, extra in SETTINGS:
                    m = measure(d, v, extra, tmp)
                    print(f"{v:6s} {name:34s} {m['f1']:6.3f} {m['ap']:10.2f} {m['auto']*100 if m['auto']<=1 else m['auto']:5.0f}% {m['prop']:9d} {m['sw']:5d} {m['new_p']:5d} {m['withdrawn']:15d}")


if __name__ == "__main__":
    main()
