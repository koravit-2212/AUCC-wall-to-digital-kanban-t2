"""ตำแหน่งโฟลเดอร์หลักของโปรเจกต์ (ใช้ร่วมกันทุกสคริปต์ใน tools/) และเพิ่ม src/ เข้า sys.path"""
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
DATA = os.environ.get("KANBAN_DATA") or os.path.join(ROOT, "data", "synthetic")   # ตั้ง KANBAN_DATA เพื่อวัดกับชุดข้อมูลอื่น (เช่น seed อื่น)
SCHEMAS = os.path.join(ROOT, "schemas")
RUNS = os.path.join(ROOT, "runs")
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)
