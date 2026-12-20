#!/usr/bin/env python3
"""แสดงเฉลย event รายวัน เทียบกับที่ระบบออก   python tools/compare_events.py --run runs/cer10 --variant data/synthetic/variants/cer10"""
import argparse, collections, json, os
from _paths import DATA as root
ap = argparse.ArgumentParser(); ap.add_argument("--run", required=True); ap.add_argument("--variant", required=True)
ap.add_argument("--tol", type=int, default=2); a = ap.parse_args()
jl = lambda p: [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
order = [s["snapshot_id"] for s in json.load(open(os.path.join(root, "snapshots.json"), encoding="utf-8"))]
idx = {s: i for i, s in enumerate(order)}
pm = json.load(open(os.path.join(a.run, "matching.json"), encoding="utf-8"))
tm = json.load(open(os.path.join(a.variant, "truth_matching.json"), encoding="utf-8"))
truth = jl(os.path.join(root, "ground_truth", "events.jsonl")); ev = jl(os.path.join(a.run, "event-log.jsonl"))
label = {t["gt_card_id"]: t["label"] for t in truth}
text0 = {}
c2g = collections.defaultdict(collections.Counter)
for s in order:
    for n, g in tm[s].items():
        if g and pm[s].get(n): c2g[pm[s][n]][g] += 1
c2g = {c: v.most_common(1)[0][0] for c, v in c2g.items()}
repl = {e["supersedes"] for e in ev if e.get("supersedes")}
pred = [dict(e=e, si=idx[e["snapshot_id"]], gt=c2g.get(e["card_id"]), used=False) for e in ev
        if e["event_id"] not in repl and e["status"] != "rejected" and idx[e["snapshot_id"]] > 0]
for t in truth:
    t["si"] = idx[t["snapshot_id"]]; t["hit"] = None
    if t["si"] == 0: continue
    for p in pred:
        if p["used"] or p["gt"] != t["gt_card_id"] or p["e"]["type"] != t["type"]: continue
        d = p["si"] - t["si"]
        ok = (0 <= d <= a.tol) if t["type"] == "REMOVED" else d == 0
        if ok and t["type"] in ("MOVED", "RESTORED", "NEW") and p["e"]["to_column_id"] != t["to_column_id"]: ok = False
        if ok: p["used"] = True; t["hit"] = p; break
def desc(t):
    k = t["type"]
    if k == "MOVED": return f"MOVED   {label[t['gt_card_id']]:7s} {t['from_column_id']} -> {t['to_column_id']}   «{t['text_after']}»"
    if k == "EDITED": return f"EDITED  {label[t['gt_card_id']]:7s} «{t['text_before']}» -> «{t['text_after']}»"
    if k == "NEW": return f"NEW     {label[t['gt_card_id']]:7s} ใน {t['to_column_id']}   «{t['text_after']}»"
    if k == "REMOVED": return f"REMOVED {label[t['gt_card_id']]:7s} จาก {t['from_column_id']}   «{t['text_before']}»"
    return f"RESTORED {label[t['gt_card_id']]:6s} กลับมาที่ {t['to_column_id']}   «{t['text_after']}»"
ok = miss = extra = 0
for si, s in enumerate(order):
    if si == 0: print(f"\n[{s[5:15]}] ภาพแรก: card 13 ใบ (NEW ทั้งหมด ไม่นับ)"); continue
    ts = [t for t in truth if t["si"] == si]; ps = [p for p in pred if p["si"] == si and not p["used"]]
    gap = json.load(open(os.path.join(root, "snapshots.json"), encoding="utf-8"))[si]
    print(f"\n[{s[5:15]}] ห่างจากภาพก่อน {gap['gap_days']} วัน, แสง: {gap['condition']}")
    for t in ts:
        if t["hit"]: ok += 1; st = t["hit"]["e"]["status"]; print(f"  ✓ {desc(t)}" + ("   (ระบบออกเป็น proposed)" if st == "proposed" else ""))
        else: miss += 1; print(f"  ✗ {desc(t)}   <- ระบบไม่ได้ออก   {t['tags']}")
    for p in ps:
        extra += 1; e = p["e"]
        print(f"  + ระบบออกเกิน: {e['type']} {label.get(p['gt'], '?')} to={e['to_column_id']} status={e['status']}")
    if not ts and not ps: print("  (ไม่มีการเปลี่ยนแปลง)")
print(f"\nสรุป: ตรงเฉลย {ok}  พลาด {miss}  ออกเกิน {extra}")
