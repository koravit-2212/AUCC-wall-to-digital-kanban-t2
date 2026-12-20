"""ตัววัดความเหมือนทีละหลักฐาน: ข้อความ / ลายมือ (embedding) / สี / ตำแหน่ง และตัวช่วยเปรียบเทียบข้อความ"""
import numpy as np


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


def word_edit(old, new, tol=0.34):
    """True ถ้า 2 ข้อความต่างกันด้วยการเพิ่ม/ลบ 'ทั้งคำ' และคำที่เหลือยังตรงกัน
    (ยอมให้ OCR ผิดเล็กน้อยภายในแต่ละคำ tol = สัดส่วน edit distance ต่อคำ)
    เช่น "เขียน API" -> "เขียน API user", "แก้บั๊ก หน้า register" -> "แก้บั๊ก register" """
    ot, nt = old.split(), new.split()
    if len(ot) == len(nt) or not ot or not nt:
        return False
    short, long_ = (ot, nt) if len(ot) < len(nt) else (nt, ot)
    j = 0
    for tok in short:
        while j < len(long_) and lev(tok, long_[j]) / max(len(tok), len(long_[j]), 1) > tol:
            j += 1
        if j == len(long_):
            return False
        j += 1
    return True


def text_sim(a, b, occluded):
    t = 1 - lev(a, b) / max(len(a), len(b), 1)
    if occluded:                                   # ถูกบัง อ่านได้แค่ต้นประโยค
        t = max(t, 1 - lev(a, b[:max(len(a), 1)]) / max(len(a), 1))
    return t


def hex_rgb(h):
    h = h or "#888888"
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)


def center(card):
    b = card["bbox"]
    return np.array([b[0] + b[2] / 2, b[1] + b[3] / 2])


def clip01(x):
    return float(min(1.0, max(0.0, x)))


def compute_cues(note, emb, tr, p):
    """ความเหมือนของ note กับ card ที่จำไว้ ทีละหลักฐาน (0-1) คืน None ถ้าหลักฐานนั้นไม่มีข้อมูล"""
    occ = "occluded" in note.get("flags", [])
    refs = [r for r, _ in tr["readings"]] if p["hist"] else [tr["text"]]
    t = max(text_sim(note["text"], r, occ) for r in refs) if note["text"].strip() else None   # อ่านไม่ได้เลย -> ข้ามหลักฐานข้อความ
    v = max(0.0, max(float(emb @ g) for g in tr["gallery"])) if emb is not None and tr["gallery"] else None
    c = 0.7 * (note["color"]["name"] == tr["color"]) + 0.3 * max(
        0.0, 1 - np.linalg.norm(hex_rgb(note["color"].get("hex")) - tr["rgb"]) / 120)
    pos = float(np.exp(-np.linalg.norm(center(note) - tr["center"]) / 0.06))
    return dict(text=t, visual=v, color=c, position=pos)


def combine_score(cu, gap_days, note, p):
    """รวมคะแนนหลักฐานเป็นคะแนนเดียว (ถ่วงน้ำหนัก; หลักฐานที่เป็น None ถูกข้ามและปรับน้ำหนักที่เหลือให้รวมเป็น 1)"""
    w = dict(text=p["w_text"], visual=p["w_visual"], color=p["w_color"],
             position=p["w_pos"] * (0.5 if gap_days > 1 else 1.0))
    if p["rel_weight"] and note is not None:
        w["text"] *= max(0.2, min(1.0, note["text_confidence"]))       # OCR ไม่มั่นใจ -> เชื่อข้อความน้อยลง
        if "blurry" in note.get("flags", []):
            w["visual"] *= 0.6                                          # ภาพเบลอ -> เชื่อลายมือน้อยลง
    keys = [k for k in w if cu[k] is not None]
    den = sum(w[k] for k in keys)
    return sum(w[k] * cu[k] for k in keys) / den if den > 0 else 0.0
