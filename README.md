<<<<<<< HEAD
# Kanban Temporal Sync (งาน 2)

ส่วนหนึ่งของโครงการ Wall-to-Digital Kanban: รับ card list ของภาพกระดาน Kanban แต่ละวัน (จากงาน 1) แล้วตัดสินว่า note ใบไหน
คือ card เดิมใบไหน **โดยไม่มี ID บน note** จากนั้นออก event (`NEW`, `MOVED`, `EDITED`, `REMOVED`, `RESTORED`) เป็น `event-log.jsonl`
ส่งต่อให้งาน 3 กระดานมี 5 คอลัมน์: `backlog, todo, doing, review, done`

```
งาน 1 (อ่านภาพ/OCR)  --card-list.json + embedding-->  งาน 2 (โปรเจกต์นี้)  --event-log.jsonl-->  งาน 3 (แพลตฟอร์ม)
```

## โครงสร้างโปรเจกต์
```
├── src/temporal_sync/      ตัวจับคู่ (แพ็กเกจ Python)
│   ├── io_loader.py        อ่าน card-list และทำความสะอาด (ข้ามไฟล์/card ที่เสียพร้อมเตือน)
│   ├── cues.py             ตัววัดความเหมือน 4 อย่าง: ข้อความ / ลายมือ / สี / ตำแหน่ง
│   ├── matcher.py          จำสถานะ card ข้ามภาพ + Hungarian + อนุมาน event
│   ├── events.py           สร้าง event / เขียน event-log
│   ├── daily.py            โหมดรายวัน: process_snapshot (สถานะงาน 3 + ความจำ -> ผลของภาพเดียว)
│   ├── memory.py           ความจำเสริมของงาน 2 (แคชตรวจด้วย fingerprint)
│   ├── board_rules.py      กฎอัปเดตสถานะกระดานเมื่อได้รับผลของแต่ละภาพ
│   ├── mock_track3.py      งาน 3 จำลอง (GET state / PUT result) ไว้ทดสอบ
│   ├── config.py           ค่าเริ่มต้นและการโหลด --config
│   └── cli.py              บรรทัดคำสั่ง
├── tools/                  สคริปต์ใช้งาน: ตรวจข้อมูล, ประเมินผล, ทดลอง E1-E3, ดูภาพ, สร้างข้อมูลจำลอง
├── schemas/                สัญญา JSON ระหว่างงาน (card-list, event, board-state, snapshot-result [ร่าง])
├── configs/                ตัวอย่างไฟล์น้ำหนัก/เกณฑ์ (weights.example.json)
├── data/synthetic/         ชุดข้อมูลจำลอง + เฉลย (ดู README ในโฟลเดอร์นั้น)
├── tests/                  ชุดทดสอบ pytest
├── requirements.txt  pytest.ini  CHANGELOG.md
└── runs/                   ผลที่รันออกมา (สร้างเอง ไม่เก็บใน git)
```

## ติดตั้ง
ต้องมี Python 3.10+ (ทดสอบด้วย 3.12)

    python -m venv .venv
    .venv\Scripts\activate            (Windows)   หรือ   source .venv/bin/activate
    pip install -r requirements.txt

## เริ่มใช้งานเร็ว (ชุดข้อมูลจำลอง)
    python tools/validate_dataset.py          ตรวจข้อมูล (ควรได้ ERROR 0)
    python tools/run_experiments.py           E1 + E3: รันทุก variant แล้วสรุปตาราง
    python tools/run_e2.py cer10              E2: เทียบหลักฐานทีละอย่าง
    python tools/visualize_board.py           สร้าง runs/board_viewer.html ดูกระดานทีละวัน เทียบเฉลยกับผลระบบ
    python -m pytest                          รันชุดทดสอบ

รันทีละชุดและดูรายละเอียด:

    python tools/run_matcher.py --cards data/synthetic/variants/cer10/card-lists --root data/synthetic --out runs/cer10
    python tools/evaluate.py --run runs/cer10 --variant data/synthetic/variants/cer10
    python tools/compare_events.py --run runs/cer10 --variant data/synthetic/variants/cer10     (event รายวัน ✓ ✗ +)

## โหมดรายวัน (งาน 2 ↔ งาน 3 ทีละภาพ)
จำลองวง "ขอสถานะ -> จับคู่ภาพวันนี้ -> ส่งผล" กับงาน 3 จำลอง แล้วใช้ evaluate.py วัดต่อได้เหมือนเดิม:

    python tools/run_daily.py --cards data/synthetic/variants/cer10/card-lists --root data/synthetic --out runs/daily_cer10 --memory-file runs/memory.json
    python tools/run_daily.py ... --no-memory        (ใช้แค่สถานะที่งาน 3 ส่งมา)
    python tools/compare_daily.py                    (batch / daily+memory / daily ไม่มีความจำ ทุก variant)

ความจำเสริมเป็นแคช: งาน 3 ยังเป็นแหล่งความจริง ถ้า card ไหนไม่ตรง fingerprint กับสถานะงาน 3 ความจำของ card นั้นถูกทิ้ง
และบันทึกความจำใหม่ก็ต่อเมื่อส่งผลให้งาน 3 สำเร็จเท่านั้น (ดู `src/temporal_sync/daily.py`)

## ตัวเลือกให้คนช่วยยืนยัน (ปิดไว้เป็นค่าเริ่มต้น)
    python tools/run_matcher.py ... --new_entry_columns backlog,todo      NEW กลางโครงการนอกช่องเหล่านี้ -> proposed
    python tools/run_matcher.py ... --removed_review 1                    หายภาพแรกออก REMOVED proposed แล้วยืนยัน/ถอนภาพถัดไป
    python tools/compare_review.py --data data/synthetic <ชุดอื่น...>     วัดก่อน/หลังหลาย seed
ผลบนข้อมูลจำลอง (seed 7, 11, 21): F1 และ applied-P ไม่เปลี่ยนทั้งสองตัวเลือก  `new_entry_columns` ไม่จับเพิ่ม (NEW นอก backlog/todo ถูกเสนอเป็น proposed อยู่แล้วจากเกณฑ์เดิม)
`removed_review` ทำให้คนเห็นการหายตั้งแต่วันแรก แต่เสนอ REMOVED แล้วถูกถอน 4-5 ครั้งต่อชุด (ภาระคนเพิ่ม) จึงยังไม่เปิดเป็นค่าเริ่มต้น รอข้อมูลจริง (E6)

## ใช้กับข้อมูลจริงจากงาน 1
ขอจากงาน 1: ไฟล์ card-list `.json` (หนึ่งไฟล์ต่อภาพ) และไฟล์ embedding `.npy` ที่ `embedding.uri` ชี้ไป
`embedding.uri` เป็น path สัมพัทธ์ ต้องต่อกับโฟลเดอร์หนึ่ง (`--root`) แล้วเจอไฟล์

    python tools/validate_dataset.py D:\track1\card-lists --root D:\track1
    python tools/run_matcher.py --cards D:\track1\card-lists --root D:\track1 --out runs\track1
    python tools/evaluate.py --run runs\track1                (ไม่มีเฉลย: แสดงสถิติและตรวจ schema เท่านั้น)

- `validate_dataset`: **ERROR** = ผิดสัญญา schema/ข้อมูลขัดแย้ง ต้องแจ้งงาน 1 แก้, **WARNING** = ควรดู
- ตัวจับคู่ไม่ล้มเมื่อข้อมูลบางส่วนเสีย แต่ข้ามพร้อมเตือน อ่าน `runs\track1\warnings.txt` ทุกครั้ง
  (ไฟล์ JSON พัง, snapshot_id ซ้ำ, card ไม่มี note_id/bbox, ไม่มีไฟล์ embedding หรือมิติไม่ตรง -> ไม่ใช้หลักฐานลายมือของ note นั้น)
- ปรับน้ำหนัก/เกณฑ์โดยไม่แก้โค้ด: `--config configs/weights.example.json` (ตัวเลือกบรรทัดคำสั่งชนะค่าในไฟล์)

ปัญหาที่เจอบ่อย: `warnings.txt` เต็มไปด้วย "ใช้ลายมือไม่ได้" -> `--root` ผิด · NEW เยอะผิดปกติหลังภาพแรก -> จับคู่ไม่ติด
ลองดูภาพด้วย `visualize_board.py` · REMOVED เยอะแต่ RESTORED น้อย -> ลอง `--grace 3`

## ตัวจับคู่ทำงานอย่างไร (สรุป)
1. อ่านภาพทีละภาพตามเวลาถ่าย (`captured_at`) เทียบ note ของวันนี้กับ card ที่จำไว้
2. ให้คะแนนความเหมือน 0-1 ทีละหลักฐาน (ข้อความ edit distance, ลายมือ cosine ของ embedding, สี, ตำแหน่ง)
   รวมด้วยน้ำหนักที่ตั้งเอง (ข้อความ .35, ลายมือ .30, สี .10, ตำแหน่ง .25; ตำแหน่งลดครึ่งเมื่อถ่ายห่างหลายวัน)
3. จับคู่ทั้งกระดานพร้อมกันด้วย Hungarian algorithm (หนึ่งต่อหนึ่ง) คู่ที่คะแนนต่ำกว่าเกณฑ์ (0.50) ไม่ถูกจับ
4. แปลผลเป็น event: ไม่มีคู่ = NEW, คอลัมน์ต่าง = MOVED, ข้อความต่างเกินที่ OCR น่าจะผิดเอง = EDITED,
   card หายไป `grace` ภาพติดกัน = REMOVED, กลับมาภายหลัง = RESTORED
5. ความมั่นใจจากคะแนนและส่วนต่างจากอันดับ 2: ไม่มั่นใจ = `proposed` รอคนยืนยัน, MOVED ที่ไม่แน่ใจจะถูกยืนยัน/ล้มล้างในภาพถัดไป
   ด้วยบรรทัดใหม่ที่ `supersedes` ของเดิม (log เพิ่มต่อท้ายอย่างเดียว ไม่แก้บรรทัดเก่า)

## ผลเบื้องต้น (บนข้อมูลจำลอง ไม่ใช่ข้อมูลจริง)
| ชุด | ต่อ card ข้ามภาพถูก | ID switch | F1 ของ event รวม | ระบบตัดสินเอง |
|---|---|---|---|---|
| cer00 | 1.000 | 0 | 0.98 | 87% |
| cer05 | 1.000 | 0 | 0.94 | 85% |
| cer10 | 0.996 | 1 | 0.90 | 80% |
| cer20 | 0.988 | 3 | 0.84 | 76% |

ตัวเลขใช้ดูแนวโน้มและความถูกต้องของตรรกะเท่านั้น (embedding และ noise เป็นของที่สร้างเอง)

## ข้อจำกัด
- ผลทั้งหมดมาจากข้อมูลจำลอง ผลจริงต้องรอข้อมูลจากงาน 1
- แยก "ถูกบัง" ออกจาก "หลุดแล้วแปะกลับ" ไม่ได้เมื่อ card หายไปภาพเดียว (ขึ้นกับ `--grace`)
- การแก้ข้อความสั้น ๆ แยกจาก OCR อ่านผิดได้ยากเมื่อ OCR ผิดเยอะ (EDITED ตกเร็วสุด)
- card ที่ย้ายไปแล้วย้ายกลับในวันติดกัน ระบบมองเป็นการอ่านคอลัมน์ผิดชั่วคราว

## ยังไม่มี (TODO)
- การเก็บ/โหลดสถานะกระดานข้ามวัน (ตอนนี้อ่านทุกภาพในโฟลเดอร์รวดเดียวแล้วเริ่มจากศูนย์) รอตกลง schema กับงาน 3 (`schemas/board-state.schema.json` เป็นร่าง)
- ทดลอง E4 (ข้อมูลจริง), E5 (เว้นหลายวัน), E6 (ปรับเกณฑ์ให้คนยืนยัน)
- `tests/test_events.py` (กฎอนุมาน event ด้วย card-list ที่เขียนมือ), CI, ขั้นที่คนกดยืนยัน event จริง
=======
# AUCC-wall-to-digital-kanban-t2
>>>>>>> 56e103c3495eb7c5814feece8089f65d144bedce
