#!/usr/bin/env python3
"""รันตัวจับคู่:  python tools/run_matcher.py --cards <โฟลเดอร์ card-list> --root <โฟลเดอร์ embedding> --out <ผลลัพธ์>
(ดูตัวเลือกทั้งหมดด้วย --help)
python tools/run_matcher.py --cards <...> --root <...> --out  --config """
import _paths  # noqa: F401  (เพิ่ม src/ เข้า sys.path)
from temporal_sync.cli import main

if __name__ == "__main__":
    main()
