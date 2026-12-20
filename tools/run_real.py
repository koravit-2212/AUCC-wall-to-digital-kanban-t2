#!/usr/bin/env python3
"""
run_real.py  ทดลอง E4–E6 กับข้อมูลจริง (ต้องรัน build_real_eval.py ก่อนเพื่อได้โฟลเดอร์ข้อมูล)

  python tools/run_real.py --data data/real_prj02 --emb-root <ฐานของ embedding.uri> --out runs/real_prj02
  python tools/run_real.py --data data/real_prj02 --emb-root data/t1_norm/prj02 --out runs/real_prj02
  python tools/run_real.py --data data/real_prj05 --emb-root data/t1_norm/prj05 --out runs/real_prj05

E4  ทุกวัน (ห่าง 1 วัน)                      -> NEW/MOVED P/R/F1, ID switch, สัดส่วน applied/proposed
E5  ถ่ายห่างขึ้น (เลือกทุกวันที่ k = 2, 3 ; ทุก offset)  -> คำนวณเฉลยเหตุการณ์ใหม่จากสถานะรายวัน
E6  ปรับเกณฑ์ให้คนยืนยัน (review_conf, review_margin): เลือกจากครึ่งแรก (tune) แล้ววัดครึ่งหลัง (test)
ผลสรุปเก็บที่ <out>/summary.json และพิมพ์เป็นตาราง
"""
import argparse
import glob
import itertools
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EVTYPES = ("NEW", "MOVED", "EDITED", "REMOVED", "RESTORED")


def jl(p):
    return json.load(open(p, encoding="utf-8"))


def dump(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def derive_events(prev, cur, snap_id, prev_id, gap):
    """เฉลย event ระหว่างสแน็ปช็อตเฉลย 2 วันที่ติดกัน (prev=None คือวันแรก: ทุกใบ NEW)"""
    out = []
    pc = {c["gt_card_id"]: c for c in (prev or {}).get("cards", [])}

    def row(typ, c, **kw):
        base = dict(snapshot_id=snap_id, prev_snapshot_id=prev_id, occurred_at=cur["captured_at"], gt_card_id=c["gt_card_id"],
                    label=c.get("label"), gap_days=gap, type=typ, from_column_id=None, to_column_id=c["column_id"],
                    text_before=None, text_after=c["text"], tags=c.get("tags", []))
        base.update(kw)
        return base

    for c in cur["cards"]:
        live = c.get("on_wall", True) and c.get("visible", True)
        p = pc.get(c["gt_card_id"])
        plive = p is not None and p.get("on_wall", True) and p.get("visible", True)
        if prev is None:
            if live:
                out.append(row("NEW", c))
        elif p is None and live:
            out.append(row("NEW", c))
        elif p is not None and not plive and live:
            out.append(row("RESTORED", c, from_column_id=p["column_id"]))
        elif plive and not live:
            out.append(row("REMOVED", c, from_column_id=p["column_id"], to_column_id=p["column_id"], text_before=p["text"]))
        elif plive and live:
            if p["column_id"] != c["column_id"]:
                out.append(row("MOVED", c, from_column_id=p["column_id"], text_before=p["text"]))
            if p["text"] != c["text"]:
                out.append(row("EDITED", c, from_column_id=c["column_id"], text_before=p["text"]))
    return out


def subset(data, keep, out, variant="t1"):
    """สร้างโฟลเดอร์ข้อมูลใหม่จากสแน็ปช็อตลำดับที่ keep (คำนวณเฉลย event และ gap_days ใหม่)"""
    sn = jl(os.path.join(data, "snapshots.json"))
    tm = jl(os.path.join(data, "variants", variant, "truth_matching.json"))
    if os.path.isdir(out):
        shutil.rmtree(out)
    from datetime import datetime
    prev, prev_t, rows, new_sn = None, None, [], []
    for n, i in enumerate(keep):
        s = sn[i]
        sid = s["snapshot_id"]
        gt = jl(os.path.join(data, "ground_truth", "snapshots", sid + ".json"))
        t = datetime.fromisoformat(s["captured_at"])
        gap = 0 if prev_t is None else (t.date() - prev_t.date()).days
        rows += derive_events(prev, gt, sid, prev["snapshot_id"] if prev else None, gap)
        new_sn.append(dict(s, index=n, gap_days=gap))
        dump(gt, os.path.join(out, "ground_truth", "snapshots", sid + ".json"))
        dump(jl(os.path.join(data, "variants", variant, "card-lists", sid + ".json")),
             os.path.join(out, "variants", variant, "card-lists", sid + ".json"))
        prev, prev_t = gt, t
    dump(new_sn, os.path.join(out, "snapshots.json"))
    dump({new_sn[n]["snapshot_id"]: tm[new_sn[n]["snapshot_id"]] for n in range(len(keep))},
         os.path.join(out, "variants", variant, "truth_matching.json"))
    with open(os.path.join(out, "ground_truth", "events.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return out


def run(data, emb_root, out, extra, variant="t1"):
    env = dict(os.environ, KANBAN_DATA=os.path.abspath(data))
    cards = os.path.join(data, "variants", variant, "card-lists")
    cmd = [sys.executable, os.path.join(HERE, "run_matcher.py"), "--cards", cards, "--root", emb_root, "--out", out] + extra
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, env=env)
    if r.returncode:
        sys.exit("run_matcher ล้ม:\n" + (r.stderr or r.stdout)[-1500:])
    cmd = [sys.executable, os.path.join(HERE, "evaluate.py"), "--run", out, "--variant", os.path.join(data, "variants", variant), "--save"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, env=env)
    if r.returncode:
        sys.exit("evaluate ล้ม:\n" + (r.stderr or r.stdout)[-1500:])
    return jl(os.path.join(out, "eval.json"))


def line(name, e):
    ev = e["events"]
    tp = sum(x["tp"] for x in ev.values())
    npd = sum(x["pred"] for x in ev.values())
    nt = sum(x["truth"] for x in ev.values())
    p, r = tp / max(1, npd), tp / max(1, nt)
    f = 2 * p * r / max(1e-9, p + r)
    a = e["by_status"]["applied"]
    return (f"{name:14s} assoc {e['assoc_acc']:.3f} IDsw {e['id_switches']:3d} | NEW {ev['NEW']['f1']:.2f} MOVED {ev['MOVED']['f1']:.2f} "
            f"ALL P {p:.2f} R {r:.2f} F1 {f:.2f} | auto {e['auto_share']:.0%} applied-P {a['correct'] / max(1, a['n']):.2f}"), dict(P=p, R=r, F1=f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True)
    ap.add_argument("--emb-root", required=True, help="โฟลเดอร์ฐานของ embedding.uri (เช่นที่มี emb/ จากงาน 1)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--variant", default="t1")
    ap.add_argument("extra", nargs="*", help="พารามิเตอร์ส่งต่อให้ตัวจับคู่ เช่น --grace 2")
    a = ap.parse_args()
    summary = {}
    n = len(jl(os.path.join(a.data, "snapshots.json")))

    print("== E4: ทุกวัน ==")
    e = run(a.data, a.emb_root, os.path.join(a.out, "e4"), a.extra, a.variant)
    t, m = line("E4 all-days", e)
    print(t)
    summary["E4"] = dict(eval=e, **m)

    print("\n== E5: ถ่ายห่างขึ้น (เฉลยคำนวณใหม่จากสถานะรายวัน) ==")
    summary["E5"] = {}
    for k in (2, 3):
        res = []
        for off in range(k):
            keep = list(range(off, n, k))
            d = subset(a.data, keep, os.path.join(a.out, f"e5_k{k}_o{off}_data"), a.variant)
            e = run(d, a.emb_root, os.path.join(a.out, f"e5_k{k}_o{off}"), a.extra, a.variant)
            t, m = line(f"k={k} offset={off}", e)
            print(t)
            res.append(m)
        avg = {x: sum(r[x] for r in res) / len(res) for x in ("P", "R", "F1")}
        summary["E5"][f"k{k}"] = dict(runs=res, mean=avg)
        print(f"  เฉลี่ย k={k}: P {avg['P']:.2f} R {avg['R']:.2f} F1 {avg['F1']:.2f}")

    print("\n== E6: ปรับเกณฑ์ proposed (เลือกจากครึ่งแรก ทดสอบครึ่งหลัง) ==")
    mid = n // 2
    tune = subset(a.data, list(range(0, mid + 1)), os.path.join(a.out, "e6_tune_data"), a.variant)
    test = subset(a.data, list(range(mid, n)), os.path.join(a.out, "e6_test_data"), a.variant)
    grid = list(itertools.product((0.55, 0.65, 0.75, 0.85), (0.04, 0.08, 0.12)))
    rows = []
    for rc, rm in grid:
        ex = a.extra + ["--review_conf", str(rc), "--review_margin", str(rm)]
        et = run(tune, a.emb_root, os.path.join(a.out, f"e6_tune_{rc}_{rm}"), ex, a.variant)
        ap_ = et["by_status"]["applied"]
        rows.append(dict(review_conf=rc, review_margin=rm, tune_auto=et["auto_share"],
                         tune_applied_P=ap_["correct"] / max(1, ap_["n"])))
    ok = [r for r in rows if r["tune_applied_P"] >= 0.95] or rows
    best = max(ok, key=lambda r: (r["tune_auto"], r["tune_applied_P"]))
    ex = a.extra + ["--review_conf", str(best["review_conf"]), "--review_margin", str(best["review_margin"])]
    et = run(test, a.emb_root, os.path.join(a.out, "e6_test_best"), ex, a.variant)
    ed = run(test, a.emb_root, os.path.join(a.out, "e6_test_default"), a.extra, a.variant)
    for r in rows:
        print(f"  conf {r['review_conf']:.2f} margin {r['review_margin']:.2f}: tune auto {r['tune_auto']:.0%} applied-P {r['tune_applied_P']:.2f}")
    why = "applied-P>=0.95 บน tune และ auto สูงสุด" if best["tune_applied_P"] >= 0.95 else "ไม่มีค่าใดถึง applied-P 0.95 บน tune จึงเลือกที่ auto สูงสุด"
    print(f"  เลือก conf={best['review_conf']} margin={best['review_margin']} ({why})")
    for nm, x in (("test default", ed), ("test best", et)):
        a_ = x["by_status"]["applied"]
        print(f"  {nm:13s} auto {x['auto_share']:.0%} applied-P {a_['correct'] / max(1, a_['n']):.2f} (n={a_['n']})")
    summary["E6"] = dict(grid=rows, best=best, test_default=ed, test_best=et)
    dump(summary, os.path.join(a.out, "summary.json"))
    print(f"\nสรุปทั้งหมดที่ {a.out}/summary.json")


if __name__ == "__main__":
    main()
