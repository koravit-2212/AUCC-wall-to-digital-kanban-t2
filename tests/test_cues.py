from temporal_sync.cues import combine_score, lev, text_sim, word_edit
from temporal_sync.config import DEFAULTS


def test_lev():
    assert lev("", "") == 0
    assert lev("abc", "abc") == 0
    assert lev("แก้บั๊ก", "แก้บัก") == 1
    assert lev("kitten", "sitting") == 3


def test_text_sim_range_and_occluded_prefix():
    assert text_sim("ทดสอบ", "ทดสอบ", False) == 1.0
    assert 0.0 <= text_sim("ทดสอบ", "แก้บั๊ก", False) < 0.5
    # ถูกบัง อ่านได้แค่ต้นประโยค: ควรเหมือนกับข้อความเต็ม
    assert text_sim("แก้บั๊ก", "แก้บั๊ก หน้า login", True) > text_sim("แก้บั๊ก", "แก้บั๊ก หน้า login", False)


def test_word_edit():
    assert word_edit("เขียน API", "เขียน API user")            # เติมคำ
    assert word_edit("แก้บั๊ก หน้า register", "แก้บั๊ก register")  # ตัดคำ
    assert not word_edit("ทดสอบ", "ทดสอบ")                      # ไม่เปลี่ยน
    assert not word_edit("เขียน API", "เขียน APl")              # OCR ผิดตัวอักษรเดียว จำนวนคำเท่าเดิม
    assert not word_edit("ทดสอบ", "แก้บั๊ก")                    # คำเดียวต่างกันหมด ไม่ใช่การเติม/ตัดคำ


def test_combine_score_skips_missing_cues():
    p = dict(DEFAULTS)
    full = dict(text=0.8, visual=0.8, color=0.8, position=0.8)
    assert abs(combine_score(full, 0, None, p) - 0.8) < 1e-9          # ทุกหลักฐานเท่ากัน -> คะแนนเท่านั้น
    no_visual = dict(full, visual=None)
    assert abs(combine_score(no_visual, 0, None, p) - 0.8) < 1e-9     # ข้ามหลักฐานที่ไม่มี แล้วปรับน้ำหนักที่เหลือ
    assert combine_score(dict(text=None, visual=None, color=None, position=None), 0, None, p) == 0.0


def test_position_weight_halved_after_gap():
    p = dict(DEFAULTS)
    cu = dict(text=0.0, visual=0.0, color=0.0, position=1.0)
    assert combine_score(cu, 3, None, p) < combine_score(cu, 0, None, p)
