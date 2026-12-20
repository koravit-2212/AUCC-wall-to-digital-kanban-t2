"""ข้อตกลงระหว่างงาน 2 และงาน 3 (การเรียกฟังก์ชัน): ตัวอย่างใน schemas/examples ต้องผ่าน schema และตัวอย่างที่ผิดต้องถูกปฏิเสธ"""
import copy
import json
import os

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from _paths import ROOT, SCHEMAS

NAMES = ["board-state.schema.json", "snapshot-result.schema.json", "event.schema.json", "card-list.schema.json"]
SCHEMA = {n: json.load(open(os.path.join(SCHEMAS, n), encoding="utf-8")) for n in NAMES}
REGISTRY = Registry().with_resources(
    [(n, Resource.from_contents(s, default_specification=DRAFT202012)) for n, s in SCHEMA.items()])
EX = os.path.join(SCHEMAS, "examples")
GUIDE_CARD_FIELDS = {"card_id", "column_id", "text", "color", "bbox", "embedding", "last_seen_snapshot_id", "state"}


def load(name):
    return copy.deepcopy(json.load(open(os.path.join(EX, name), encoding="utf-8")))


def errors(schema_name, doc):
    return list(Draft202012Validator(SCHEMA[schema_name], registry=REGISTRY).iter_errors(doc))


@pytest.mark.parametrize("schema_name", ["board-state.schema.json", "snapshot-result.schema.json"])
def test_new_schemas_are_valid_schemas(schema_name):
    Draft202012Validator.check_schema(SCHEMA[schema_name])


def test_examples_match_schemas():
    assert not errors("board-state.schema.json", load("board-state.json"))
    assert not errors("snapshot-result.schema.json", load("snapshot-result.json"))


def test_first_day_state_is_valid():
    first = {"schema_version": "1.0", "board_id": "b", "as_of_snapshot_id": None, "recent_snapshots": [], "cards": []}
    assert not errors("board-state.schema.json", first)


def test_card_state_requires_every_field_the_team_guide_lists():
    required = set(SCHEMA["board-state.schema.json"]["$defs"]["card"]["required"])
    assert GUIDE_CARD_FIELDS <= required, GUIDE_CARD_FIELDS - required


def test_card_state_only_active_or_removed():
    bad = load("board-state.json")
    bad["cards"][0]["state"] = "missing"
    assert errors("board-state.schema.json", bad)


def test_card_state_rejects_missing_embedding_key():
    bad = load("board-state.json")
    del bad["cards"][0]["embedding"]
    assert errors("board-state.schema.json", bad)


def test_snapshot_result_requires_matches_and_forbids_extras():
    bad = load("snapshot-result.json")
    del bad["matches"]
    assert errors("snapshot-result.schema.json", bad)
    bad = load("snapshot-result.json")
    bad["cards"] = []                       # โหมดเก่าที่เลิกใช้แล้ว
    assert errors("snapshot-result.schema.json", bad)
    bad = load("snapshot-result.json")
    bad["matches"] = [{"note_id": "n-001"}]                       # ขาด card_id
    assert errors("snapshot-result.schema.json", bad)
    bad["matches"] = [{"note_id": "n-001", "card_id": "c", "score": 1.5}]   # score เกิน 1
    assert errors("snapshot-result.schema.json", bad)


def test_snapshot_result_rejects_event_that_breaks_event_schema():
    bad = load("snapshot-result.json")
    del bad["events"][0]["match"]          # MOVED ต้องมี match
    assert errors("snapshot-result.schema.json", bad)


def test_example_matches_list_covers_every_event_note():
    ex = load("snapshot-result.json")
    notes = {m["note_id"] for m in ex["matches"]}
    assert {e["note_id"] for e in ex["events"] if e["note_id"]} <= notes
