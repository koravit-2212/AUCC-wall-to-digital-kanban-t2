"""งาน 3 จำลอง (เก็บในหน่วยความจำ/ไฟล์ JSON) ไว้ทดสอบวงรายวันของงาน 2 โดยไม่ต้องรอ API จริง

ทำตามข้อตกลงใน api/openapi.yaml: GET state, PUT result แบบ atomic + idempotent + ตรวจ base_snapshot_id
"""
import copy
import json
import os

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from .board_rules import apply_result


class ApiError(Exception):
    def __init__(self, status, code, detail=""):
        super().__init__(f"{status} {code} {detail}")
        self.status, self.code, self.detail = status, code, detail


class MockTrack3:
    def __init__(self, board_id, project_id, schemas_dir, card_docs, path=None):
        """card_docs: {snapshot_id: card-list doc} (จำลองที่เก็บไฟล์ร่วมของงาน 1)"""
        self.board_id, self.project_id, self.docs, self.path = board_id, project_id, card_docs, path
        names = ["board-state", "snapshot-result", "event", "card-list"]
        sch = {n: json.load(open(os.path.join(schemas_dir, f"{n}.schema.json"), encoding="utf-8")) for n in names}
        reg = Registry().with_resources([(f"{n}.schema.json", Resource.from_contents(s, default_specification=DRAFT202012))
                                         for n, s in sch.items()])
        self.v_state = Draft202012Validator(sch["board-state"], registry=reg)
        self.v_result = Draft202012Validator(sch["snapshot-result"], registry=reg)
        self.state = {"schema_version": "1.0", "board_id": board_id, "project_id": project_id, "as_of_snapshot_id": None,
                      "recent_snapshots": [], "cards": []}
        self.done = {}                 # snapshot_id -> result ที่รับไปแล้ว (ไว้ตรวจ idempotent)
        self.fail_next = 0             # ใช้ทดสอบ: ให้ PUT ครั้งถัดไปล้มเหลว n ครั้ง
        if path and os.path.exists(path):
            d = json.load(open(path, encoding="utf-8"))
            self.state, self.done = d["state"], d["done"]

    def get_state(self, board_id):
        if board_id != self.board_id:
            raise ApiError(404, "board_not_found")
        assert not list(self.v_state.iter_errors(self.state)), "mock state ผิด schema"
        return copy.deepcopy(self.state)

    def put_result(self, board_id, snapshot_id, result):
        if board_id != self.board_id:
            raise ApiError(404, "board_not_found")
        if self.fail_next:
            self.fail_next -= 1
            raise ApiError(503, "unavailable")
        errs = [e.message for e in self.v_result.iter_errors(result)]
        if errs:
            raise ApiError(400, "invalid_request", errs[0])
        if result["snapshot_id"] != snapshot_id:
            raise ApiError(400, "invalid_request", "snapshot_id ไม่ตรง path")
        if snapshot_id not in self.docs:
            raise ApiError(422, "unknown_snapshot")
        core = {k: v for k, v in result.items() if k not in ("processed_at", "producer")}
        if snapshot_id in self.done:
            if self.done[snapshot_id] == core:
                return {"status": "already_applied"}
            raise ApiError(409, "conflicting_result")
        if result["base_snapshot_id"] != self.state["as_of_snapshot_id"]:
            raise ApiError(409, "stale_base", f"สถานะปัจจุบัน {self.state['as_of_snapshot_id']}")
        known = {c["card_id"] for c in self.state["cards"]} | {e["card_id"] for e in result["events"] if e["type"] == "NEW"}
        notes = {c["note_id"] for c in self.docs[snapshot_id]["cards"]}
        for e in result["events"]:
            if e["card_id"] not in known:
                raise ApiError(422, "unknown_card", e["card_id"])
        for m in result["matches"]:
            if m["note_id"] not in notes:
                raise ApiError(422, "unknown_note", m["note_id"])
            if m["card_id"] not in known:
                raise ApiError(422, "unknown_card", m["card_id"])
        self.state = apply_result(self.state, result, self.docs[snapshot_id])      # ทั้งก้อนหรือไม่เลย
        self.done[snapshot_id] = core
        if self.path:
            json.dump({"state": self.state, "done": self.done}, open(self.path, "w", encoding="utf-8"), ensure_ascii=False)
        return {"status": "applied"}
