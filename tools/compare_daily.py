#!/usr/bin/env python3
"""
compare_daily.py  วัดว่าวงรายวัน (ผ่านสถานะงาน 3) เสียความแม่นเท่าไรเทียบกับรันทีเดียว และความจำเสริมช่วยได้เท่าไร

  python tools/compare_daily.py [--data data/synthetic] [--variants cer00 cer05 cer10 cer20]

3 แบบต่อ 1 ชุดข้อมูล:  batch = รันทั้งชุดต่อเนื่อง (มีความจำเต็ม)  |  daily+memory  |  daily ไม่มีความจำ (ใช้แค่สถานะงาน 3)
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

from _paths import DATA, TOOLS


def run(script, v, data, out, extra=()):
    subprocess.run([sys.executable, os.path.join(TOOLS, script), "--cards", os.path.join(data, "variants", v, "card-lists"),
                    "--root", data, "--out", out, *extra], check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(TOOLS, "evaluate.py"), "--run", out, "--variant",
                    os.path.join(data, "variants", v), "--save"], check=True, capture_output=True,
                   env=dict(os.environ, KANBAN_DATA=data))
    e = json.load(open(os.path.join(out, "eval.json")))
    ev = e["events"]
    tp = sum(x["tp"] for x in ev.values())
    p, r = tp / max(1, sum(x["pred"] for x in ev.values())), tp / max(1, sum(x["truth"] for x in ev.values()))
    return (2 * p * r / (p + r) if p + r else 0.0), e["id_switches"]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--variants", nargs="+", default=["cer00", "cer05", "cer10", "cer20"])
    a = ap.parse_args(argv)
    print(f"{'ชุด':7s} {'batch':>14s} {'daily+memory':>16s} {'daily ไม่มีความจำ':>20s}     (event F1 / ID switch)")
    with tempfile.TemporaryDirectory() as tmp:
        for v in a.variants:
            r = [run("run_matcher.py", v, a.data, os.path.join(tmp, v + "b")),
                 run("run_daily.py", v, a.data, os.path.join(tmp, v + "m")),
                 run("run_daily.py", v, a.data, os.path.join(tmp, v + "n"), ["--no-memory"])]
            print(f"{v:7s} " + " ".join(f"{f:10.3f} / {s:<3d}" for f, s in r))


if __name__ == "__main__":
    main()
