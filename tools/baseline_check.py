#!/usr/bin/env python3
"""
ตรวจว่าชุดข้อมูลยากพอและหลักฐานแต่ละอย่างมีจุดอ่อนจริง (ไม่ใช่ตัวจับคู่ของงานจริง)
จับคู่ note ระหว่างภาพติดกัน 2 ภาพด้วย Hungarian แล้วเทียบกับเฉลย
ใช้:  python tools/baseline_check.py [cer00|cer05|cer10|cer20]
"""
import glob, json, os, sys
import numpy as np
from scipy.optimize import linear_sum_assignment

from _paths import DATA as root
variant = sys.argv[1] if len(sys.argv) > 1 else "cer10"
vdir = os.path.join(root, "variants", variant)
truth = json.load(open(os.path.join(vdir, "truth_matching.json"), encoding="utf-8"))
lists = {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf-8"))
         for f in glob.glob(os.path.join(vdir, "card-lists", "*.json"))}
order = [s["snapshot_id"] for s in json.load(open(os.path.join(root, "snapshots.json")))]

def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j-1] + 1, prev[j-1] + (ca != cb)))
        prev = cur
    return prev[-1]

def emb(c): return np.load(os.path.join(root, c["embedding"]["uri"]))
def ctr(c): b = c["bbox"]; return np.array([b[0] + b[2] / 2, b[1] + b[3] / 2])
def hexv(c):
    h = c["color"].get("hex", "#888888"); return np.array([int(h[i:i+2], 16) for i in (1, 3, 5)])

def sims(a, b):
    t = 1 - lev(a["text"], b["text"]) / max(1, len(a["text"]), len(b["text"]))
    v = max(0.0, float(emb(a) @ emb(b)))
    col = 0.7 * (a["color"]["name"] == b["color"]["name"]) + 0.3 * max(0, 1 - np.linalg.norm(hexv(a) - hexv(b)) / 120)
    p = float(np.exp(-np.linalg.norm(ctr(a) - ctr(b)) / 0.06))
    return dict(text=t, visual=v, color=col, pos=p)

W = {"combined": dict(text=.35, visual=.30, color=.10, pos=.25)}
for k in ("text", "visual", "color", "pos"): W[k + " only"] = {k: 1.0}
W["no position"] = dict(text=.45, visual=.40, color=.15)
W["no visual"] = dict(text=.50, color=.15, pos=.35)
W["no text"] = dict(visual=.50, color=.15, pos=.35)

res = {k: [0, 0, 0, 0, 0] for k in W}   # tp, fp, fn, moved_tp, moved_total
for a, b in zip(order, order[1:]):
    A, B = lists[a]["cards"], lists[b]["cards"]
    ta, tb = truth[a], truth[b]
    S = [[sims(x, y) for y in B] for x in A]
    true = {(i, j) for i, x in enumerate(A) for j, y in enumerate(B)
            if ta[x["note_id"]] and ta[x["note_id"]] == tb[y["note_id"]]}
    moved = {(i, j) for i, j in true if A[i]["column_id"] != B[j]["column_id"]}
    for name, w in W.items():
        M = np.array([[sum(w[k] * s[k] for k in w) for s in row] for row in S])
        r, c = linear_sum_assignment(-M)
        pred = {(i, j) for i, j in zip(r, c) if M[i, j] >= 0.5 * sum(w.values())}
        R = res[name]
        R[0] += len(pred & true); R[1] += len(pred - true); R[2] += len(true - pred)
        R[3] += len(pred & moved); R[4] += len(moved)

print(f"variant {variant}: จับคู่ note ระหว่างภาพติดกัน (precision / recall / F1 / recall เฉพาะ card ที่ถูกย้ายคอลัมน์)")
for name, (tp, fp, fn, mt, mtot) in res.items():
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn); f1 = 2 * p * r / max(1e-9, p + r)
    print(f"  {name:14s}  P={p:.2f}  R={r:.2f}  F1={f1:.2f}  moved-recall={mt}/{mtot}")
