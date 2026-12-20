"""เทสต์ต้องใช้ชุดข้อมูลจำลองเดิมเสมอ ไม่ให้ตัวแปร KANBAN_DATA (ที่ตั้งไว้ทดลองชุดอื่น) มาทำให้ผลเปลี่ยน"""
import os

os.environ.pop("KANBAN_DATA", None)
