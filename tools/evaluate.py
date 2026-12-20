#!/usr/bin/env python3
"""
evaluate.py  เทียบผลของตัวจับคู่กับเฉลย

  python tools/evaluate.py --run runs/cer10 --variant data/synthetic/variants/cer10 [--tol 2] [--save]
  python tools/evaluate.py --run runs/track1            (ไม่มีเฉลย: ข้อมูลจริงจากงาน 1 -> แสดงสถิติและตรวจ schema เท่านั้น)

1) การจับคู่: ID switch, ความถูกต้องของการต่อ card ข้ามภาพ, card ที่ถูกรวม/แตก
2) event: precision / recall / F1 แยกชนิด และแยกตามสถานะ applied / proposed
   (ตัดภาพแรกออก เพราะทุก card เป็น NEW อยู่แล้ว)
3) ตรวจ event-log.jsonl กับ event.schema.json
REMOVED ยอมให้ช้ากว่าเฉลยได้ไม่เกิน --tol ภาพ (เพราะต้องรอ grace period)
"""
import argparse
import collections
import json
import os
import sys

from jsonschema import Draft202012Validator

from _paths import DATA as root, SCHEMAS  # noqa: E402


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def effective(events):
    """เหลือเฉพาะ event ล่าสุดของสายที่มี supersedes และตัด rejected ออก"""
    replaced = {e["supersedes"] for e in events if e.get("supersedes")}
    out = []
    for e in events:
        if e["event_id"] in replaced or e["status"] == "rejected":
            continue
        out.append(e)
    return out


def stats_only(a):
    """โหมดไม่มีเฉลย: สรุปสิ่งที่ระบบทำ + ตรวจ event-log กับ schema (ใช้กับข้อมูลจริงจากงาน 1)"""
    events = load_jsonl(os.path.join(a.run, "event-log.jsonl"))
    matching = json.load(open(os.path.join(a.run, "matching.json"), encoding="utf-8"))
    val = Draft202012Validator(json.load(open(os.path.join(SCHEMAS, "event.schema.json"), encoding="utf-8")))
    bad = [(e["event_id"], er.message) for e in events for er in val.iter_errors(e)]
    replaced = {e["supersedes"] for e in events if e.get("supersedes")}
    eff = [e for e in events if e["event_id"] not in replaced and e["status"] != "rejected"]
    print("== โหมดไม่มีเฉลย: ไม่ได้วัดความถูกต้อง เป็นแค่สถิติให้ตรวจความสมเหตุสมผล ==")
    snaps = list(matching)
    print(f"  ภาพ {len(snaps)} ภาพ ({snaps[0][5:15]} ถึง {snaps[-1][5:15]})" if snaps else "  ไม่มีภาพ")
    cards = {c for m in matching.values() for c in m.values() if c}
    print(f"  card ที่ระบบสร้างทั้งหมด {len(cards)} ใบ   event {len(events)} บรรทัด (ใช้ผลจริง {len(eff)}, บรรทัดที่ถูกแทนที่หรือปฏิเสธ {len(events) - len(eff)})")
    print(f"\n  {'ชนิด':9s} {'รวม':>4s} {'applied':>8s} {'proposed':>9s}   ความมั่นใจเฉลี่ย")
    for typ in ("NEW", "MOVED", "EDITED", "REMOVED", "RESTORED"):
        sub = [e for e in eff if e["type"] == typ]
        if not sub:
            print(f"  {typ:9s} {0:4d}")
            continue
        ap_ = sum(e["status"] == "applied" for e in sub)
        print(f"  {typ:9s} {len(sub):4d} {ap_:8d} {len(sub) - ap_:9d}   {sum(e['confidence'] for e in sub) / len(sub):.2f}")
    n_auto = sum(e["status"] == "applied" for e in eff)
    print(f"\n  ระบบตัดสินเองได้ {n_auto / max(1, len(eff)):.0%} ของ event ที่เหลือ {len(eff) - n_auto} รายการรอคนยืนยัน")
    unmatched = sum(1 for m in list(matching.values())[1:] for c in m.values() if c is None)
    print(f"  note ที่ไม่ถูกนับเป็น card ใด (ตรวจเจอแต่ detection_confidence ต่ำ) {unmatched} ใบ")
    new_per = collections.Counter(e["snapshot_id"] for e in eff if e["type"] == "NEW")
    rm = sum(e["type"] == "REMOVED" for e in eff)
    rs = sum(e["type"] == "RESTORED" for e in eff)
    print(f"  NEW หลังภาพแรก {sum(v for k, v in new_per.items() if k != snaps[0])} ใบ   REMOVED {rm}   RESTORED {rs}")
    hints = []
    if rm and rs < rm / 3:
        hints.append("REMOVED เยอะแต่ RESTORED น้อย: ถ้า note หายเพราะถูกบัง/หลุดชั่วคราวจริง ลอง --grace ให้มากขึ้น")
    if sum(v for k, v in new_per.items() if k != snaps[0]) > 0.5 * len(cards):
        hints.append("NEW หลังภาพแรกเยอะผิดปกติ: อาจจับคู่ไม่ติด (เช่น OCR/embedding จากงาน 1 ต่างจากที่คาด) ลองดู board_viewer.html")
    for h in hints:
        print("  ⚠", h)
    print(f"\n== ตรวจ event.schema.json: {len(events)} บรรทัด, error {len(bad)} ==")
    for b in bad[:5]:
        print("  -", b)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--variant", help="โฟลเดอร์ variant ที่มี truth_matching.json (ไม่ใส่ = โหมดไม่มีเฉลย)")
    ap.add_argument("--tol", type=int, default=2)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args()

    has_truth = bool(a.variant) and os.path.exists(os.path.join(a.variant, "truth_matching.json")) \
        and os.path.exists(os.path.join(root, "ground_truth", "events.jsonl")) \
        and os.path.exists(os.path.join(root, "snapshots.json"))
    if not has_truth:
        return stats_only(a)
    order = [s["snapshot_id"] for s in json.load(open(os.path.join(root, "snapshots.json"), encoding="utf-8"))]
    idx = {s: i for i, s in enumerate(order)}
    pred_m = json.load(open(os.path.join(a.run, "matching.json"), encoding="utf-8"))
    truth_m = json.load(open(os.path.join(a.variant, "truth_matching.json"), encoding="utf-8"))
    events = load_jsonl(os.path.join(a.run, "event-log.jsonl"))
    truth_ev = load_jsonl(os.path.join(root, "ground_truth", "events.jsonl"))

    # ---- schema
    val = Draft202012Validator(json.load(open(os.path.join(SCHEMAS, "event.schema.json"), encoding="utf-8")))
    bad = [(e["event_id"], er.message) for e in events for er in val.iter_errors(e)]

    # ---- 1) การจับคู่
    seq = collections.defaultdict(list)           # gt -> [(snap_idx, pred_id)]
    pred2gt = collections.defaultdict(collections.Counter)
    ghost_taken = 0
    for s in order:
        for note, gt in truth_m[s].items():
            pid = pred_m.get(s, {}).get(note)
            if gt is None:
                ghost_taken += pid is not None
                continue
            seq[gt].append((idx[s], pid))
            if pid:
                pred2gt[pid][gt] += 1
    pairs = switches = 0
    for gt, lst in seq.items():
        lst.sort()
        for (_, x), (_, y) in zip(lst, lst[1:]):
            pairs += 1
            switches += x != y
    frag = sum(1 for gt, lst in seq.items() if len({p for _, p in lst}) > 1)
    merged = sum(1 for c in pred2gt.values() if len(c) > 1)
    n_gt, n_pred = len(seq), len(pred2gt)
    card2gt = {pid: c.most_common(1)[0][0] for pid, c in pred2gt.items()}

    print(f"== การจับคู่ ({a.run}) ==")
    print(f"  card จริง {n_gt} ใบ / ระบบสร้าง {n_pred} ใบ")
    print(f"  ต่อ card ข้ามภาพถูก {pairs - switches}/{pairs} = {1 - switches / max(1, pairs):.3f}  (ID switch {switches})")
    print(f"  card จริงที่ถูกแตกเป็นหลาย ID: {frag}   ID ที่ปนหลาย card จริง: {merged}   สิ่งที่ไม่ใช่ note ถูกรับเข้า: {ghost_taken}")

    # ---- 2) event
    eff = effective(events)
    pred = []
    for e in eff:
        si = idx[e["snapshot_id"]]
        if si == 0:
            continue
        pred.append(dict(si=si, type=e["type"], gt=card2gt.get(e["card_id"]), to=e["to_column_id"],
                         status=e["status"], used=False))
    truth = [dict(si=idx[t["snapshot_id"]], type=t["type"], gt=t["gt_card_id"], to=t["to_column_id"], used=False,
                  tags=t["tags"]) for t in truth_ev if idx[t["snapshot_id"]] > 0]
    for p in pred:
        for t in truth:
            if t["used"] or t["gt"] != p["gt"] or t["type"] != p["type"]:
                continue
            d = p["si"] - t["si"]
            ok = (0 <= d <= a.tol) if p["type"] == "REMOVED" else d == 0
            if ok and p["type"] in ("MOVED", "RESTORED", "NEW") and p["to"] != t["to"]:
                ok = False
            if ok:
                p["used"] = t["used"] = True
                p["tags"] = t["tags"]
                break

    print("\n== event (ตัดภาพแรกออก) ==")
    print(f"  {'ชนิด':9s} {'จริง':>5s} {'ระบบ':>5s} {'ถูก':>5s}   P     R     F1")
    tot = [0, 0, 0]
    rows = {}
    for typ in ("NEW", "MOVED", "EDITED", "REMOVED", "RESTORED"):
        tp = sum(p["used"] for p in pred if p["type"] == typ)
        npred = sum(p["type"] == typ for p in pred)
        ntruth = sum(t["type"] == typ for t in truth)
        p_, r_, f_ = prf(tp, npred - tp, ntruth - tp)
        rows[typ] = dict(truth=ntruth, pred=npred, tp=tp, precision=p_, recall=r_, f1=f_)
        print(f"  {typ:9s} {ntruth:5d} {npred:5d} {tp:5d}  {p_:.2f}  {r_:.2f}  {f_:.2f}")
        tot = [tot[0] + tp, tot[1] + npred - tp, tot[2] + ntruth - tp]
    p_, r_, f_ = prf(*tot)
    print(f"  {'รวม':9s} {sum(r['truth'] for r in rows.values()):5d} {len(pred):5d} {tot[0]:5d}  {p_:.2f}  {r_:.2f}  {f_:.2f}")

    print("\n== ตามสถานะ (ใช้ดูว่า proposed ช่วยกรองของผิดได้ไหม) ==")
    stat = {}
    for st in ("applied", "proposed"):
        sub = [p for p in pred if p["status"] == st]
        tp = sum(p["used"] for p in sub)
        stat[st] = dict(n=len(sub), correct=tp)
        print(f"  {st:9s} {len(sub):3d} รายการ ถูก {tp:3d}  ผิด {len(sub) - tp:3d}  precision {tp / max(1, len(sub)):.2f}")
    auto = stat["applied"]["n"] / max(1, len(pred))
    print(f"  ระบบตัดสินเองได้ {auto:.0%} ของ event")

    print("\n== event จริงที่ระบบพลาด ==")
    miss = [t for t in truth if not t["used"]]
    for t in miss:
        print(f"  {order[t['si']][5:15]} {t['type']:8s} gt={t['gt']} tags={t['tags']}")
    if not miss:
        print("  (ไม่มี)")
    fp = [p for p in pred if not p["used"]]
    print(f"\n== event ที่ระบบออกเกิน {len(fp)} รายการ ==")
    for p in fp:
        print(f"  {order[p['si']][5:15]} {p['type']:8s} gt={p['gt']} to={p['to']} status={p['status']}")
    print(f"\n== ตรวจ event.schema.json: {len(events)} บรรทัด, error {len(bad)} ==")
    for b in bad[:5]:
        print("  -", b)

    if a.save:
        res = dict(run=a.run, id_switches=switches, pairs=pairs, assoc_acc=1 - switches / max(1, pairs),
                   fragmented=frag, merged=merged, events=rows, by_status=stat, auto_share=auto,
                   schema_errors=len(bad))
        json.dump(res, open(os.path.join(a.run, "eval.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main() or 0)
