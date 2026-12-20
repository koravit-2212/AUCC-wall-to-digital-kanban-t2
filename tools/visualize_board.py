#!/usr/bin/env python3
"""
visualize_board.py  สร้าง board_viewer.html ดูกระดานทีละวัน เทียบเฉลยกับผลของ matcher.py

  python tools/visualize_board.py       -> runs/board_viewer.html (เปิดด้วยเบราว์เซอร์ได้เลย ไม่ต้องต่อเน็ต)
  python tools/visualize_board.py --thr 0.55 --grace 1 ...   (พารามิเตอร์ส่งต่อให้ matcher เหมือน matcher.py)

ข้อมูลจริงจาก T1 (หลังรัน build_real_eval.py แล้ว):
  python tools/visualize_board.py --data data/real_prj05 --emb-root data/t1_norm/prj05 --variants t1 --out runs/viewer_prj05.html

ในหน้าเว็บมี 3 ส่วนต่อวัน
  1) สิ่งที่ระบบเห็น: note ตามตำแหน่งจริงบนกระดาน (card list จากงาน 1 ไม่มี ID)
  2) เฉลย  vs  ผลของระบบ: card อยู่คอลัมน์ไหน เส้นขอบเขียว = ตรง, แดง = ผิด, ส้ม = รอ/ถูกบัง
  3) event ของวันนั้น: เฉลย ✓ ระบบออกถูก / ✗ ระบบพลาด / + ระบบออกเกิน
"""
import argparse
import collections
import json
import os

from _paths import DATA, RUNS  # noqa: E402
from temporal_sync.config import DEFAULTS  # noqa: E402
from temporal_sync.io_loader import load_docs  # noqa: E402
from temporal_sync.matcher import Matcher  # noqa: E402

root = DATA
emb_root = None          # โฟลเดอร์ที่มี emb/ (ถ้าไม่ระบุใช้เท่ากับ root)
VARIANTS = ["cer00", "cer05", "cer10", "cer20"]
TOL = 2


def jl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def blame_of(verdict, t, ts, g, obs, label):
    """card ที่ผิดนี้ผิดเพราะข้อมูลเข้าจากงาน 1 (T1) หรือเพราะตัวจับคู่ของงาน 2 (คืน (ผู้รับผิดชอบ, เหตุผล) หรือ (None, None) ถ้าไม่ผิด)
    ใช้การเทียบ 'สิ่งที่ T1 ส่งมา' กับเฉลย: ถ้าข้อมูลเข้าผิดอยู่แล้ว = T1  ถ้าข้อมูลเข้าถูกแต่ผลผิด = งาน 2"""
    if verdict in ("ok", "hidden_ok", "wait"):
        return None, None
    mine = next((o for o in obs if o["card"] == t["card_id"]), None)          # note วันนี้ที่ระบบจับคู่กับ card นี้
    lab = label.get(g) if g else None
    others = [o for o in obs if lab and o["gt"] == lab and o["card"] != t["card_id"]]
    if verdict == "bad_col":
        if mine is None:
            return "งาน 2", "ไม่มี note วันนี้ จึงคงคอลัมน์เดิมไว้"
        if mine["col"] != ts["column_id"]:
            return "T1", f"T1 ส่งคอลัมน์ผิด (บอก {mine['col']} ความมั่นใจ {mine['colconf']}, จริง {ts['column_id']})"
        return "งาน 2", "T1 ส่งคอลัมน์ถูก แต่ระบบเก็บคอลัมน์ผิด"
    if verdict == "bad_extra":
        if mine is not None:
            return "งาน 2", "จับ note ที่ไม่ใช่ card นี้มาต่อให้"
        return "งาน 2", "ตัดสินช้า/ยังไม่ออก REMOVED"
    if verdict == "bad_missing" and not g:
        return "T1", "ไม่มีในเฉลย (น่าจะเป็นวัตถุที่ไม่ใช่การ์ดซึ่ง T1 เคยส่งมา) · ระบบเก็บไว้รอ ไม่เห็นในภาพวันนี้"
    # bad_missing / bad_removed: เฉลยบอกว่ายังอยู่บนกระดาน
    if others:
        return "งาน 2", "มี note ของใบนี้ แต่ระบบจับไปเป็น card อื่น"
    return "T1", "T1 ไม่ส่ง note ของใบนี้มาในภาพนี้ (ตรวจจับไม่เจอ)"


def build(v, params):
    order_info = json.load(open(os.path.join(root, "snapshots.json"), encoding="utf-8"))
    order = [s["snapshot_id"] for s in order_info]
    idx = {s: i for i, s in enumerate(order)}
    docs = load_docs(os.path.join(root, "variants", v, "card-lists"))
    truth_m = json.load(open(os.path.join(root, "variants", v, "truth_matching.json"), encoding="utf-8"))
    gt_state = {s: {c["gt_card_id"]: c for c in json.load(open(
        os.path.join(root, "ground_truth", "snapshots", s + ".json"), encoding="utf-8"))["cards"]} for s in order}
    truth_ev = jl(os.path.join(root, "ground_truth", "events.jsonl"))
    label = {t["gt_card_id"]: t["label"] for t in truth_ev}

    m = Matcher(emb_root or root, dict(params))
    states = []
    for doc in docs:
        m.run([doc])
        states.append([dict(card_id=t["card_id"], state=t["state"], column=t["column"], text=t["text"],
                            color=t["color"], miss=t["miss"]) for t in m.tracks])

    # card_id -> gt (เสียงข้างมาก) ใช้กับ card ที่ไม่มี note ในภาพนั้น
    vote = collections.defaultdict(collections.Counter)
    for s in order:
        for note, g in truth_m[s].items():
            c = m.matching[s].get(note)
            if g and c:
                vote[c][g] += 1
    c2g = {c: x.most_common(1)[0][0] for c, x in vote.items()}

    replaced = {e["supersedes"] for e in m.events if e.get("supersedes")}
    pred = [dict(e=e, si=idx[e["snapshot_id"]], gt=c2g.get(e["card_id"]), used=False) for e in m.events
            if e["event_id"] not in replaced and e["status"] != "rejected" and idx[e["snapshot_id"]] > 0]
    for t in truth_ev:
        t["si"], t["hit"] = idx[t["snapshot_id"]], None
        if t["si"] == 0:
            continue
        for p in pred:
            if p["used"] or p["gt"] != t["gt_card_id"] or p["e"]["type"] != t["type"]:
                continue
            d = p["si"] - t["si"]
            ok = (0 <= d <= TOL) if t["type"] == "REMOVED" else d == 0
            if ok and t["type"] in ("MOVED", "RESTORED", "NEW") and p["e"]["to_column_id"] != t["to_column_id"]:
                ok = False
            if ok:
                p["used"], t["hit"] = True, p
                break

    rejected = {(e["snapshot_id"], c2g.get(e["card_id"]), e["type"]) for e in m.events if e["status"] == "rejected"}
    snaps, tot = [], dict(ok=0, miss=0, extra=0, t1=0, t2=0)
    for k, s in enumerate(order):
        nm, tmap = m.matching[s], truth_m[s]
        now = {c: tmap[n] for n, c in nm.items() if c and tmap.get(n)}
        obs = []
        for c in docs[k]["cards"]:
            cid, g = nm.get(c["note_id"]), tmap.get(c["note_id"])
            obs.append(dict(note=c["note_id"], bbox=c["bbox"], rot=c.get("rotation_deg", 0),
                            color=c["color"]["name"], hex=c["color"].get("hex"), text=c["text"],
                            raw=c.get("text_raw"), flags=c.get("flags", []), col=c["column_id"],
                            colconf=c.get("column_confidence"), det=c["detection_confidence"],
                            card=cid, gt=label.get(g) if g else None))
        gs = gt_state[s]
        today_t = collections.defaultdict(list)
        for t in truth_ev:
            if t["si"] == k:
                today_t[t["gt_card_id"]].append(t["type"])
        today_s = collections.defaultdict(list)
        for p in pred:
            if p["si"] == k and p["gt"]:
                today_s[p["gt"]].append(p["e"]["type"] + ("?" if p["e"]["status"] == "proposed" else ""))
        truth_chips = [dict(id=g, label=c["label"], text=c["text"], color=c["color"], col=c["column_id"],
                            on=c["on_wall"], vis=c["visible"], tags=c["tags"], today=today_t.get(g, []))
                       for g, c in gs.items()]
        seen_gt, sys_chips = set(), []
        for t in states[k]:
            g = now.get(t["card_id"]) or c2g.get(t["card_id"])
            ts = gs.get(g)
            if t["state"] == "removed":
                verdict = "ok" if ts and not ts["on_wall"] else "bad_removed"
            elif t["state"] == "missing":
                if ts and ts["on_wall"] and not ts["visible"]:
                    verdict = "hidden_ok"
                elif ts and not ts["on_wall"]:
                    verdict = "wait"
                else:
                    verdict = "bad_missing"
            else:
                if ts and ts["on_wall"] and ts["column_id"] == t["column"]:
                    verdict = "ok"
                elif ts and ts["on_wall"]:
                    verdict = "bad_col"
                else:
                    verdict = "bad_extra"
            if t["state"] != "removed" and g:
                seen_gt.add(g)
            blame, why = blame_of(verdict, t, ts, g, obs, label)
            if blame:
                tot["t1" if blame == "T1" else "t2"] += 1
            sys_chips.append(dict(card=t["card_id"], gt=label.get(g) if g else None, text=t["text"],
                                  color=t["color"], col=t["column"], state=t["state"], verdict=verdict,
                                  blame=blame, why=why, today=today_s.get(g, []) if g else []))
        unknown = [dict(label=c["label"], text=c["text"], col=c["column_id"]) for g, c in gs.items()
                   if c["on_wall"] and g not in seen_gt]
        ev_rows = []
        for t in truth_ev:
            if t["si"] != k or k == 0:
                continue
            row = dict(type=t["type"], label=t["label"], frm=t["from_column_id"], to=t["to_column_id"],
                       before=t["text_before"], after=t["text_after"], tags=t["tags"], hit=bool(t["hit"]),
                       prop=bool(t["hit"] and t["hit"]["e"]["status"] == "proposed"),
                       rej=(t["snapshot_id"], t["gt_card_id"], t["type"]) in rejected)
            ev_rows.append(row)
            tot["ok" if t["hit"] else "miss"] += 1
        extra = [dict(type=p["e"]["type"], label=label.get(p["gt"], "?"), to=p["e"]["to_column_id"],
                      status=p["e"]["status"]) for p in pred if p["si"] == k and not p["used"]]
        tot["extra"] += len(extra)
        info = order_info[k]
        snaps.append(dict(date=s[5:15], gap=info["gap_days"], cond=info["condition"], obs=obs,
                          truth=truth_chips, sys=sys_chips, unknown=unknown, events=ev_rows, extra=extra))
    return dict(snaps=snaps, total=tot)


HTML = r"""<!doctype html>
<html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kanban Temporal Sync viewer</title>
<style>
:root{--bg:#f6f5f1;--fg:#222;--mut:#777;--card:#fff;--line:#d8d6cf;--ok:#2e9e4f;--bad:#d33;--wait:#e08a00}
@media(prefers-color-scheme:dark){:root{--bg:#1d1d1b;--fg:#eee;--mut:#aaa;--card:#2a2a27;--line:#444}}
body{margin:0;font:14px/1.4 system-ui,"Noto Sans Thai",sans-serif;background:var(--bg);color:var(--fg)}
header{position:sticky;top:0;z-index:5;background:var(--card);border-bottom:1px solid var(--line);padding:10px 16px}
header .row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
button,select{font:inherit;padding:4px 10px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);cursor:pointer}
input[type=range]{flex:1;min-width:200px}
main{padding:12px 16px;max-width:1500px;margin:auto}
h3{margin:18px 0 6px;font-size:15px}
.sub{color:var(--mut);font-size:12px}
.obs{position:relative;width:100%;aspect-ratio:2.2/1;border:1px solid var(--line);border-radius:8px;background:var(--card);overflow:hidden}
.obs .colline{position:absolute;top:0;bottom:0;border-left:1px dashed var(--line)}
.obs .colname{position:absolute;top:2px;font-size:11px;color:var(--mut);padding-left:4px}
.note{position:absolute;box-sizing:border-box;border:1px solid rgba(0,0,0,.25);border-radius:3px;padding:2px 3px;font-size:11px;line-height:1.15;color:#222;overflow:hidden;box-shadow:1px 1px 3px rgba(0,0,0,.2)}
.note.ghost{border:2px dashed var(--bad);background:#fff0!important}
.note.low{outline:2px solid var(--wait)}
.cmp{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:900px){.cmp{grid-template-columns:1fr}}
.board{display:grid;grid-template-columns:repeat(5,1fr);gap:4px}
.col{background:var(--card);border:1px solid var(--line);border-radius:6px;min-height:150px;padding:4px}
.col h4{margin:0 0 4px;font-size:12px;display:flex;justify-content:space-between;color:var(--mut)}
.chip{border:2px solid transparent;border-radius:5px;padding:3px 5px;margin-bottom:4px;font-size:12px;line-height:1.2;color:#222;box-shadow:0 1px 2px rgba(0,0,0,.25)}
.chip small{display:block;font-size:10px;color:#444;opacity:.85}
.chip.ok{border-color:var(--ok);color:#222}.chip.bad{border-color:var(--bad);color:#222}.chip.wait{border-color:var(--wait);border-style:dashed;color:#222}
.chip.hid{border-style:dashed;border-color:var(--wait)}
.badge{display:inline-block;background:#222;color:#fff;border-radius:3px;padding:0 4px;margin-right:3px;font-size:10px}
.badge.p{background:#6a3fb5}
.tray{margin-top:6px;font-size:12px;color:var(--mut)}
.tray .chip{display:inline-block;margin-right:4px;opacity:.7}
table{border-collapse:collapse;width:100%;background:var(--card);border:1px solid var(--line);border-radius:8px;overflow:hidden}
td{padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}
.ok{color:var(--ok)}.miss{color:var(--bad)}.ex{color:var(--wait)}
.legend span{margin-right:12px;font-size:12px}
.sw{display:inline-block;width:12px;height:12px;border:2px solid;border-radius:3px;vertical-align:-2px;margin-right:3px}
</style></head><body>
<header>
 <div class="row">
  <b>Kanban Temporal Sync</b>
  <label>ชุดข้อมูล <select id="var"></select></label>
  <button id="prev">◀</button><input type="range" id="sl" min="0" value="0"><button id="next">▶</button>
  <button id="play">เล่นอัตโนมัติ</button>
  <span id="when"></span>
 </div>
 <div class="row sub" id="sum"></div>
</header>
<main>
 <div class="legend">
  <span><i class="sw" style="border-color:var(--ok)"></i>ตรงเฉลย</span>
  <span><i class="sw" style="border-color:var(--bad)"></i>ผิด (คอลัมน์ต่าง / เกิน / ตัดทิ้งผิด)</span>
  <span><i class="sw" style="border-color:var(--wait);border-style:dashed"></i>ถูกบัง / ระบบกำลังรอ (grace)</span>
  <span><span class="badge">MOVED</span>เกิดขึ้นวันนี้ <span class="badge p">MOVED?</span>ระบบออกเป็น proposed</span>
 </div>
 <h3>① สิ่งที่ระบบเห็นวันนี้ (card list จากงาน 1) <span class="sub">ไม่มี ID, วางตามตำแหน่งจริงบนกระดาน, เอาเมาส์ชี้ดูรายละเอียด</span></h3>
 <div class="obs" id="obs"></div>
 <h3>② card อยู่ไหนบ้าง: เฉลย เทียบกับ ผลของระบบ</h3>
 <div class="cmp">
  <div><div class="sub">เฉลย</div><div id="bt"></div></div>
  <div><div class="sub">ระบบ (สถานะกระดานหลังประมวลผลภาพนี้)</div><div id="bs"></div></div>
 </div>
 <div class="tray" id="unk"></div>
 <h3>③ event ของวันนี้</h3>
 <table id="ev"></table>
</main>
<script>
const D=__DATA__;
const COLS=[["backlog","Backlog"],["todo","To Do"],["doing","Doing"],["review","Review"],["done","Done"]];
const PAL={yellow:"#F7DF5E",pink:"#F4A6C0",blue:"#8EC5F0",green:"#A8E0A0",orange:"#F8B26A",purple:"#C3A6E8",white:"#F4F4EE",other:"#CCCCCC"};
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const $=id=>document.getElementById(id);
let V=Object.keys(D).includes("cer10")?"cer10":Object.keys(D)[0],K=0,timer=null;
const sel=$("var");Object.keys(D).forEach(v=>sel.add(new Option(v,v)));sel.value=V;
sel.onchange=()=>{V=sel.value;K=Math.min(K,D[V].snaps.length-1);setup();render()};
$("sl").oninput=e=>{K=+e.target.value;render()};
$("prev").onclick=()=>{K=Math.max(0,K-1);render()};
$("next").onclick=()=>{K=Math.min(D[V].snaps.length-1,K+1);render()};
$("play").onclick=()=>{if(timer){clearInterval(timer);timer=null;$("play").textContent="เล่นอัตโนมัติ";return}
 $("play").textContent="หยุด";timer=setInterval(()=>{if(K>=D[V].snaps.length-1){K=0}else K++;render()},1600)};
document.onkeydown=e=>{if(e.key==="ArrowRight")$("next").click();if(e.key==="ArrowLeft")$("prev").click()};
function setup(){$("sl").max=D[V].snaps.length-1;$("sl").value=K}
const badges=a=>a.map(t=>`<span class="badge${t.endsWith("?")?" p":""}">${esc(t)}</span>`).join("");
function board(chips,key){ // chips: list with .col
  return `<div class="board">`+COLS.map(([c,n])=>{
    const L=chips.filter(x=>x.col===c);
    return `<div class="col"><h4>${n}<span>${L.length}</span></h4>${L.map(key).join("")}</div>`}).join("")+`</div>`}
function render(){
 setup();const S=D[V].snaps[K],T=D[V].total;
 $("when").textContent=`วันที่ ${S.date}  (ภาพ ${K+1}/${D[V].snaps.length}, ห่างจากภาพก่อน ${S.gap} วัน, แสง: ${S.cond})`;
 $("sum").textContent=`ทั้งชุด ${V}: event ตรงเฉลย ${T.ok}  พลาด ${T.miss}  ระบบออกเกิน ${T.extra}   (ไม่นับภาพแรก)   |   card ที่ผิดทั้งชุด (นับรวมทุกภาพ): เพราะ T1 ${T.t1}  เพราะงาน 2 ${T.t2}`;
 // 1) observed
 let h=COLS.map(([c,n],i)=>(i?`<div class="colline" style="left:${i*20}%"></div>`:"")+`<div class="colname" style="left:${i*20}%">${n}</div>`).join("");
 h+=S.obs.map(o=>{const [x,y,w,hh]=o.bbox,ghost=o.flags.includes("outside_columns"),low=(o.colconf??1)<0.7&&!ghost;
  const tip=`${o.note}  OCR: ${o.raw??o.text}\nสี: ${o.color}  คอลัมน์ที่อ่านได้: ${o.col}${o.colconf!=null?" ("+o.colconf+")":""}\nระบบ: ${o.card??"-"}  เฉลย: ${o.gt??"-"}\nflags: ${o.flags.join(",")||"-"}`;
  return `<div class="note${ghost?" ghost":""}${low?" low":""}" title="${esc(tip)}" style="left:${x*100}%;top:${y*100}%;width:${w*100}%;height:${hh*100}%;background:${o.hex||PAL[o.color]};transform:rotate(${o.rot}deg)">${esc(o.text)}</div>`}).join("");
 $("obs").innerHTML=h;
 // 2) truth vs system
 const T1=S.truth.filter(c=>c.on).sort((a,b)=>a.id<b.id?-1:1);
 $("bt").innerHTML=board(T1,c=>`<div class="chip ${c.vis?"":"hid"}" style="background:${PAL[c.color]}">${badges(c.today)}<br>${esc(c.text)}<small>${esc(c.label)}${c.vis?"":" · ถูกบัง"}${c.tags.includes("duplicate_text")?" · ซ้ำ":""}${c.tags.includes("rewritten_paper")?" · เขียนใหม่":""}</small></div>`)
  +`<div class="tray">ไม่ได้อยู่บนกระดาน: ${S.truth.filter(c=>!c.on).map(c=>`<span class="chip" style="background:${PAL[c.color]}">${esc(c.text)}</span>`).join("")||"-"}</div>`;
 const S1=S.sys.filter(c=>c.state!=="removed").sort((a,b)=>(a.gt||"~"+a.card)<(b.gt||"~"+b.card)?-1:1);
 const cls=v=>v==="ok"?"ok":v==="hidden_ok"?"hid":v==="wait"?"wait":"bad";
 $("bs").innerHTML=board(S1,c=>`<div class="chip ${cls(c.verdict)}" style="background:${PAL[c.color]||PAL.other}">${badges(c.today)}<br>${esc(c.text)}<small>${esc(c.card)} = ${esc(c.gt??"?")}${c.state==="missing"?" · ไม่เจอ (รอ)":""}${c.verdict==="bad_extra"?" · เฉลยบอกไม่ได้อยู่บนกระดาน":""}${c.verdict==="bad_col"?" · คอลัมน์ผิด":""}${c.why?`<br><b>[${esc(c.blame)}]</b> ${esc(c.why)}`:""}</small></div>`)
  +`<div class="tray">ระบบถือว่าถูกดึงออก: ${S.sys.filter(c=>c.state==="removed").map(c=>`<span class="chip ${c.verdict==="ok"?"ok":"bad"}" style="background:${PAL[c.color]||PAL.other}">${esc(c.text)}</span>`).join("")||"-"}</div>`;
 $("unk").innerHTML=S.unknown.length?`<span class="miss">⚠ card ที่เฉลยบอกว่าอยู่บนกระดาน แต่ระบบไม่มี card ที่ตรงกัน: ${S.unknown.map(u=>esc(u.text)+" ("+esc(u.col)+")").join(", ")}</span>`:"";
 // 3) events
 let r="";
 if(K===0)r=`<tr><td>ภาพแรก: card ทุกใบเป็น NEW (ไม่นับในคะแนน)</td></tr>`;
 else{
  r=S.events.map(e=>{
   const d=e.type==="MOVED"?`${esc(e.frm)} → ${esc(e.to)}`:e.type==="EDITED"?`«${esc(e.before)}» → «${esc(e.after)}»`:e.type==="NEW"?`ใน ${esc(e.to)}  «${esc(e.after)}»`:e.type==="REMOVED"?`จาก ${esc(e.frm)}`:`กลับมาที่ ${esc(e.to)}`;
   return `<tr><td class="${e.hit?"ok":"miss"}">${e.hit?"✓":"✗"}</td><td><b>${e.type}</b></td><td>${esc(e.label)}</td><td>${d}</td><td class="sub">${e.hit?(e.prop?"ระบบออกเป็น proposed":"ระบบออกตรง"):(e.rej?"ระบบเคยออกเป็น proposed แต่ถูกล้มล้าง (rejected) ในภาพถัดไป":"ระบบไม่ได้ออก")}${e.tags.length?" · "+esc(e.tags.join(", ")):""}</td></tr>`}).join("");
  r+=S.extra.map(e=>`<tr><td class="ex">+</td><td><b>${e.type}</b></td><td>${esc(e.label)}</td><td>to ${esc(e.to)}</td><td class="sub">ระบบออกเกิน (${e.status})</td></tr>`).join("");
  if(!r)r=`<tr><td class="sub">วันนี้ไม่มีการเปลี่ยนแปลง และระบบไม่ได้ออก event</td></tr>`}
 $("ev").innerHTML=r;
}
setup();render();
</script></body></html>
"""


def main():
    global root, emb_root, VARIANTS
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(RUNS, "board_viewer.html"))
    ap.add_argument("--data", default=DATA, help="โฟลเดอร์ข้อมูล (มี variants/, ground_truth/)")
    ap.add_argument("--emb-root", default=None, help="โฟลเดอร์ที่มี emb/ (ค่าเริ่มต้นเท่ากับ --data)")
    ap.add_argument("--variants", default=",".join(VARIANTS), help="ชื่อ variant คั่นด้วยจุลภาค")
    for k, val in DEFAULTS.items():
        ap.add_argument("--" + k, type=type(val), default=val)
    a = ap.parse_args()
    root, emb_root, VARIANTS = a.data, a.emb_root, a.variants.split(",")
    params = {k: getattr(a, k) for k in DEFAULTS}
    data = {v: build(v, params) for v in VARIANTS}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":"))))
    for v in VARIANTS:
        t = data[v]["total"]
        print(f"{v}: ตรงเฉลย {t['ok']}  พลาด {t['miss']}  ออกเกิน {t['extra']}")
    print("->", a.out)


if __name__ == "__main__":
    main()
