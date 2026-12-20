"""ความจำเสริมของงาน 2 (แคช ไม่ใช่แหล่งความจริง): เก็บสิ่งที่สถานะของงาน 3 ไม่มี

ต่อ card: ข้อความที่อ่านได้หลายครั้ง (readings), ลายมือหลายภาพ (gallery), text_conf, col_unsure, pending
พร้อม fingerprint = สถานะ card ที่คาดว่างาน 3 จะถือหลังรับผล ถ้ารอบถัดไปไม่ตรง (คนแก้ในงาน 3, ส่งไม่สำเร็จ ฯลฯ)
ความจำของ card นั้นถูกทิ้งและใช้ข้อมูลจากงาน 3 อย่างเดียว  ไฟล์หาย/เสีย = เริ่มจากสถานะงาน 3 อย่างเดียว ไม่ผิดพลาด
"""
import json
import os

import numpy as np

VERSION = 1


def new_memory(board_id):
    return {"version": VERSION, "board_id": board_id, "cards": {}}


def load_memory(path, board_id, warn=None):
    warn = warn or (lambda m: None)
    if not path or not os.path.exists(path):
        return new_memory(board_id)
    try:
        m = json.load(open(path, encoding="utf-8"))
        assert m.get("version") == VERSION and m.get("board_id") == board_id and isinstance(m.get("cards"), dict)
        return m
    except Exception as ex:
        warn(f"ไฟล์ความจำใช้ไม่ได้ ({type(ex).__name__}) -> เริ่มจากสถานะงาน 3 อย่างเดียว")
        return new_memory(board_id)


def save_memory(path, memory):
    """เขียนทีเดียวทั้งไฟล์ (เขียนไฟล์ชั่วคราวแล้วค่อยเปลี่ยนชื่อ กันไฟล์ครึ่งเดียว)"""
    if not path:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    json.dump(memory, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
    os.replace(tmp, path)


def pack_track(tr, fp):
    return {"fp": fp, "text": tr["text"], "text_conf": tr["text_conf"],
            "readings": [[t, c] for t, c in tr["readings"]],
            "gallery": [np.asarray(g).round(6).tolist() for g in tr["gallery"]],
            "col_unsure": bool(tr.get("col_unsure")), "pending": tr.get("pending")}


def unpack_into(tr, entry):
    tr["text"], tr["text_conf"] = entry["text"], entry["text_conf"]
    tr["readings"] = [(t, c) for t, c in entry["readings"]]
    tr["gallery"] = [np.asarray(g, dtype=float) for g in entry["gallery"]]
    tr["col_unsure"] = entry["col_unsure"]
    tr["pending"] = entry.get("pending")
