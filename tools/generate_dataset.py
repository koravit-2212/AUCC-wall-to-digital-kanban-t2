#!/usr/bin/env python3
"""
สร้างชุดข้อมูลทดสอบสำหรับงาน 2 (Temporal Sync) ของ Wall-to-Digital Kanban

หลักการสำคัญ
  * ใน card-list (สิ่งที่งาน 2 มองเห็น) ไม่มี card_id ใด ๆ  note_id สุ่มใหม่ทุกภาพ
    และข้อความบน note ไม่มีรหัส ระบบต้องจำ card จากหลักฐาน 4 อย่างเท่านั้น
    ข้อความ OCR / ลายมือ (embedding) / สี / ตำแหน่งและคอลัมน์
  * เฉลย (gt_card_id) อยู่ในโฟลเดอร์ ground_truth/ และ truth_matching.json เท่านั้น
    ใช้ตอนประเมิน ห้ามส่งเข้าตัวจับคู่

ใช้:  python tools/generate_dataset.py --seed 7   (เขียนลง data/synthetic; เปลี่ยน --out ได้)
"""
import argparse
import json
import math
import os
import random
import zlib
from datetime import datetime, timedelta, timezone

import numpy as np

from _paths import DATA

TZ = timezone(timedelta(hours=7))
START = datetime(2026, 11, 2, 9, 0, tzinfo=TZ)
PROJECT, BOARD = "prj01", "board-prj01"

COLUMNS = [("backlog", "Backlog"), ("todo", "To Do"), ("doing", "Doing"),
           ("review", "Review"), ("done", "Done")]
COL_IDX = {c: i for i, (c, _) in enumerate(COLUMNS)}
COL_W = 0.20
NOTE_W, NOTE_H = 0.085, 0.12
ROWS, SUBCOLS = 6, 2           # 1 คอลัมน์วาง note ได้ 12 ใบ (2 แถวย่อย x 6)
N_SLOTS = ROWS * SUBCOLS
Y0, PITCH = 0.03, 0.15

DIM = 128
EMB_MODEL = "sim-note-emb-v0"
COLORS = {"yellow": "#F7DF5E", "pink": "#F4A6C0", "blue": "#8EC5F0", "green": "#A8E0A0",
          "orange": "#F8B26A", "purple": "#C3A6E8", "white": "#F4F4EE"}
COLOR_FLIP = {"yellow": ["orange", "white"], "pink": ["purple", "orange"], "blue": ["purple", "green"],
              "green": ["blue", "yellow"], "white": ["yellow", "other"], "orange": ["yellow", "pink"],
              "purple": ["blue", "pink"]}
AUTHORS = ["member-01", "member-02", "member-03", "member-04"]

# สภาพการถ่ายภาพ
COND = {
    "good":   dict(emb=0.60, cer=1.0, flip=0.01, hex=6,  warp=0.004, jit=0.004, glare=0.0, blur=0.0),
    "dim":    dict(emb=1.00, cer=1.3, flip=0.08, hex=18, warp=0.006, jit=0.006, glare=0.0, blur=0.1),
    "glare":  dict(emb=1.10, cer=1.4, flip=0.10, hex=22, warp=0.008, jit=0.008, glare=0.25, blur=0.0),
    "blurry": dict(emb=1.30, cer=1.8, flip=0.04, hex=10, warp=0.006, jit=0.008, glare=0.0, blur=0.8),
}
SNAP_DAYS = [0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 21, 22, 23]
SNAP_COND = {7: "blurry", 11: "dim", 16: "glare", 21: "dim"}
GHOST_DAYS = {8, 16, 22}       # ภาพที่ตรวจเจอ "สิ่งที่ไม่ใช่ note" (เฉพาะชุดที่มี noise)

VARIANTS = {"cer00": 0.0, "cer05": 0.05, "cer10": 0.10, "cer20": 0.20}

# ---------------------------------------------------------------- scenario
# ("add", key, text, color, column, author) | ("move", key, col) | ("edit", key, text)
# ("remove", key) | ("restore", key, col) | ("rewrite", key)  เขียนใหม่ทั้งใบ ข้อความเดิม
# ("tidy", col) จัดระเบียบคอลัมน์  | ("hide", key) ถูกบังทั้งใบ (เฉพาะภาพนี้)
# ("partial", key) ถูกบังบางส่วน (เฉพาะภาพนี้)
T = {
    0: [("add", "ci", "ทำ CI pipeline", "blue", "backlog", "member-02"),
        ("add", "pay", "เชื่อม payment", "yellow", "backlog", "member-04"),
        ("add", "dash", "ออกแบบ UI dashboard", "yellow", "backlog", "member-01"),
        ("add", "login", "หน้า login", "yellow", "todo", "member-01"),
        ("add", "db", "ออกแบบ DB", "yellow", "todo", "member-03"),
        ("add", "repo", "ตั้ง repo", "blue", "todo", "member-02"),
        ("add", "test1", "ทดสอบ", "green", "todo", "member-03"),
        ("add", "readme", "เขียน README", "blue", "todo", "member-04"),
        ("add", "api", "เขียน API", "yellow", "doing", "member-02"),
        ("add", "bug1", "แก้บั๊ก", "pink", "doing", "member-03"),
        ("add", "libx", "ลองใช้ lib X", "white", "doing", "member-01"),
        ("add", "auth", "รีวิวโค้ด auth", "yellow", "review", "member-04"),
        ("add", "meet", "ประชุม kickoff", "white", "done", "member-01")],
    1: [("move", "repo", "doing")],
    2: [("move", "repo", "done"),
        ("add", "test2", "ทดสอบ", "green", "backlog", "member-04")],          # ข้อความ+สีซ้ำกับ test1
    3: [("move", "db", "doing"), ("remove", "libx"), ("edit", "api", "เขียน API user")],
    4: [("add", "bug2", "แก้บั๊ก", "pink", "todo", "member-01"),                # ซ้ำกับ bug1
        ("move", "login", "doing"), ("hide", "auth")],
    # ---- ไม่ได้ถ่าย 3 วัน
    7: [("move", "api", "review"), ("move", "db", "review"), ("move", "test2", "todo"),
        ("edit", "bug1", "แก้บั๊ก หน้า login"),
        ("add", "bug3", "แก้บั๊ก หน้า register", "pink", "todo", "member-02")],  # ข้อความคล้ายกัน
    8: [("move", "auth", "done"), ("move", "test1", "doing"),                   # test1/test2 ข้อความ+สี+คอลัมน์เดิมซ้ำ
        ("move", "api", "doing")],                                              # ย้ายย้อนกลับ
    9: [("remove", "readme"), ("edit", "dash", "ออกแบบ UI dashboard v2"),
        ("move", "ci", "todo"), ("tidy", "done")],
    10: [("restore", "readme", "todo"), ("rewrite", "db"), ("partial", "dash")],
    11: [("move", "login", "review"), ("move", "bug3", "doing"),
         ("edit", "bug3", "แก้บั๊ก register"),                                  # ย้าย + แก้ในรอบเดียว
         ("hide", "ci")],
    # ---- ไม่ได้ถ่าย 3 วัน กระดานเปลี่ยนมาก
    14: [("move", "api", "review"), ("move", "db", "done"), ("move", "login", "done"),
         ("move", "test1", "review"), ("move", "ci", "doing"), ("move", "pay", "todo"),
         ("add", "demo", "เตรียม demo", "yellow", "backlog", "member-01"),
         ("add", "perf", "ทดสอบ", "blue", "backlog", "member-02"),              # ทดสอบ ใบที่ 3 คนละสี
         ("remove", "bug2"),
         ("edit", "dash", "ออกแบบ UI dashboard v2 (ส่งลูกค้า)")],
    15: [("move", "pay", "doing"), ("move", "bug1", "done"), ("move", "ci", "review")],
    16: [("add", "cust", "ประชุมลูกค้า", "white", "todo", "member-03"),
         ("move", "test2", "doing"), ("partial", "pay")],
    17: [("move", "test1", "done"), ("move", "dash", "todo"),
         ("rewrite", "readme"), ("tidy", "doing")],
    18: [("restore", "bug2", "todo")],                                          # กลับมาหลังหายไป 4 วัน
    # ---- ไม่ได้ถ่าย 3 วัน
    21: [("move", "pay", "review"), ("move", "ci", "done"), ("move", "dash", "doing"),
         ("move", "demo", "todo"), ("move", "test2", "review"),
         ("add", "rel", "deploy production", "blue", "backlog", "member-04"),
         ("edit", "readme", "เขียน README + คู่มือติดตั้ง"), ("remove", "perf"),
         ("tidy", "todo")],
    22: [("move", "pay", "done"), ("move", "dash", "review"), ("hide", "demo")],
    23: [("move", "test2", "done"), ("move", "demo", "doing"), ("move", "dash", "doing"),
         ("add", "hot", "แก้บั๊ก", "pink", "todo", "member-04")],               # แก้บั๊ก ซ้ำกับ bug2 ในคอลัมน์เดียวกัน
}

# ---------------------------------------------------------------- helpers
SUB = {"เ": "แ", "แ": "เ", "ะ": "า", "า": "ะ", "บ": "ป", "ป": "บ", "ด": "ค", "ค": "ด", "ล": "อ", "อ": "ล",
       "ษ": "ส", "ส": "ษ", "ธ": "ย", "ย": "ธ", "ก": "ถ", "ถ": "ก", "พ": "ผ", "ผ": "พ", "ม": "ภ", "ภ": "ม",
       "ง": "จ", "จ": "ง", "ว": "ร", "ร": "ว", "ห": "พ", "ใ": "ไ", "ไ": "ใ", "ั": "ิ", "ิ": "ี",
       "D": "0", "B": "8", "l": "1", "I": "1", "O": "0", "S": "5", "e": "c", "a": "o", "t": "l",
       "i": "l", "b": "h", "u": "v", "r": "n", "n": "h"}
TH_CONS = "กขคงจชซดตทนบปพมยรลวสหอ"


def unit(v):
    return v / np.linalg.norm(v)


def lev(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def cer(ref, hyp):
    return lev(ref, hyp) / max(1, len(ref))


def corrupt(text, p, rng):
    """คืน (text_raw, text_corrected)  raw = ผล OCR ดิบ, corrected = หลังแก้คำ (แก้คืนได้ ~50%)"""
    if p <= 0:
        return text, text
    raw, cor = [], []
    for ch in text:
        if ch == " ":
            raw.append(ch)
            cor.append(ch)
            continue
        r = rng.random()
        if r < p * 0.6:                                   # แทนที่
            if ch in SUB:
                bad = SUB[ch]
            elif "\u0e01" <= ch <= "\u0e5b":
                bad = rng.choice(TH_CONS)
            else:
                bad = rng.choice("abcdefghijklmnopqrstuvwxyz")
            raw.append(bad)
            cor.append(ch if rng.random() < 0.5 else bad)
        elif r < p * 0.8:                                 # ตกหล่น
            cor.append(ch if rng.random() < 0.5 else "")
        elif r < p:                                       # เกิน
            raw.append(ch + ch)
            cor.append(ch + (ch if rng.random() < 0.5 else ""))
        else:
            raw.append(ch)
            cor.append(ch)
    raw_s, cor_s = "".join(raw), "".join(cor)
    return raw_s or text[:1], cor_s or text[:1]


def languages(text):
    langs = []
    if any("\u0e01" <= c <= "\u0e5b" for c in text):
        langs.append("th")
    if any(c.isascii() and c.isalpha() for c in text):
        langs.append("en")
    return langs or ["other"]


def r4(x):
    return round(float(x), 4)


def seed_of(*parts):
    return zlib.crc32("|".join(map(str, parts)).encode()) & 0xFFFFFFFF


def hex_jitter(name, sigma, rng):
    base = COLORS.get(name, "#BBBBBB")
    rgb = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
    shift = rng.gauss(0, sigma * 0.6)
    rgb = [max(0, min(255, int(c + shift + rng.gauss(0, sigma)))) for c in rgb]
    return "#%02X%02X%02X" % tuple(rgb)


def polygon(cx, cy, w, h, deg):
    a = math.radians(deg)
    pts = []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        x, y = sx * w / 2, sy * h / 2
        pts.append([r4(min(1, max(0, cx + x * math.cos(a) - y * math.sin(a)))),
                    r4(min(1, max(0, cy + x * math.sin(a) + y * math.cos(a))))])
    return pts


# ---------------------------------------------------------------- scenario pass
def build_scenario(seed, out):
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    styles = {a: unit(nrng.standard_normal(DIM)) for a in AUTHORS}
    world, order = {}, []

    def free_slot(col):
        used = {c["slot"] for c in world.values() if c["on_wall"] and c["column"] == col}
        free = [s for s in range(N_SLOTS) if s not in used]
        assert free, f"column {col} full"
        return rng.choice(free)

    def relayout(c):
        c["xoff"] = rng.uniform(0.0, 0.004)
        c["yoff"] = rng.uniform(-0.012, 0.012)
        c["rot"] = rng.gauss(0, 3)

    def new_spec():
        return unit(nrng.standard_normal(DIM))

    snaps, prev_truth = [], {}
    os.makedirs(os.path.join(out, "emb"), exist_ok=True)

    for si, day in enumerate(SNAP_DAYS):
        hide, partial, tags_now = set(), set(), {}
        for op in T.get(day, []):
            k = op[0]
            if k == "add":
                _, key, text, color, col, author = op
                c = dict(key=key, gt_id=f"gt-card-{len(world) + 1:03d}", text=text, color=color, column=col,
                         author=author, on_wall=True, spec=new_spec(), slot=free_slot(col), last_col=col)
                relayout(c)
                world[key] = c
                order.append(key)
            elif k == "move":
                c = world[op[1]]
                c["column"], c["last_col"] = op[2], op[2]
                c["slot"] = free_slot(op[2])
                relayout(c)
            elif k == "edit":
                world[op[1]]["text"] = op[2]
            elif k == "remove":
                c = world[op[1]]
                c["on_wall"] = False
            elif k == "restore":
                c = world[op[1]]
                c["on_wall"], c["column"], c["last_col"] = True, op[2], op[2]
                c["slot"] = free_slot(op[2])
                relayout(c)
            elif k == "rewrite":
                c = world[op[1]]
                c["spec"] = new_spec()
                c["slot"] = free_slot(c["column"]) if False else c["slot"]
                relayout(c)
                tags_now[op[1]] = ["rewritten_paper"]
            elif k == "tidy":
                cs = sorted([c for c in world.values() if c["on_wall"] and c["column"] == op[1]],
                            key=lambda c: c["slot"])
                for i, c in enumerate(cs):
                    c["slot"] = i
                    c["yoff"] = rng.uniform(-0.012, 0.012)
            elif k == "hide":
                hide.add(op[1])
            elif k == "partial":
                partial.add(op[1])

        cond_name = SNAP_COND.get(day, "good")
        cp = COND[cond_name]
        gap = day - SNAP_DAYS[si - 1] if si else 0
        cap = (START + timedelta(days=day, minutes=rng.randint(0, 40)))
        snap_id = f"snap-{cap.date().isoformat()}-{PROJECT}"
        srng = random.Random(seed_of(seed, "scn", si))
        snrng = np.random.default_rng(seed_of(seed, "emb", si))
        warp = (srng.gauss(0, cp["warp"]), srng.gauss(0, cp["warp"]))

        visible = [c for c in world.values() if c["on_wall"] and c["key"] not in hide]
        ghost = day in GHOST_DAYS
        ids = list(range(1, len(visible) + (1 if ghost else 0) + 1))
        srng.shuffle(ids)
        notes, ghost_note = [], None
        for c, nid in zip(visible, ids):
            ci = COL_IDX[c["column"]]
            row, sub = c["slot"] % ROWS, c["slot"] // ROWS
            x = ci * COL_W + 0.005 + sub * 0.095 + c["xoff"] + warp[0] + srng.gauss(0, cp["jit"])
            y = Y0 + row * PITCH + c["yoff"] + warp[1] + srng.gauss(0, cp["jit"])
            x = min(max(x, 0.0), 1 - NOTE_W)
            y = min(max(y, 0.0), 1 - NOTE_H)
            deg = c["rot"] + srng.gauss(0, 1.5)
            cname = c["color"]
            if srng.random() < cp["flip"]:
                cname = srng.choice(COLOR_FLIP[cname])
            hexv = hex_jitter(cname if cname in COLORS else "white", cp["hex"], srng)
            flags, text_vis = [], c["text"]
            det = srng.uniform(0.92, 0.99)
            if c["key"] in partial:
                text_vis = c["text"][:max(2, int(len(c["text"]) * 0.55))]
                flags.append("occluded")
                det = srng.uniform(0.70, 0.85)
            if srng.random() < cp["blur"]:
                flags.append("blurry")
                det -= 0.06
            if srng.random() < cp["glare"]:
                flags.append("glare")
            if srng.random() < 0.03:
                flags.append("overlapping")
            emb = unit(0.85 * styles[c["author"]] + 0.53 * c["spec"])
            emb = unit(emb + cp["emb"] * snrng.standard_normal(DIM) / math.sqrt(DIM)).astype(np.float32)
            nid_s = f"n-{nid:03d}"
            d = os.path.join(out, "emb", snap_id)
            os.makedirs(d, exist_ok=True)
            np.save(os.path.join(d, f"{nid_s}.npy"), emb)
            notes.append(dict(note_id=nid_s, gt_id=c["gt_id"], key=c["key"], x=x, y=y, deg=deg,
                              color=cname, hex=hexv, flags=flags, det=det, text_true=c["text"],
                              text_vis=text_vis, partial=c["key"] in partial))
        if ghost:
            nid_s = f"n-{ids[-1]:03d}"
            gx, gy = srng.uniform(0.0, 0.9), srng.uniform(0.0, 0.85)
            emb = unit(snrng.standard_normal(DIM)).astype(np.float32)
            d = os.path.join(out, "emb", snap_id)
            os.makedirs(d, exist_ok=True)
            np.save(os.path.join(d, f"{nid_s}.npy"), emb)
            ghost_note = dict(note_id=nid_s, gt_id=None, key=None, x=gx, y=gy, deg=srng.uniform(-8, 8),
                              color="other", hex=hex_jitter("white", 25, srng), flags=["outside_columns"],
                              det=srng.uniform(0.35, 0.5), text_true="", text_vis="", partial=False)
            notes.append(ghost_note)
        notes.sort(key=lambda n: n["note_id"])

        # ---- truth state + events
        state = {}
        for c in world.values():
            state[c["gt_id"]] = dict(gt_card_id=c["gt_id"], label=c["key"], on_wall=c["on_wall"],
                                     visible=c["on_wall"] and c["key"] not in hide,
                                     column_id=c["column"] if c["on_wall"] else None,
                                     last_column_id=c["last_col"], text=c["text"], color=c["color"],
                                     author=c["author"])
        texts = {}
        for s in state.values():
            if s["on_wall"]:
                texts.setdefault(s["text"], []).append(s["gt_card_id"])
        for gid, s in state.items():
            t = []
            if s["on_wall"] and len(texts[s["text"]]) > 1:
                t.append("duplicate_text")
                same_color = [g for g in texts[s["text"]] if g != gid and state[g]["color"] == s["color"]]
                if same_color:
                    t.append("same_text_same_color")
            if s["on_wall"] and not s["visible"]:
                t.append("hidden_occluded")
            key = next(k for k, c in world.items() if c["gt_id"] == gid)
            if key in partial:
                t.append("partial_occluded")
            t += tags_now.get(key, [])
            s["tags"] = t
        events = []
        for gid, s in state.items():
            p = prev_truth.get(gid)
            base = dict(snapshot_id=snap_id,
                        prev_snapshot_id=snaps[-1]["snapshot_id"] if snaps else None,
                        occurred_at=cap.isoformat(), gt_card_id=gid, label=s["label"], gap_days=gap)
            tg = ["gap"] if gap > 1 else []
            if s["on_wall"] and (p is None):
                events.append(dict(base, type="NEW", from_column_id=None, to_column_id=s["column_id"],
                                   text_before=None, text_after=s["text"],
                                   tags=tg + [x for x in s["tags"] if x == "duplicate_text"]))
            elif p is not None:
                if p["on_wall"] and not s["on_wall"]:
                    events.append(dict(base, type="REMOVED", from_column_id=p["column_id"], to_column_id=None,
                                       text_before=p["text"], text_after=None, tags=tg))
                elif (not p["on_wall"]) and s["on_wall"]:
                    events.append(dict(base, type="RESTORED", from_column_id=None, to_column_id=s["column_id"],
                                       text_before=None, text_after=s["text"], tags=tg + ["restored"]))
                elif p["on_wall"] and s["on_wall"]:
                    moved = p["column_id"] != s["column_id"]
                    edited = p["text"] != s["text"]
                    if moved:
                        d = COL_IDX[s["column_id"]] - COL_IDX[p["column_id"]]
                        mt = list(tg)
                        if d < 0:
                            mt.append("backward_move")
                        if abs(d) >= 2:
                            mt.append("multi_column_move")
                        if edited:
                            mt.append("move_and_edit")
                        mt += [x for x in s["tags"] if x in ("duplicate_text", "same_text_same_color")]
                        events.append(dict(base, type="MOVED", from_column_id=p["column_id"],
                                           to_column_id=s["column_id"], text_before=p["text"],
                                           text_after=s["text"], tags=mt))
                    if edited:
                        events.append(dict(base, type="EDITED", from_column_id=s["column_id"],
                                           to_column_id=s["column_id"], text_before=p["text"],
                                           text_after=s["text"], tags=tg + (["move_and_edit"] if moved else [])))
        prev_truth = {g: dict(s) for g, s in state.items()}
        snaps.append(dict(index=si, day=day, snapshot_id=snap_id, captured_at=cap.isoformat(),
                          gap_days=gap, condition=cond_name, uploaded_by=srng.choice(AUTHORS),
                          notes=notes, state=state, events=events))
    return snaps


# ---------------------------------------------------------------- variant pass
def write_variant(name, cer_level, snaps, seed, root):
    vdir = os.path.join(root, "variants", name)
    os.makedirs(os.path.join(vdir, "card-lists"), exist_ok=True)
    truth_matching, stats = {}, []
    for sn in snaps:
        rng = random.Random(seed_of(seed, name, sn["index"]))
        cp = COND[sn["condition"]]
        cards, tm = [], {}
        for n in sn["notes"]:
            if n["gt_id"] is None and cer_level == 0:
                continue                                  # ชุด "คน label" ไม่มี ghost
            tm[n["note_id"]] = n["gt_id"]
            x, y, w, h = n["x"], n["y"], NOTE_W, NOTE_H
            col_conf = 0.99
            if n["gt_id"] is None:
                col_id, col_conf = None, 0.0
                text_raw = text = rng.choice(["-", "x", "~", "ll", "1"])
                tconf = rng.uniform(0.15, 0.4)
            else:
                cx = x + w / 2
                col_id = COLUMNS[min(4, int(cx / COL_W))][0]
                if cer_level > 0 and rng.random() < 0.03 * cp["cer"]:   # งาน 1 ใส่คอลัมน์ผิดบ้าง
                    ci = COL_IDX[col_id]
                    cand = [j for j in (ci - 1, ci + 1) if 0 <= j < 5]
                    j = rng.choice(cand)
                    edge = (j + (1 if j < ci else 0)) * COL_W
                    x = edge + (0.01 if j > ci else -0.01) - w / 2
                    x = min(max(x, 0.0), 1 - w)
                    col_id, col_conf = COLUMNS[j][0], rng.uniform(0.45, 0.65)
                p = cer_level * cp["cer"] * rng.lognormvariate(0, 0.35)
                tv = n["text_vis"]
                text_raw, text = corrupt(tv, p, rng)
                real = cer(tv, text_raw)
                tconf = max(0.2, min(0.99, 1 - 2.2 * real - rng.uniform(0, 0.05)))
                if n["partial"]:
                    tconf = min(tconf, rng.uniform(0.4, 0.6))
                stats.append((real, cer(tv, text)))
            card = {
                "note_id": n["note_id"],
                "bbox": [r4(x), r4(y), r4(w), r4(h)],
                "polygon": polygon(x + w / 2, y + h / 2, w, h, n["deg"]),
                "rotation_deg": r4(n["deg"]),
                "color": {"name": n["color"], "hex": n["hex"]},
                "column_id": col_id,
                "column_confidence": r4(col_conf),
                "text": text,
                "text_raw": text_raw,
                "text_confidence": r4(tconf),
                "lines": [{"text": text, "confidence": r4(tconf)}],
                "languages": languages(text),
                "detection_confidence": r4(max(0.05, min(0.999, n["det"]))),
                "crop_uri": f"crops/{sn['snapshot_id']}/{n['note_id']}.png",
                "embedding": {"model": EMB_MODEL, "dim": DIM,
                              "uri": f"emb/{sn['snapshot_id']}/{n['note_id']}.npy"},
                "flags": n["flags"],
            }
            cards.append(card)
        doc = {
            "schema_version": "1.0",
            "snapshot": {
                "snapshot_id": sn["snapshot_id"], "project_id": PROJECT, "board_id": BOARD,
                "captured_at": sn["captured_at"], "uploaded_by": sn["uploaded_by"],
                "image": {"uri": f"raw/{PROJECT}/{sn['captured_at'][:10]}.jpg", "width": 4032, "height": 3024},
                "rectified_image": {"uri": f"rect/{PROJECT}/{sn['captured_at'][:10]}.jpg",
                                    "width": 3000, "height": 2000},
                "models": {"segmentation": "sim", "ocr": f"sim-ocr-{name}", "embedding": EMB_MODEL},
            },
            "columns": [{"column_id": c, "name": nm, "order": i,
                         "bbox": [r4(i * COL_W), 0.0, r4(COL_W), 1.0], "confidence": 0.98}
                        for i, (c, nm) in enumerate(COLUMNS)],
            "cards": cards,
        }
        with open(os.path.join(vdir, "card-lists", sn["snapshot_id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
        truth_matching[sn["snapshot_id"]] = tm
    with open(os.path.join(vdir, "truth_matching.json"), "w", encoding="utf-8") as f:
        json.dump(truth_matching, f, ensure_ascii=False, indent=1)
    if stats:
        raw = sum(s[0] for s in stats) / len(stats)
        cor = sum(s[1] for s in stats) / len(stats)
    else:
        raw = cor = 0.0
    return dict(variant=name, target_cer=cer_level, measured_cer_raw=round(raw, 4),
                measured_cer_corrected=round(cor, 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DATA)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    root = os.path.abspath(a.out)
    snaps = build_scenario(a.seed, root)

    gt = os.path.join(root, "ground_truth")
    os.makedirs(os.path.join(gt, "snapshots"), exist_ok=True)
    index = [dict(index=s["index"], snapshot_id=s["snapshot_id"], captured_at=s["captured_at"],
                  gap_days=s["gap_days"], condition=s["condition"]) for s in snaps]
    json.dump(index, open(os.path.join(root, "snapshots.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    with open(os.path.join(gt, "events.jsonl"), "w", encoding="utf-8") as f:
        for s in snaps:
            for e in s["events"]:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    for s in snaps:
        doc = dict(snapshot_id=s["snapshot_id"], captured_at=s["captured_at"], gap_days=s["gap_days"],
                   condition=s["condition"], cards=list(s["state"].values()))
        with open(os.path.join(gt, "snapshots", s["snapshot_id"] + ".json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
    report = [write_variant(n, c, snaps, a.seed, root) for n, c in VARIANTS.items()]
    json.dump(report, open(os.path.join(root, "variants", "noise_report.json"), "w"), indent=1)
    n_ev = sum(len(s["events"]) for s in snaps)
    print("snapshots:", len(snaps), " truth events:", n_ev)
    for r in report:
        print(r)


if __name__ == "__main__":
    main()
