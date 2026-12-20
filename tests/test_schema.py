import glob
import json
import os

from jsonschema import Draft202012Validator

from _paths import DATA, SCHEMAS
from temporal_sync.cli import main


def _validator(name):
    return Draft202012Validator(json.load(open(os.path.join(SCHEMAS, name), encoding="utf-8")))


def test_synthetic_card_lists_match_schema():
    v = _validator("card-list.schema.json")
    files = glob.glob(os.path.join(DATA, "variants", "cer*", "card-lists", "*.json"))
    assert files
    for f in files:
        assert not list(v.iter_errors(json.load(open(f, encoding="utf-8")))), f


def test_event_log_matches_schema(tmp_path):
    out = tmp_path / "run"
    main(["--cards", os.path.join(DATA, "variants", "cer10", "card-lists"), "--root", DATA, "--out", str(out)])
    v = _validator("event.schema.json")
    lines = [json.loads(l) for l in open(out / "event-log.jsonl", encoding="utf-8")]
    assert lines
    for e in lines:
        assert not list(v.iter_errors(e)), e["event_id"]


def test_board_state_draft_is_valid_schema():
    Draft202012Validator.check_schema(json.load(open(os.path.join(SCHEMAS, "board-state.schema.json"), encoding="utf-8")))
