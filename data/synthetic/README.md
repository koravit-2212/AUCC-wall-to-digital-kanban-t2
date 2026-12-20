# ชุดข้อมูลจำลองสำหรับงาน 2 (Temporal Sync): กระดาน 5 คอลัมน์

คอลัมน์: `backlog → todo → doing → review → done`  ·  18 ภาพ (2–25 พ.ย. 2026) ห่างกัน 3 วัน 3 ครั้ง ·
card 21 ใบ · event จริง 68 รายการ (NEW 21, MOVED 35, EDITED 6, REMOVED 4, RESTORED 2)

**เป็นข้อมูลที่สร้างขึ้นเอง** ไม่ใช่ผลจากโมเดลของงาน 1 (embedding เป็นเวกเตอร์จำลอง, OCR ผิดตามกฎที่เขียนไว้ใน `tools/generate_dataset.py`)

## กฎเหล็ก: ไม่มี ID บน note
- `variants/*/card-lists/*.json` คืออินพุตของงาน 2 ตรงกับ `schemas/card-list.schema.json`
- `note_id` สุ่มใหม่ทุกภาพ ข้อความบน note ไม่มีรหัสใด ๆ ระบบต้องแยก card ด้วยหลักฐาน 4 อย่าง
  (ข้อความ OCR, ลายมือ/embedding, สี, ตำแหน่ง+คอลัมน์เดิม)
- เฉลยอยู่ใน `ground_truth/` และ `variants/*/truth_matching.json` ใช้ประเมินเท่านั้น ห้ามส่งเข้าตัวจับคู่

## โครงสร้าง
```
snapshots.json                  ลำดับภาพ ช่วงห่างกี่วัน สภาพแสง
emb/<snapshot>/<note>.npy       embedding ลายมือ (128 มิติ) ใช้ร่วมกันทุก variant
variants/cer00                  OCR สะอาด (จำลอง "คน label") -> E1
variants/cer05|cer10|cer20      OCR ผิดตัวอักษรเฉลี่ย ~5/10/20% + คอลัมน์ผิดบ้าง + สิ่งที่ตรวจเจอแต่ไม่ใช่ note -> E3
  card-lists/*.json             อินพุตของงาน 2
  truth_matching.json           note_id -> gt_card_id ในแต่ละภาพ (null = ไม่ใช่ card)
  (variants/noise_report.json   ค่า OCR error ที่วัดได้จริงของแต่ละชุด)
ground_truth/events.jsonl       event ที่ถูกต้อง พร้อม tags กรณียาก
ground_truth/snapshots/*.json   สถานะจริงของทุก card ในแต่ละภาพ (on_wall, visible, column, text, tags)
```
ภาพ/ครอป (`raw/`, `rect/`, `crops/`) เป็นแค่ path จำลอง ไม่มีไฟล์จริง

## กรณียากที่ใส่ไว้ (ดู tags ใน ground_truth)
- ข้อความ/สีซ้ำ: "ทดสอบ" 3 ใบ, "แก้บั๊ก" 3 ใบ (วันสุดท้ายมี 2 ใบที่ข้อความ+สี+คอลัมน์เหมือนกันเป๊ะ)
- ข้อความคล้ายกัน: "แก้บั๊ก หน้า login" / "แก้บั๊ก หน้า register"
- ย้ายข้ามหลายคอลัมน์ในรอบเดียว, ย้ายย้อนกลับ, ย้าย+แก้ข้อความพร้อมกัน
- note หลุดแล้วแปะกลับ (RESTORED), ถูกบังทั้งใบ/บางส่วน, เขียนใหม่ทั้งใบข้อความเดิม (`rewritten_paper`)
- จัดระเบียบกระดาน, แสงน้อย/สะท้อน/ภาพเบลอ (สีเพี้ยน embedding นิ่งน้อยลง), งาน 1 ใส่คอลัมน์ผิดบ้างเมื่อมี noise

## นิยามเฉลย event
- `on_wall=false` คือถูกดึงออกจริง -> REMOVED, กลับมา -> RESTORED (card_id เดิม)
- `visible=false` แต่ `on_wall=true` คือถูกบัง ไม่มี event
- ถ้าถ่ายห่างกันหลายวัน เทียบสถานะจาก `ground_truth/snapshots/` เองได้ (E5)

## สร้างใหม่
`python tools/generate_dataset.py --seed 7`  (seed อื่น = noise/ตำแหน่ง/ลำดับ note_id ชุดอื่น แต่เนื้อเรื่องเหมือนเดิม)
