# Requirement → Verification (Track 2: Temporal Sync) — ฉบับร่าง

ที่มา: **ไกด์** = kanban-research-guide, **T3** = ข้อตกลงกับงาน 3 (ข้อเสนอ v0.9 ที่ T3 ตกลงแล้ว: เรียกเป็นฟังก์ชัน ไม่ใช้ HTTP), **ทีม** = ข้อกำหนดที่งาน 2 ตั้งเอง
ชื่อ test อ้างจาก `tests/` ในโปรเจกต์ (รวม 60 ตัว) · ผลบนข้อมูลจำลอง ไม่ใช่ข้อมูลจริงจากงาน 1

| รหัส | ข้อกำหนด | ที่มา | วิธีตรวจ |
|---|---|---|---|
| R1 | รับ card-list ของวันนี้ + สถานะกระดานล่าสุด แล้วคืน events + matches ของภาพนั้น | ไกด์, T3 | `test_daily_with_memory_equals_batch`; ตัวอย่างใน `schemas/examples/` ตรง schema (`test_examples_match_schemas`) |
| R2 | ทุกบรรทัดของ event-log ผ่าน `event.schema.json` | ไกด์ | `test_event_log_matches_schema`; `evaluate.py` ("error 0"); `test_snapshot_result_rejects_event_that_breaks_event_schema` |
| R3 | card-list ของงาน 1 ตรง `card-list.schema.json` | ไกด์ | `test_synthetic_card_lists_match_schema` |
| R4 | สถานะกระดานมีฟิลด์ที่ไกด์ระบุครบ และ `state` เป็น active/removed เท่านั้น; วันแรกเป็นสถานะว่างที่ถูกต้อง | ไกด์, T3 | `test_card_state_requires_every_field_the_team_guide_lists`, `test_card_state_only_active_or_removed`, `test_card_state_rejects_missing_embedding_key`, `test_first_day_state_is_valid`, `test_board_state_draft_is_valid_schema` |
| R5 | ผลของภาพต้องมี `matches` (รวม card ที่ไม่เปลี่ยน) และห้ามมีฟิลด์เกิน; matches ครอบคลุมทุก note ที่มี event | T3 | `test_snapshot_result_requires_matches_and_forbids_extras`, `test_example_matches_list_covers_every_event_note`, `test_new_schemas_are_valid_schemas` |
| R6 | ภาพแรก: ทุก card เป็น NEW | ไกด์ | `test_first_snapshot_creates_cards` |
| R7 | card ที่จับคู่ได้และไม่เปลี่ยน ไม่ออก event | ไกด์ | `test_unchanged_card_gives_no_event` |
| R8 | คอลัมน์เปลี่ยน → MOVED; ข้อความเปลี่ยน → EDITED; เปลี่ยนทั้งสองในวันเดียว → 2 event | ไกด์ | `test_move_gives_moved_applied`, `test_text_change_gives_edited`, `test_move_and_edit_same_day_gives_two_events` |
| R9 | card ที่หายถูกพักก่อน แล้วออก REMOVED เมื่อหายครบ `grace` ภาพ; กลับมาออก RESTORED | ไกด์ | `test_removed_only_after_grace_then_restored` |
| R10 | event ที่ไม่มั่นใจเป็น `proposed` แล้วถูกยืนยันหรือล้มเมื่อภาพถัดไป | ไกด์ | `test_unsure_move_is_proposed_then_confirmed`, `test_unsure_move_is_rejected_when_next_snapshot_disagrees` |
| R11 | คอลัมน์ที่อ่านไม่มั่นใจในภาพแรกถูกแก้เงียบ ไม่นับเป็นการย้าย | T3 | `test_unsure_first_column_is_corrected_not_moved` |
| R12 | ตัวเลือก `new_entry_columns` และ `removed_review` ปิดอยู่เป็นค่าเริ่มต้น (พฤติกรรมเดิม) และเมื่อเปิดทำงานตามที่กำหนด | ทีม | `test_new_entry_columns_*` (3 ตัว), `test_removed_review_*` (4 ตัว) |
| R13 | โหมดรายวัน (มีความจำ) ให้ผลเท่ากับโหมด batch | T3, ทีม | `test_daily_with_memory_equals_batch`, `test_removed_review_daily_equals_batch_and_state_roundtrip`; ผลเท่ากันบน seed 7 cer20 (F1 0.90 ทั้งคู่) |
| R14 | ความจำหาย/เสียแล้วระบบไม่พัง เริ่มจากสถานะของ T3 ได้ | ทีม | `test_corrupt_or_missing_memory_file`, `test_without_memory_still_runs_and_validates` |
| R15 | ส่งผลล้มเหลว → ไม่บันทึกความจำ; ลองใหม่ได้ผลเท่าเดิม | T3 | `test_failed_put_does_not_save_memory_and_retry_matches_batch` |
| R16 | คนแก้ card ใน T3 → ทิ้งความจำเฉพาะ card นั้น | T3 | `test_human_edit_in_track3_drops_only_that_cards_memory` |
| R17 | ข้อมูลเข้าผิดรูปไม่ทำให้โปรแกรมล้ม: ข้ามไฟล์เสียพร้อมเตือน, โฟลเดอร์ว่างออกพร้อมข้อความชัด | ทีม | `test_malformed_input_does_not_crash`, `test_broken_json_file_is_skipped`, `test_empty_folder_gives_clear_exit` |
| R18 | คะแนนสัญญาณ: ข้ามสัญญาณที่ไม่มี, ข้อความถูกบังได้คะแนนบางส่วน, น้ำหนักตำแหน่งลดลงเมื่อเว้นวัน | ไกด์, ทีม | `test_lev`, `test_text_sim_range_and_occluded_prefix`, `test_word_edit`, `test_combine_score_skips_missing_cues`, `test_position_weight_halved_after_gap` |
| R19 | คุณภาพการจับคู่ไม่ถดถอยเมื่อแก้โค้ด (event F1 ไม่ต่ำกว่าเกณฑ์) | ทีม | `test_event_f1_not_regressed` |
| R20 | วัดตามไกด์: precision/recall/F1 ต่อชนิด event, ID switch, สัดส่วนที่ระบบตัดสินเอง | ไกด์ | `tools/evaluate.py`; การทดลอง E1–E3 (`run_experiments.py`), `runs/results-weights-v2.3.md` |

หมายเหตุ
- R13 ใช้ T3 จำลองที่ฝั่งงาน 2 เขียนเอง ยังไม่ได้ตรวจกับ T3 จริง; E4–E6 ทำแล้วบนข้อมูลจริง 2 โปรเจกต์ (ดู `tools/run_real.py`)
- ยังไม่มีข้อกำหนดด้านประสิทธิภาพ (เวลาประมวลผลต่อภาพ) ถ้าต้องการใส่ ต้องวัดก่อน

## ความครอบคลุมของการทดสอบ (statement coverage)

วัดด้วย `coverage` บนโมดูลใน `src/temporal_sync/` 

| โมดูล | ครอบคลุม | บรรทัดที่ยังไม่ถูกทดสอบ |
|---|---|---|
| daily.py | 100% | – |
| events.py | 100% | – |
| io_loader.py | 90% | – |
| matcher.py | 97% | 39, 43, 207, 242-243 |
| memory.py | 97% | 35 |
| board_rules.py | 95% | 41, 51, 67 |
| cues.py | 93% | 30, 73-75 |
| config.py | 58% | 33-37 (อ่านไฟล์ `--config`) |
| cli.py | 89% | 28-29, 34-35 |
| mock_track3.py | 77% | ส่วนจำลองของ T3 |
| **รวม** | **93%** (614 บรรทัด ขาด 45) | |
| **รวม ไม่นับ cli, mock_track3** | **95%** (511 บรรทัด ขาด 26) | |

ตัวเลขนี้เป็น statement coverage ไม่ได้วัด branch coverage

วิธีทำซ้ำ (PowerShell ใน `.venv-1`): `pip install coverage` แล้ว `python -m coverage run --source=src/temporal_sync -m pytest` ตามด้วย `python -m coverage report --show-missing`
