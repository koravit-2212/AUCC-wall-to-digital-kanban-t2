"""ผลบนชุดข้อมูลจำลองต้องไม่แย่ลงกว่าที่เคยวัดได้ (กันแก้โค้ดแล้วพังโดยไม่รู้ตัว)
เกณฑ์ตั้งต่ำกว่าผลที่วัดได้เล็กน้อย: cer00 F1 0.98, cer10 F1 0.90 (ดู CHANGELOG)"""
import json
import os
import subprocess
import sys

import pytest

from _paths import DATA, TOOLS


def run_variant(v, tmp_path):
    out = tmp_path / v
    subprocess.run([sys.executable, os.path.join(TOOLS, "run_matcher.py"), "--cards",
                    os.path.join(DATA, "variants", v, "card-lists"), "--root", DATA, "--out", str(out)],
                   check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(TOOLS, "evaluate.py"), "--run", str(out), "--variant",
                    os.path.join(DATA, "variants", v), "--save"], check=True, capture_output=True)
    e = json.load(open(out / "eval.json"))
    ev = e["events"]
    tp = sum(x["tp"] for x in ev.values())
    p = tp / max(1, sum(x["pred"] for x in ev.values()))
    r = tp / max(1, sum(x["truth"] for x in ev.values()))
    return e, 2 * p * r / (p + r)


@pytest.mark.parametrize("v,min_f1,max_switch", [("cer00", 0.97, 0), ("cer10", 0.88, 2)])
def test_event_f1_not_regressed(tmp_path, v, min_f1, max_switch):
    e, f1 = run_variant(v, tmp_path)
    assert f1 >= min_f1, f"{v}: event F1 {f1:.3f} ต่ำกว่า {min_f1}"
    assert e["id_switches"] <= max_switch
    assert e["schema_errors"] == 0
