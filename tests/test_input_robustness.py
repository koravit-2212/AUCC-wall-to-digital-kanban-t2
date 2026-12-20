"""ข้อมูลผิดรูปแบบ: ตัวจับคู่ต้องไม่ล้ม (ข้ามส่วนที่เสียพร้อมเตือน)"""
import copy
import glob
import json
import os

import pytest

from _paths import DATA
from temporal_sync.config import DEFAULTS
from temporal_sync.io_loader import load_docs
from temporal_sync.matcher import Matcher

SRC = sorted(glob.glob(os.path.join(DATA, "variants", "cer00", "card-lists", "*.json")))[:5]
BASE = [json.load(open(f, encoding="utf-8")) for f in SRC]


def first(f):
    return lambda i, d: f(d) if i == 2 else None


CASES = {
    "column_id_null": first(lambda d: d["cards"][0].update(column_id=None)),
    "embedding_file_missing": first(lambda d: d["cards"][0]["embedding"].update(uri="emb/none.npy")),
    "embedding_field_missing": first(lambda d: d["cards"][0].pop("embedding")),
    "empty_card_list": first(lambda d: d.update(cards=[])),
    "empty_text": first(lambda d: d["cards"][0].update(text="")),
    "text_key_missing": first(lambda d: d["cards"][0].pop("text")),
    "text_not_string": first(lambda d: d["cards"][0].update(text=123)),
    "color_null": first(lambda d: d["cards"][0].update(color=None)),
    "bad_hex": first(lambda d: d["cards"][0].update(color={"name": "yellow", "hex": "ZZZ"})),
    "bad_bbox": first(lambda d: d["cards"][0].update(bbox=[0.1, "x"])),
    "note_id_missing": first(lambda d: d["cards"][0].pop("note_id")),
    "detection_conf_missing": first(lambda d: d["cards"][0].pop("detection_confidence")),
    "captured_at_naive": first(lambda d: d["snapshot"].update(captured_at="2026-11-04T09:10:00")),
    "captured_at_broken": first(lambda d: d["snapshot"].update(captured_at="เมื่อวาน")),
    "snapshot_key_missing": first(lambda d: d.pop("snapshot")),
    "duplicate_snapshot_id": lambda i, d: d["snapshot"].update(snapshot_id=BASE[2]["snapshot"]["snapshot_id"]) if i == 3 else None,
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_malformed_input_does_not_crash(tmp_path, name):
    for i, doc in enumerate(copy.deepcopy(BASE)):
        CASES[name](i, doc)
        json.dump(doc, open(tmp_path / f"{i}.json", "w", encoding="utf-8"), ensure_ascii=False)
    warns = []
    docs = load_docs(str(tmp_path), warns.append)
    assert docs, "ควรเหลืออย่างน้อยบางภาพที่ใช้ได้"
    m = Matcher(DATA, dict(DEFAULTS), warns.append)
    m.run(docs)
    assert m.tracks
    # กรณีที่ข้อมูลเสียจริง ต้องมีคำเตือนอย่างน้อยหนึ่งข้อความ
    must_warn = {"embedding_file_missing", "embedding_field_missing", "bad_bbox", "note_id_missing", "empty_card_list",
                 "captured_at_broken", "snapshot_key_missing", "duplicate_snapshot_id"}
    if name in must_warn:
        assert warns, f"{name}: ควรมีคำเตือน"


def test_broken_json_file_is_skipped(tmp_path):
    (tmp_path / "bad.json").write_text("{ not json", encoding="utf-8")
    json.dump(BASE[0], open(tmp_path / "ok.json", "w", encoding="utf-8"), ensure_ascii=False)
    warns = []
    docs = load_docs(str(tmp_path), warns.append)
    assert len(docs) == 1 and warns


def test_empty_folder_gives_clear_exit(tmp_path):
    from temporal_sync.cli import main
    with pytest.raises(SystemExit) as ex:
        main(["--cards", str(tmp_path), "--root", DATA, "--out", str(tmp_path / "out")])
    assert "ไม่พบ card-list" in str(ex.value)
