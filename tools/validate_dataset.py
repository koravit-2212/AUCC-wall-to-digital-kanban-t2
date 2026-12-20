#!/usr/bin/env python3
"""
validate_dataset.py  ตรวจ card-list ก่อนส่งเข้าตัวจับคู่

  python tools/validate_dataset.py                       ตรวจชุดข้อมูลจำลอง (data/synthetic/variants/cer*/card-lists)
  python tools/validate_dataset.py D:\\track1_output      ตรวจโฟลเดอร์ card-list จากงาน 1
  python tools/validate_dataset.py D:\\track1_output --root D:\\track1_root   (ถ้า embedding.uri ต่อจากโฟลเดอร์อื่น)

ERROR   = ผิดสัญญา schema / ข้อมูลขัดแย้งกันเอง  ต้องแก้ก่อนใช้ (โปรแกรมคืนค่า 1)
WARNING = ผิดปกติแต่อาจเป็นเรื่องจริง  ควรดู (ไม่ทำให้โปรแกรมคืนค่า 1)
โหมดชุดจำลอง: card_id / ข้อความที่ดูเหมือนรหัส ถือเป็น ERROR (กฎ "ไม่มี ID บน note")
โหมดข้อมูลงาน 1: เป็นแค่ WARNING เพราะข้อความจริงอาจมีคำว่า ID หรือ #123 ได้
"""
import argparse
import glob
import json
import os
import re
import sys

import numpy as np
from jsonschema import Draft202012Validator

from _paths import DATA, SCHEMAS  # noqa: E402

FORBIDDEN_KEYS = {"card_id", "gt_card_id", "gt_id", "id", "track_id", "label"}
LEAK = re.compile(r"(card[-_ ]?\d|gt[-_]|\bid\b|#\d{2,})", re.I)


def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in FORBIDDEN_KEYS:
                yield f"{path}/{k}"
            yield from walk(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, f"{path}[{i}]")


def check_dir(card_dir, root, strict_ids, label=""):
    schema = json.load(open(os.path.join(SCHEMAS, "card-list.schema.json"), encoding="utf-8"))
    val = Draft202012Validator(schema)
    errs, warns, docs = [], [], []
    files = sorted(glob.glob(os.path.join(card_dir, "*.json")))
    if not files:
        errs.append(f"{card_dir}: ไม่พบไฟล์ .json")
    seen, dims, n_cards = {}, {}, 0
    for f in files:
        name = f"{label}{os.path.basename(f)}"
        try:
            d = json.load(open(f, encoding="utf-8"))
        except Exception as ex:
            errs.append(f"{name}: อ่าน JSON ไม่ได้ ({type(ex).__name__}: {str(ex)[:60]})")
            continue
        for e in list(val.iter_errors(d))[:5]:
            errs.append(f"{name}: schema: {e.message[:110]}")
        if not isinstance(d, dict) or not isinstance(d.get("cards"), list) or not isinstance(d.get("snapshot"), dict):
            continue
        sid = d["snapshot"].get("snapshot_id")
        if sid in seen:
            errs.append(f"{name}: snapshot_id '{sid}' ซ้ำกับ {seen[sid]}")
        seen[sid] = name
        cols = {c.get("column_id") for c in d.get("columns", []) if isinstance(c, dict)}
        cards = d["cards"]
        n_cards += len(cards)
        ids = [c.get("note_id") for c in cards if isinstance(c, dict)]
        if len(ids) != len(set(ids)):
            errs.append(f"{name}: note_id ซ้ำในภาพเดียวกัน")
        for path in walk(d):
            (errs if strict_ids else warns).append(f"{name}: มีคีย์ที่ดูเหมือน ID ({path})")
            break
        nulls = texts_empty = 0
        for c in cards:
            if not isinstance(c, dict):
                continue
            t = c.get("text") if isinstance(c.get("text"), str) else ""
            if LEAK.search(t):
                (errs if strict_ids else warns).append(f"{name}: ข้อความดูเหมือนรหัส {t!r} (note {c.get('note_id')})")
            texts_empty += not t.strip()
            cid = c.get("column_id")
            if cid is None:
                nulls += 1
            elif cols and cid not in cols:
                errs.append(f"{name}: note {c.get('note_id')} column_id '{cid}' ไม่อยู่ในรายการ columns ของภาพนี้")
            emb = c.get("embedding") if isinstance(c.get("embedding"), dict) else None
            if emb and emb.get("uri"):
                p = os.path.join(root, emb["uri"])
                if not os.path.exists(p):
                    errs.append(f"{name}: ไม่พบไฟล์ embedding {emb['uri']}")
                else:
                    try:
                        size = np.load(p).size
                        if emb.get("dim") is not None and size != emb["dim"]:
                            errs.append(f"{name}: embedding {emb['uri']} ยาว {size} แต่ประกาศ dim={emb['dim']}")
                        dims.setdefault(size, name)
                    except Exception as ex:
                        errs.append(f"{name}: เปิด embedding {emb['uri']} ไม่ได้ ({type(ex).__name__})")
        if cards and nulls / len(cards) > 0.10:
            warns.append(f"{name}: column_id เป็น null {nulls}/{len(cards)} ใบ")
        if cards and texts_empty / len(cards) > 0.30:
            warns.append(f"{name}: ข้อความว่าง {texts_empty}/{len(cards)} ใบ")
        if not cards:
            warns.append(f"{name}: ไม่มี card เลยในภาพนี้")
        docs.append((name, d))
    if len(dims) > 1:
        errs.append(f"{label}embedding มีหลายมิติปนกัน: {sorted(dims)} (ควรมิติเดียวทั้งชุด)")
    # ลำดับเวลา และจำนวน card ที่กระโดดผิดปกติ
    try:
        by_time = sorted(docs, key=lambda x: x[1]["snapshot"]["captured_at"])
        if [n for n, _ in by_time] != [n for n, _ in docs]:
            warns.append(f"{label}ลำดับชื่อไฟล์ไม่ตรงกับลำดับ captured_at (ตัวจับคู่จะเรียงตามเวลาถ่ายเอง)")
        for (pn, pd), (cn, cd) in zip(by_time, by_time[1:]):
            a, b = len(pd["cards"]), len(cd["cards"])
            if a >= 4 and (b > 2 * a or b < a / 2):
                warns.append(f"{cn}: จำนวน card กระโดดจาก {a} เป็น {b} เทียบกับภาพก่อน ({pn})")
    except Exception:
        pass
    return len(files), n_cards, errs, warns


def main():
    ap = argparse.ArgumentParser(description="ตรวจ card-list ก่อนส่งเข้าตัวจับคู่")
    ap.add_argument("dir", nargs="?", default=DATA, help="โฟลเดอร์ชุดข้อมูลจำลอง หรือโฟลเดอร์ card-list ของงาน 1")
    ap.add_argument("--root", help="โฟลเดอร์ที่ใช้ต่อกับ embedding.uri (ค่าเริ่มต้น: dir)")
    a = ap.parse_args()
    d = os.path.abspath(a.dir)
    root = os.path.abspath(a.root) if a.root else d
    targets = []                                  # (โฟลเดอร์ card-list, root, strict, ป้ายชื่อ)
    if os.path.isdir(os.path.join(d, "variants")):
        for v in sorted(glob.glob(os.path.join(d, "variants", "cer*"))):
            targets.append((os.path.join(v, "card-lists"), root, True, os.path.basename(v) + "/"))
        mode = "ชุดข้อมูลจำลอง"
    elif os.path.isdir(os.path.join(d, "card-lists")):
        targets.append((os.path.join(d, "card-lists"), root, False, ""))
        mode = "ข้อมูลงาน 1"
    else:
        targets.append((d, root, False, ""))
        mode = "ข้อมูลงาน 1"
    tf = tc = 0
    errs, warns = [], []
    for cd, r, strict, lab in targets:
        nf, nc, e, w = check_dir(cd, r, strict, lab)
        tf, tc = tf + nf, tc + nc
        errs += e
        warns += w
    print(f"โหมด: {mode}   ตรวจ {tf} ไฟล์, {tc} cards   ERROR {len(errs)}   WARNING {len(warns)}")
    for m in errs[:30]:
        print("  ERROR  ", m)
    for m in warns[:30]:
        print("  WARNING", m)
    if len(errs) > 30 or len(warns) > 30:
        print("  ... (แสดงอย่างละ 30 รายการแรก)")
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
