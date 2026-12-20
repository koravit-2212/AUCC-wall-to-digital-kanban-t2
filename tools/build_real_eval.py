#!/usr/bin/env python3
"""
build_real_eval.py  เตรียมข้อมูลจริง (card-list จากงาน 1 + เฉลย) ให้ evaluate.py วัดต่อได้

ข้อมูลจริงไม่มี id ของ note ที่ตรงกับเฉลย จึงสร้าง truth_matching.json (note -> gt_card_id) จาก
ข้อความ (OCR เทียบข้อความเฉลย) + คอลัมน์ ของแต่ละวัน ด้วย Hungarian แล้วรายงานรายการที่กำกวมให้คนตรวจ

  python tools/build_real_eval.py --cards D:/AUCC/card_lists_prj02 --gt prj02 --out data/real_prj02
  KANBAN_DATA=data/real_prj02 python tools/run_matcher.py --cards data/real_prj02/variants/t1/card-lists --root <ฐานของ embedding.uri> --out runs/real_prj02
  KANBAN_DATA=data/real_prj02 python tools/evaluate.py --run runs/real_prj02 --variant data/real_prj02/variants/t1

ตรวจเครื่องมือกับข้อมูลจำลองที่มีเฉลยจริง:
  python tools/build_real_eval.py --cards data/synthetic/variants/cer10/card-lists --gt data/synthetic/ground_truth \
      --out /tmp/chk --check data/synthetic/variants/cer10/truth_matching.json
กติกา: เจอการ์ดที่ไม่ใช่ note ในเฉลย (sim ต่ำกว่า --min-sim) -> None ; การ์ดเฉลยที่ไม่มี note จะไม่ถูกจับคู่
"""
import argparse
import difflib
import glob
import json
import os
import shutil
import sys
from datetime import datetime

import numpy as np
from scipy.optimize import linear_sum_assignment


def norm(s):
    return "".join((s or "").lower().split())


def tsim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def load_json(p):
    return json.load(open(p, encoding="utf-8"))


def load_cards(d):
    docs = [load_json(p) for p in sorted(glob.glob(os.path.join(d, "*.json")))]
    docs = [x for x in docs if "snapshot" in x and "cards" in x]
    docs.sort(key=lambda x: x["snapshot"]["captured_at"])
    return docs


def load_gt(d):
    snaps = [load_json(p) for p in sorted(glob.glob(os.path.join(d, "snapshots", "*.json")))]
    snaps.sort(key=lambda x: x["captured_at"])
    ev = [json.loads(l) for l in open(os.path.join(d, "events.jsonl"), encoding="utf-8") if l.strip()]
    return snaps, ev


def pair(docs, gts):
    """จับคู่ card-list กับสแน็ปช็อตเฉลย: ตามวันที่ถ้าครบ ไม่งั้นตามลำดับ"""
    bydate = {g["captured_at"][:10]: g for g in gts}
    dates = [d["snapshot"]["captured_at"][:10] for d in docs]
    if len(set(dates)) == len(dates) and all(x in bydate for x in dates):
        return [(d, bydate[x]) for d, x in zip(docs, dates)], "ตามวันที่"
    if len(docs) != len(gts):
        sys.exit(f"จำนวนไม่ตรง: card-list {len(docs)} / เฉลย {len(gts)} และวันที่ไม่ตรงกัน (ตรวจ captured_at ของงาน 1)")
    print("WARN: วันที่ไม่ตรงเฉลย จับคู่ตามลำดับเวลาแทน", file=sys.stderr)
    return list(zip(docs, gts)), "ตามลำดับ"


def match_one(doc, gt, w_col, min_sim, w_color=0.3):
    notes = doc["cards"]
    cards = [c for c in gt["cards"] if c.get("on_wall", True) and c.get("visible", True)]
    if not notes or not cards:
        return {n["note_id"]: None for n in notes}, []
    S = np.zeros((len(notes), len(cards)))
    for i, n in enumerate(notes):
        for j, c in enumerate(cards):
            same_color = (n.get("color") or {}).get("name") == c.get("color")
            S[i, j] = ((1 - w_col - w_color) * tsim(n.get("text", ""), c["text"]) + w_col * (n.get("column_id") == c["column_id"])
                       + w_color * same_color)   # OCR ลายมือผิดเยอะ จึงใช้สีช่วย
    r, c_ = linear_sum_assignment(-S)
    res, review = {n["note_id"]: None for n in notes}, []
    for i, j in zip(r, c_):
        n = notes[i]
        srt = np.sort(S[i])[::-1]
        margin = srt[0] - srt[1] if len(srt) > 1 else 1.0
        if S[i, j] < min_sim:
            review.append((n["note_id"], n.get("text"), None, float(S[i, j]), "ต่ำกว่าเกณฑ์ -> None"))
            continue
        res[n["note_id"]] = cards[j]["gt_card_id"]
        if S[i, j] < 0.6 or margin < 0.1 or S[i, j] != srt[0]:
            review.append((n["note_id"], n.get("text"), cards[j]["gt_card_id"] + " " + cards[j]["text"],
                           float(S[i, j]), f"กำกวม margin={margin:.2f}"))
    return res, review


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cards", required=True)
    ap.add_argument("--gt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--variant", default="t1")
    ap.add_argument("--w-col", type=float, default=0.2)  # น้ำหนักคอลัมน์ (ข้อความ = 1 - w_col - w_color)
    ap.add_argument("--w-color", type=float, default=0.3)
    ap.add_argument("--min-sim", type=float, default=0.55)
    ap.add_argument("--check", help="truth_matching.json จริง (ข้อมูลจำลอง) เพื่อวัดว่าเดาถูกกี่ %%")
    ap.add_argument("--override", help="json {snapshot_id: {note_id: gt_card_id|null}} แก้ด้วยมือหลังตรวจ")
    a = ap.parse_args()

    docs = load_cards(a.cards)
    gts, ev = load_gt(a.gt)
    pairs, how = pair(docs, gts)
    print(f"ภาพ {len(docs)} ภาพ จับคู่กับเฉลย{how}")
    ovr = load_json(a.override) if a.override else {}
    truth, reviews, remap = {}, [], {}
    for d, g in pairs:
        sid = d["snapshot"]["snapshot_id"]
        remap[g["snapshot_id"]] = sid
        m, rv = match_one(d, g, a.w_col, a.min_sim, a.w_color)
        m.update(ovr.get(sid, {}))
        truth[sid] = m
        reviews += [(sid,) + x for x in rv]

    vdir = os.path.join(a.out, "variants", a.variant)
    os.makedirs(os.path.join(a.out, "ground_truth", "snapshots"), exist_ok=True)
    os.makedirs(os.path.join(vdir, "card-lists"), exist_ok=True)
    json.dump(truth, open(os.path.join(vdir, "truth_matching.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    prev = None
    sn = []
    for i, (d, g) in enumerate(pairs):
        t = datetime.fromisoformat(d["snapshot"]["captured_at"])
        gap = 0 if prev is None else (t.date() - prev.date()).days
        prev = t
        sn.append(dict(index=i, snapshot_id=d["snapshot"]["snapshot_id"], captured_at=d["snapshot"]["captured_at"],
                       gap_days=gap, condition=g.get("condition", "good")))
        g2 = dict(g, snapshot_id=d["snapshot"]["snapshot_id"])
        json.dump(g2, open(os.path.join(a.out, "ground_truth", "snapshots", g2["snapshot_id"] + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        json.dump(d, open(os.path.join(vdir, "card-lists", g2["snapshot_id"] + ".json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    json.dump(sn, open(os.path.join(a.out, "snapshots.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "ground_truth", "events.jsonl"), "w", encoding="utf-8") as f:
        for e in ev:
            e = dict(e, snapshot_id=remap[e["snapshot_id"]],
                     prev_snapshot_id=remap.get(e.get("prev_snapshot_id")) if e.get("prev_snapshot_id") else None)
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(vdir, "truth_matching_review.txt"), "w", encoding="utf-8") as f:
        for sid, nid, txt, gt, s, why in reviews:
            f.write(f"{sid}\t{nid}\t{txt!r}\t-> {gt}\tsim={s:.2f}\t{why}\n")
    n_notes = sum(len(v) for v in truth.values())
    n_none = sum(x is None for v in truth.values() for x in v.values())
    print(f"note ทั้งหมด {n_notes} ใบ จับคู่ได้ {n_notes - n_none} ไม่ได้ (None) {n_none}   รายการที่ควรตรวจ {len(reviews)} -> {vdir}/truth_matching_review.txt")

    if a.check:
        ref = load_json(a.check)
        tot = ok = 0
        for s, m in ref.items():
            for nid, gt in m.items():
                tot += 1
                ok += truth.get(s, {}).get(nid) == gt
        print(f"[check] ตรงกับเฉลยจริง {ok}/{tot} = {ok / max(1, tot):.3f}")


if __name__ == "__main__":
    main()
