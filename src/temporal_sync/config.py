"""ค่าเริ่มต้นของตัวจับคู่ (น้ำหนักหลักฐาน เกณฑ์ตัดสิน ตัวเลือกเปิด/ปิด)

ปรับได้ 3 ทาง (ตัวหลังชนะตัวก่อน): ค่าในไฟล์นี้ -> ไฟล์ --config (JSON) -> ตัวเลือกบรรทัดคำสั่ง
"""
import json

DEFAULTS = dict(
    w_text=0.40, w_visual=0.35, w_color=0.10, w_pos=0.15,   # v2.3: ลดน้ำหนักตำแหน่ง (เดิม .35/.30/.10/.25) วัดบนข้อมูลจำลอง 3 seed ดูใน CHANGELOG
    thr=0.50,            # คะแนนต่ำสุดที่ถือว่าเป็น card เดิม
    restore_thr=0.55,    # คะแนนต่ำสุดเมื่อจะจับกับ card ที่ถูกถือว่า "ดึงออกแล้ว" (RESTORED)
    grace=2,             # หายไปกี่ภาพติดกันถึงออก REMOVED
    min_det=0.55,        # detection_confidence ต่ำกว่านี้ไม่ถือเป็น note
    edit_ratio=0.10,     # ข้อความต่างเกิน (ค่านี้ + ค่าประมาณ OCR noise ของ 2 ข้อความ) ถึงเป็น EDITED
    edit_min_conf=0.60,  # ต้องอ่านข้อความได้มั่นใจพอถึงออก EDITED
    review_conf=0.65,    # ความมั่นใจต่ำกว่านี้ -> proposed รอคนยืนยัน
    review_margin=0.08,  # ส่วนต่างจากอันดับ 2 ต่ำกว่านี้ -> proposed
    col_conf_min=0.70,   # column_confidence ต่ำกว่านี้ -> MOVED เป็น proposed
    # ---- v2: เปิด/ปิดแต่ละการปรับปรุงได้ (ตั้งเป็น 0 ทั้งหมด = พฤติกรรมเวอร์ชัน 1)
    hist=1,              # จำข้อความที่อ่านได้หลายครั้ง (สูงสุด 5) แทนครั้งล่าสุดครั้งเดียว
    word_edit=0,         # เติม/ตัด "ทั้งคำ" ถือเป็น EDITED แม้ข้อความต่างกันน้อย (ผลวัดได้: ไม่ชัดเจน จึงปิดไว้)
    rel_weight=0,        # ลดน้ำหนักข้อความ/ลายมือตามความมั่นใจของภาพ (ผลวัดได้: แย่ลง จึงปิดไว้)
    # ---- v2.2: ให้คนช่วยยืนยันในจังหวะที่น่าสงสัย (ค่าเริ่มต้น = พฤติกรรมเดิม)
    new_entry_columns="",  # ช่องที่รับงานใหม่ได้ คั่นด้วย , เช่น "backlog,todo"  NEW กลางโครงการนอกช่องเหล่านี้ -> proposed  (ว่าง = ไม่ใช้กฎนี้)
    removed_review=0,      # 1 = ภาพแรกที่หายออก REMOVED เป็น proposed ทันที ภาพถัดไปเจอ -> ล้มล้าง ไม่เจอ -> ยืนยัน (ต้อง grace >= 2)
)


def resolve_params(config_path=None, overrides=None):
    """รวมค่าเริ่มต้น + ไฟล์ config + ค่าที่ส่งมา (overrides ที่เป็น None ถูกข้าม)
    คีย์ที่ไม่รู้จักใน config จะ raise ValueError"""
    params = dict(DEFAULTS)
    if config_path:
        cfg = json.load(open(config_path, encoding="utf-8"))
        unknown = [k for k in cfg if k not in DEFAULTS]
        if unknown:
            raise ValueError(f"--config มีคีย์ที่ไม่รู้จัก: {unknown}  (ใช้ได้: {list(DEFAULTS)})")
        params.update({k: type(DEFAULTS[k])(v) for k, v in cfg.items()})
    params.update({k: v for k, v in (overrides or {}).items() if v is not None and k in DEFAULTS})
    return params
