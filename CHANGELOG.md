# Changelog

## v2.3.1 (เตรียมส่งมอบให้งาน 3)
- เพิ่ม `pyproject.toml` ติดตั้งด้วย `pip install` ได้ (ต้องใช้แค่ numpy, scipy)
- `daily.py` เลิก import `ApiError` จาก `mock_track3.py` (ไม่ได้ใช้) ส่วนจำลองแยกออกได้
- เพิ่ม `examples/integrate_t3.py` ตัวอย่างที่งาน 3 เรียก `process_snapshot` (รันได้กับข้อมูลจำลอง)
- `api/PROPOSAL.md` v0.9: ตัด HTTP API ออก ใช้การเรียกฟังก์ชัน
- เพิ่ม `io_loader.load_doc(path หรือ dict)` อ่าน card-list ภาพเดียวพร้อมทำความสะอาด (ใช้ส่งเป็น `doc` ให้ `process_snapshot`) แยกส่วนทำความสะอาดร่วมกับ `load_docs`; `tools/run_snapshot.py` และ `examples/integrate_t3.py` ใช้ฟังก์ชันนี้
- `api/PROPOSAL.md` v0.10: ข้อ 4.1 ระบุ `load_doc` และบรรทัด import

## v2.3 (ปัจจุบัน)
- น้ำหนักเริ่มต้นเปลี่ยนเป็น `w_text=0.40, w_visual=0.35, w_color=0.10, w_pos=0.15` (เดิม 0.35 / 0.30 / 0.10 / 0.25) ลดน้ำหนักตำแหน่งลง
  ค่าเดิมเก็บไว้ที่ `configs/weights.default.json` ย้อนกลับด้วย `--config configs/weights.default.json`
- เหตุผลและผลวัด (ข้อมูลจำลอง 3 seed: 7, 11, 21; event F1 ALL เฉลี่ย / applied precision):

  | | cer00 | cer05 | cer10 | cer20 |
  |---|---|---|---|---|
  | ค่าเดิม | 0.960 / 0.99 | 0.910 / 0.96 | 0.897 / 0.97 | 0.783 / 0.88 |
  | ค่าใหม่ | 0.980 / 1.00 | 0.923 / 0.97 | 0.917 / 0.98 | 0.850 / 0.94 |

  วัดซ้ำบนเครื่องผู้พัฒนา: seed 7 cer10 0.90 -> 0.92, seed 7 cer20 0.84 -> 0.90, seed 21 cer20 0.76 -> 0.83
- ข้อจำกัด: ค่านี้เลือกจากข้อมูลจำลองชุดเดียวกับที่วัด ยังไม่ได้ยืนยันกับข้อมูลจริงจากงาน 1 ต้องวัดซ้ำก่อนสรุป (E6)
  ไม่ได้ช่วย EDITED (recall ยังต่ำที่ cer20)

## v2.2
- `new_entry_columns` (ค่าเริ่มต้นว่าง = เหมือนเดิม): `NEW` กลางโครงการนอกช่องที่รับงานใหม่ ออกเป็น `proposed`
- `removed_review` (ค่าเริ่มต้น 0 = เหมือนเดิม): ภาพแรกที่หายออก `REMOVED` เป็น `proposed` ภาพถัดไปเจอ -> ล้มล้าง (ไม่ใช่ RESTORED) ไม่เจอ -> ยืนยัน; ต้อง `grace >= 2`
- `REMOVED` ที่ถูกปฏิเสธ คืน `state := active` (กฎใน `board_rules.py`, `api/`)
- `tools/compare_review.py` วัดก่อน/หลังของสองตัวเลือก (ผล: ดู README)

## v2.1
- โหมดรายวัน: `Matcher.step` (ภาพเดียว), `daily.process_snapshot`, ความจำเสริมตรวจด้วย fingerprint, งาน 3 จำลอง, `tools/run_daily.py`, `tools/compare_daily.py`
- รหัสแบบ `card-<snapshot_id>-NNN` / `evt-<snapshot_id>-NNN` ในโหมดรายวัน (ไม่ซ้ำข้ามวัน) โหมดเดิมยังใช้ `card-0001`
- `snapshot-result.matches[].column_id` (ไม่บังคับ): บอกงาน 3 เมื่อแก้คอลัมน์ที่เคยอ่านไม่มั่นใจ (ไม่ใช่การย้าย จึงไม่มี event)
- `KANBAN_DATA` เปลี่ยนโฟลเดอร์ข้อมูลที่ evaluate/สคริปต์ใช้ (วัดกับ seed อื่นได้)

## v2
- ตัวจับคู่จำข้อความที่อ่านได้หลายครั้ง (`hist`) ช่วยลด EDITED ปลอมเมื่อ OCR ผิด
- ตัวเลือกทดลองที่ปิดไว้เป็นค่าเริ่มต้น เพราะวัดแล้วไม่ดีขึ้น: `word_edit`, `rel_weight`
- ทนข้อมูลผิดรูปแบบ: ข้ามไฟล์/card/embedding ที่เสียพร้อมเตือน (`warnings.txt`)
- `--config` โหลดน้ำหนักและเกณฑ์จากไฟล์ JSON
- `validate_dataset` ตรวจโฟลเดอร์ของงาน 1 ได้, `evaluate` ใช้ได้เมื่อไม่มีเฉลย
- จัดโครงสร้างเป็นแพ็กเกจ `src/temporal_sync` + `tools/` + `tests/`

## v1
- ตัวจับคู่แรก: หลักฐาน 4 อย่าง + Hungarian, ออก event 5 ชนิด, applied/proposed/supersedes
- ชุดข้อมูลจำลองและตัวประเมิน (E1-E3), ตัวดูภาพ `board_viewer.html`
