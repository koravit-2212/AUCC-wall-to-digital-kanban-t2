"""ตัวจับคู่งาน 2 (Temporal Sync): จำสถานะ card ข้ามภาพ จับคู่ note ใหม่ด้วย Hungarian แล้วอนุมาน event

อ่าน card-list ทีละภาพตามลำดับเวลา ไม่อ่านเฉลยใด ๆ  card_id ที่ออกเป็นของระบบเอง (card-0001, ...)
"""
import math
import os
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment

from .cues import center, clip01, combine_score, compute_cues, hex_rgb, lev, word_edit
from .events import make_event
from .io_loader import parse_dt


class Matcher:
    def __init__(self, root, p, warn=None, id_mode="batch"):
        self.root, self.p = root, p
        self.warn = warn or (lambda m: print("WARN:", m, file=sys.stderr))
        self.dim = None
        self.tracks, self.events, self.matching = [], [], {}
        self.n_card = self.n_evt = 0
        self.by_id = {}
        self.id_mode = id_mode        # batch: card-0001/evt-00001 | snapshot: card-<snapshot_id>-001
        self.prev_snap = None
        self.matches = []

    # ------------------------------------------------------------ embedding
    def load_emb(self, note):
        """คืนเวกเตอร์ลายมือ (ปรับเป็นความยาว 1) หรือ (None, เหตุผล) ถ้าใช้ไม่ได้ -> ข้ามหลักฐานลายมือของ note นี้"""
        try:
            uri = (note.get("embedding") or {}).get("uri")
            if not uri:
                return None, "ไม่มี embedding.uri"
            e = np.asarray(np.load(os.path.join(self.root, uri)), dtype=float).ravel()
            n = float(np.linalg.norm(e))
            if e.size == 0 or not math.isfinite(n) or n == 0:
                return None, "embedding ว่าง/เป็นศูนย์/มี NaN"
            if self.dim is None:
                self.dim = e.size
            if e.size != self.dim:
                return None, f"มิติ {e.size} ไม่ตรงกับที่เคยเห็น {self.dim}"
            return e / n, None
        except Exception as ex:                       # ไฟล์ไม่มี/เสีย
            return None, f"{type(ex).__name__}: {str(ex)[:80]}"

    # ------------------------------------------------------------ cues / events (ตัวจริงอยู่ใน cues.py, events.py)
    def cues(self, note, emb, tr, gap_days):
        return compute_cues(note, emb, tr, self.p)

    def score(self, cu, gap_days, note=None):
        return combine_score(cu, gap_days, note, self.p)

    def emit(self, snap, prev_snap, typ, tr, note, **kw):
        self.n_evt += 1
        e = make_event(self.n_evt, snap, prev_snap, typ, tr, note, **kw)
        if self.id_mode == "snapshot":  ## id ไม่ซ้ำข้ามวันและไม่ต้องจำตัวนับ(รันแบบทีละวัน)
            e["event_id"] = f"evt-{snap['snapshot_id']}-{self.n_evt:03d}"
        self.events.append(e)
        return e

    # ------------------------------------------------------------ main loop
    def run(self, docs):
        """โหมดทีละชุด: อ่านทุกภาพต่อกันในครั้งเดียว (ใช้ตอนประเมินกับเฉลย)"""
        for doc in docs:
            self.step(doc)

    def step(self, doc):
        """ประมวลผลภาพเดียวจากสถานะ self.tracks ปัจจุบัน (โหมดรายวันใช้ตัวนี้โดยตั้ง tracks จากสถานะงาน 3 ก่อน)"""
        p = self.p
        prev_snap = self.prev_snap
        if self.id_mode == "snapshot":                # id ไม่ซ้ำข้ามวันและไม่ต้องจำตัวนับ
            self.n_card = self.n_evt = 0
        self.matches = []
        entry_cols = {c.strip() for c in str(p.get("new_entry_columns", "")).split(",") if c.strip()}

        snap = doc["snapshot"]
        dt = doc.get("_dt") or parse_dt(snap["captured_at"])
        notes = [c for c in doc["cards"] if c["detection_confidence"] >= p["min_det"]]
        embs, bad = [], []
        for c in notes:
            e, why = self.load_emb(c)
            embs.append(e)
            if e is None:
                bad.append(why)
        if bad:
            self.warn(f"{snap['snapshot_id']}: {len(bad)}/{len(notes)} note ใช้ลายมือไม่ได้ (เช่น {bad[0]}) -> ข้ามหลักฐานลายมือของ note เหล่านี้")
        tracks = list(self.tracks)
        matched_note, matched_tr = {}, set()
        M = np.zeros((len(notes), len(tracks)))
        CU = {}
        for i, n in enumerate(notes):
            for j, tr in enumerate(tracks):
                gap = (dt - tr["last_dt"]).days
                CU[i, j] = self.cues(n, embs[i], tr, gap)
                M[i, j] = self.score(CU[i, j], gap, n)
        if len(notes) and len(tracks):
            for i, j in zip(*linear_sum_assignment(-M)):
                need = p["restore_thr"] if tracks[j]["state"] == "removed" else p["thr"]
                if M[i, j] >= need:
                    matched_note[i] = (j, tracks[j])
                    matched_tr.add(j)
        mp = {}
        new_tracks = []
        for i, n in enumerate(notes):
            if i in matched_note:
                j, tr = matched_note[i]
                s = M[i, j]
                row = np.delete(M[i], j)
                col = np.delete(M[:, j], i)
                ru = max(list(row) + list(col) + [0.0])
                ru_card = tracks[int(np.argmax(np.where(np.arange(len(tracks)) == j, -1, M[i])))]["card_id"] \
                    if len(tracks) > 1 else None
                margin = s - ru
                conf = clip01(0.5 * s + 0.5 * min(1.0, margin / 0.25))
                match = {"score": clip01(s), "cues": {k: clip01(v) for k, v in CU[i, j].items() if v is not None},
                         "runner_up_card_id": ru_card, "runner_up_score": clip01(ru),
                         "method": "hungarian-v1"}
                low = s < p["review_conf"] or margin < p["review_margin"]
                self.apply_match(snap, prev_snap, tr, n, embs[i], dt, match, conf, low)
                mp[n["note_id"]] = tr["card_id"]
                mt = {"note_id": n["note_id"], "card_id": tr["card_id"], "score": clip01(s)}
                if tr.get("col_fix"):
                    mt["column_id"] = tr.pop("col_fix")
                self.matches.append(mt)
            else:
                best = float(M[i].max()) if M.shape[1] else 0.0
                self.n_card += 1
                tr = dict(card_id=(f"card-{snap['snapshot_id']}-{self.n_card:03d}" if self.id_mode == "snapshot" else f"card-{self.n_card:04d}"), state="active", column=n["column_id"],
                          text=n["text"], text_conf=n["text_confidence"], color=n["color"]["name"],
                          readings=[(n["text"], n["text_confidence"])],
                          rgb=hex_rgb(n["color"].get("hex")), center=center(n), gallery=[embs[i]] if embs[i] is not None else [],
                          miss=0, last_dt=dt, pending=None,
                          col_unsure=n.get("column_confidence", 1.0) < p["col_conf_min"])
                new_tracks.append(tr)
                self.by_id[tr["card_id"]] = tr
                amb = best >= 0.40
                if prev_snap is not None and entry_cols and n["column_id"] not in entry_cols:
                    amb = True                        # ใบใหม่โผล่นอกช่องที่รับงานใหม่ กลางโครงการ -> น่าสงสัย ให้คนยืนยัน
                self.emit(snap, prev_snap, "NEW", tr, n, to_column_id=n["column_id"], text_after=n["text"],
                          color=n["color"]["name"], confidence=clip01(n["detection_confidence"] * (0.6 if amb else 1)),
                          status="proposed" if amb else "applied")
                mp[n["note_id"]] = tr["card_id"]
                self.matches.append({"note_id": n["note_id"], "card_id": tr["card_id"]})
        for j, tr in enumerate(tracks):                       # card ที่ไม่มี note มาจับคู่
            if j in matched_tr or tr["state"] == "removed":
                continue
            tr["miss"] += 1
            tr["state"] = "missing"
            if tr["miss"] >= p["grace"]:
                tr["state"] = "removed"
                pend = tr.get("pending_rm")
                if pend:                              # หายครบ grace หลังเสนอ REMOVED ไว้ -> ยืนยัน (คงวันที่เกิดเหตุคือภาพแรกที่หาย)
                    self.emit(snap, prev_snap, "REMOVED", tr, None, supersedes=pend["event_id"],
                              from_column_id=tr["column"], text_before=tr["text"], confidence=0.8, status="applied",
                              recorded_at=snap["captured_at"], snapshot_id=pend["snapshot_id"],
                              prev_snapshot_id=pend["prev"], occurred_at=pend["occurred_at"])
                    tr["pending_rm"] = None
                else:
                    self.emit(snap, prev_snap, "REMOVED", tr, None, from_column_id=tr["column"],
                              text_before=tr["text"], confidence=0.7)
            elif p.get("removed_review") and tr["miss"] == 1 and not tr.get("pending_rm"):
                e = self.emit(snap, prev_snap, "REMOVED", tr, None, from_column_id=tr["column"],
                              text_before=tr["text"], confidence=0.5, status="proposed")
                tr["pending_rm"] = {"event_id": e["event_id"], "snapshot_id": snap["snapshot_id"], "prev": prev_snap,
                                    "occurred_at": snap["captured_at"]}
        self.tracks += new_tracks
        for c in doc["cards"]:
            mp.setdefault(c["note_id"], None)
        self.matching[snap["snapshot_id"]] = mp
        self.prev_snap = snap["snapshot_id"]

    def apply_match(self, snap, prev_snap, tr, n, emb, dt, match, conf, low):
        p = self.p
        col = n["column_id"]
        col_ok = n.get("column_confidence", 1.0) >= p["col_conf_min"]
        prm = tr.pop("pending_rm", None)
        if prm:                                       # เคยเสนอ REMOVED ไว้ แต่ใบนี้กลับมาแล้ว -> ล้มล้าง ไม่ใช่ RESTORED
            self.emit(snap, prev_snap, "REMOVED", tr, None, supersedes=prm["event_id"], from_column_id=tr["column"],
                      text_before=tr["text"], match=match, confidence=0.0, status="rejected",
                      recorded_at=snap["captured_at"], snapshot_id=prm["snapshot_id"],
                      prev_snapshot_id=prm["prev"], occurred_at=prm["occurred_at"])
        was_removed = tr["state"] == "removed"
        pend = tr["pending"]
        moved = False
        if was_removed:
            self.emit(snap, prev_snap, "RESTORED", tr, n, to_column_id=col, text_after=n["text"],
                      color=n["color"]["name"], match=match, confidence=conf,
                      status="proposed" if low else "applied")
            tr["column"] = col or tr["column"]
        elif pend is not None:
            # มี MOVED ที่รอยืนยันค้างอยู่ -> ดูว่าภาพนี้ยืนยันหรือล้มล้าง
            orig = dict(snapshot_id=pend["snapshot_id"], prev_snapshot_id=pend["prev"],
                        occurred_at=pend["occurred_at"], note_id=pend["note_id"])
            if col == pend["to"]:
                self.emit(snap, prev_snap, "MOVED", tr, n, supersedes=pend["event_id"],
                          from_column_id=pend["from"], to_column_id=pend["to"], match=match,
                          confidence=conf, status="applied", recorded_at=snap["captured_at"], **orig)
            elif col == pend["from"]:
                self.emit(snap, prev_snap, "MOVED", tr, n, supersedes=pend["event_id"],
                          from_column_id=pend["from"], to_column_id=pend["to"], match=match,
                          confidence=0.0, status="rejected", recorded_at=snap["captured_at"], **orig)
                tr["column"] = pend["from"]
            tr["pending"] = None
            if col not in (pend["to"], pend["from"]) and col and col != tr["column"]:
                moved = True
        elif col and col != tr["column"] and tr.get("col_unsure") and col_ok:
            tr["column"] = col        # คอลัมน์เดิมมาจากการอ่านที่ไม่มั่นใจ -> ถือว่าแก้ค่าเดิม ไม่ใช่การย้าย
            tr["col_fix"] = col       # ต้องบอกงาน 3 ผ่าน matches[].column_id (ไม่มี event เพราะไม่ใช่การย้าย)
        elif col and col != tr["column"]:
            moved = True
        if moved:
            ok = col_ok and not low
            e = self.emit(snap, prev_snap, "MOVED", tr, n, from_column_id=tr["column"], to_column_id=col,
                          match=match, confidence=min(conf, n.get("column_confidence", 1.0)),
                          status="applied" if ok else "proposed")
            if not ok:
                tr["pending"] = {"event_id": e["event_id"], "from": tr["column"], "to": col,
                                 "snapshot_id": snap["snapshot_id"], "prev": prev_snap,
                                 "occurred_at": snap["captured_at"], "note_id": n["note_id"]}
            tr["column"] = col
        # ข้อความ
        occluded = "occluded" in n.get("flags", [])
        refs = [r for r, _ in tr["readings"]] if p["hist"] else [tr["text"]]
        ratio = min(lev(r, n["text"]) / max(len(r), len(n["text"]), 1) for r in refs)   # ใกล้กับการอ่านครั้งไหนก็ถือว่าเหมือน
        noise = ((1 - n["text_confidence"]) + (1 - tr["text_conf"])) / 2.2   # ประมาณ CER จากความมั่นใจ
        reliable = not occluded and n["text_confidence"] >= p["edit_min_conf"] and bool(n["text"].strip())
        edited = reliable and (ratio > p["edit_ratio"] + noise or (p["word_edit"] and word_edit(tr["text"], n["text"])))
        if edited:
            self.emit(snap, prev_snap, "EDITED", tr, n, from_column_id=tr["column"], to_column_id=tr["column"],
                      text_before=tr["text"], text_after=n["text"], match=match,
                      confidence=min(conf, n["text_confidence"]),
                      status="proposed" if low else "applied")
            tr["text"], tr["text_conf"] = n["text"], n["text_confidence"]
            tr["readings"] = [(n["text"], n["text_confidence"])]
        elif not occluded:
            if p["hist"]:
                tr["readings"] = (tr["readings"] + [(n["text"], n["text_confidence"])])[-5:]
                best = max(reversed(tr["readings"]), key=lambda r: r[1])      # ใช้ข้อความที่อ่านมั่นใจที่สุด
                tr["text"], tr["text_conf"] = best
            elif n["text_confidence"] > tr["text_conf"] + 0.05:
                tr["text"], tr["text_conf"] = n["text"], n["text_confidence"]
        # อัปเดตสถานะ
        tr["col_unsure"] = not col_ok
        tr["state"], tr["miss"], tr["last_dt"] = "active", 0, dt
        tr["center"], tr["color"], tr["rgb"] = center(n), n["color"]["name"], hex_rgb(n["color"].get("hex"))
        if emb is not None:
            tr["gallery"] = (tr["gallery"] + [emb])[-3:]
