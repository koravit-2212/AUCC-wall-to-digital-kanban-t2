#!/usr/bin/env python3
"""
normalize_t1.py  จัดผลของงาน 1 (out/card-list + out/emb) ให้พร้อมใช้กับงาน 2
  - ตั้ง snapshot_id = snap-2026-12-DD-<proj>  captured_at = 2026-12-DD 09:00  project_id/board_id ตามโปรเจกต์
  - เรียงวันจากเลข "dayN" ในชื่อไฟล์ (ไม่ใช่ลำดับตัวอักษร)  คัดลอก .npy ไปไว้ตามชื่อใหม่ แล้วแก้ embedding.uri
  python tools/normalize_t1.py --t1-out out --map Project2=prj02 --map Project5=prj05 --out data/t1_norm
ผล: <out>/<proj>/card-list/*.json และ <out>/<proj>/emb/<snapshot_id>/n-xxx.npy  (ใช้ <out>/<proj> เป็น --emb-root)
"""
import argparse, glob, json, os, re, shutil

ap = argparse.ArgumentParser()
ap.add_argument("--t1-out", required=True)
ap.add_argument("--map", action="append", required=True, help="Project2=prj02")
ap.add_argument("--out", required=True)
ap.add_argument("--year-month", default="2026-12")
a = ap.parse_args()
mp = dict(m.split("=") for m in a.map)
n = 0
for p in sorted(glob.glob(os.path.join(a.t1_out, "card-list", "*.json"))):
    m = re.search(r"(Project\d+)\s*day(\d+)", os.path.basename(p), re.I)
    if not m or m.group(1) not in mp:
        print("ข้าม", os.path.basename(p)); continue
    proj, day = mp[m.group(1)], int(m.group(2))
    d = json.load(open(p, encoding="utf-8"))
    old = d["snapshot"]["snapshot_id"]
    sid = f"snap-{a.year_month}-{day:02d}-{proj}"
    s = d["snapshot"]
    s.update(snapshot_id=sid, project_id=proj, board_id=f"board-{proj}", captured_at=f"{a.year_month}-{day:02d}T09:00:00+07:00")
    for k in ("image", "rectified_image"):
        if k in s and s[k].get("uri"):
            s[k]["uri"] = re.sub(re.escape(old), sid, s[k]["uri"])
    base = os.path.join(a.out, proj)
    os.makedirs(os.path.join(base, "card-list"), exist_ok=True)
    for c in d["cards"]:
        e = c.get("embedding") or {}
        if e.get("uri"):
            src = os.path.join(a.t1_out, e["uri"])
            new = f"emb/{sid}/{c['note_id']}.npy"
            os.makedirs(os.path.dirname(os.path.join(base, new)), exist_ok=True)
            shutil.copyfile(src, os.path.join(base, new))
            e["uri"] = new
        if c.get("crop_uri"):
            c["crop_uri"] = c["crop_uri"].replace(old, sid)
    json.dump(d, open(os.path.join(base, "card-list", sid + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n += 1
print(f"แปลง {n} ไฟล์ -> {a.out}")
