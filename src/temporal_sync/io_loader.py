"""อ่าน card-list จากงาน 1 และทำความสะอาด: ข้ามไฟล์/card ที่ใช้ไม่ได้พร้อมเตือน ไม่ล้มทั้งชุด"""
import glob
import json
import math
import os
import re
import sys
from datetime import datetime, timezone


def num(x, default):
    """ตัวเลขที่ใช้ได้ (ไม่ใช่ bool/NaN/inf) ไม่งั้นใช้ค่า default"""
    if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
        return float(x)
    return default


def parse_dt(s):
    d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean_card(c):
    """ทำให้ card รูปแบบแปลก ๆ ใช้ได้ (เติมค่า default) หรือคืน None ถ้าใช้ไม่ได้เลย (ไม่มี note_id / bbox)"""
    if not isinstance(c, dict) or not c.get("note_id"):
        return None
    b = c.get("bbox")
    if not (isinstance(b, (list, tuple)) and len(b) == 4 and all(num(x, None) is not None for x in b)):
        return None
    c = dict(c)
    c["note_id"] = str(c["note_id"])
    c["text"] = c["text"] if isinstance(c.get("text"), str) else ""
    c["text_confidence"] = num(c.get("text_confidence"), 0.5)
    c["detection_confidence"] = num(c.get("detection_confidence"), 0.9)
    col = c.get("color") if isinstance(c.get("color"), dict) else {}
    c["color"] = {"name": col.get("name") if isinstance(col.get("name"), str) and col.get("name") else "other",
                  "hex": col.get("hex") if isinstance(col.get("hex"), str) and HEX.match(col["hex"]) else None}
    c["flags"] = [f for f in c["flags"] if isinstance(f, str)] if isinstance(c.get("flags"), list) else []
    cid = c.get("column_id")
    c["column_id"] = cid if isinstance(cid, str) and cid else None
    c["column_confidence"] = num(c.get("column_confidence"), 1.0 if c["column_id"] else 0.0)
    return c


def _parse_head(d):
    """ดึงส่วนหัวของ card-list 1 ภาพ (raise ถ้าใช้ไม่ได้): snapshot, snapshot_id, เวลาถ่าย, รายการ card"""
    snap = dict(d["snapshot"])
    sid = str(snap["snapshot_id"])
    dt = parse_dt(snap["captured_at"])
    cards = d["cards"]
    assert isinstance(cards, list)
    return snap, sid, dt, cards


def _finish_doc(d, snap, sid, dt, cards, name, warn):
    """ทำความสะอาด card-list 1 ภาพ: เติมค่าเริ่มต้น, ตัด card ที่ใช้ไม่ได้ (เตือน), ใส่เวลาถ่ายที่แปลงแล้วเป็น _dt"""
    snap["snapshot_id"] = sid
    snap.setdefault("project_id", "unknown")
    snap.setdefault("board_id", "unknown")
    good = [c for c in map(clean_card, cards) if c]
    if not good:
        warn(f"{name}: ไม่มี note ที่ใช้ได้เลย (card ทุกใบจะถูกนับว่าหายไปในภาพนี้)")
    if len(good) < len(cards):
        warn(f"{name}: ข้าม card {len(cards) - len(good)} ใบที่ไม่มี note_id หรือ bbox ที่ใช้ได้")
    d = dict(d)
    d["snapshot"], d["cards"], d["_dt"] = snap, good, dt
    return d


def load_doc(source, warn=None):
    """อ่าน card-list ของ "ภาพเดียว" (path ของไฟล์ .json หรือ dict ที่โหลดแล้ว) แล้วทำความสะอาดแบบเดียวกับ load_docs
    ใช้ส่งเป็น doc ให้ daily.process_snapshot  ถ้าใช้ไม่ได้เลย (ไม่มี snapshot/cards ฯลฯ) จะ raise ValueError"""
    warn = warn or (lambda m: print("WARN:", m, file=sys.stderr))
    name = os.path.basename(source) if isinstance(source, (str, os.PathLike)) else "card-list"
    try:
        d = json.load(open(source, encoding="utf-8")) if isinstance(source, (str, os.PathLike)) else source
        snap, sid, dt, cards = _parse_head(d)
    except Exception as ex:
        raise ValueError(f"card-list ใช้ไม่ได้ [{name}] ({type(ex).__name__}: {str(ex)[:80]})") from ex
    return _finish_doc(d, snap, sid, dt, cards, name, warn)


def load_docs(cards_dir, warn=None):
    """อ่าน card-list ทุกไฟล์ในโฟลเดอร์ ข้ามไฟล์ที่ใช้ไม่ได้พร้อมเตือน เรียงตามเวลาถ่าย"""
    warn = warn or (lambda m: print("WARN:", m, file=sys.stderr))
    docs, seen = [], {}
    for f in sorted(glob.glob(os.path.join(cards_dir, "*.json"))):
        name = os.path.basename(f)
        try:
            d = json.load(open(f, encoding="utf-8"))
            snap, sid, dt, cards = _parse_head(d)
        except Exception as ex:
            warn(f"{name}: ข้ามไฟล์นี้ ({type(ex).__name__}: {str(ex)[:80]})")
            continue
        if sid in seen:
            warn(f"{name}: snapshot_id '{sid}' ซ้ำกับ {seen[sid]} -> ข้ามไฟล์นี้")
            continue
        seen[sid] = name
        docs.append(_finish_doc(d, snap, sid, dt, cards, name, warn))
    return sorted(docs, key=lambda d: d["_dt"])
