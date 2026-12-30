"""بوابة التسليم: لازم ملفات التحديث تكون النسخة المصلّحة قبل أي شجرة بتتبعت.

بيتشغّل من جذر الشجرة:  python sale-kit/update-package/check_updater.py .
كود الخروج 0 = تمام، 1 = مبنبعتش الشجرة.

اللي بيتأكد منه:
- files_copy.py: reconfigure لـUTF-8، وfallback ASCII في say()، ومفيش نص عربي في الطباعة.
- update.ps1: PYTHONIOENCODING=utf-8 و PYTHONUTF8=1 قبل نداءات النسخ.
من غير كده التحديث بيقع على ويندوز عند [5/6] بـUnicodeEncodeError.
"""
import sys
from pathlib import Path
here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else here.parent.parent
pkg = here if (here / "files_copy.py").exists() else (root / "sale-kit/update-package")
fc = (pkg / "files_copy.py").read_text(encoding="utf-8")
ps = (pkg / "update.ps1").read_text(encoding="utf-8")
checks = {
    "files_copy.py reconfigure utf-8": 'reconfigure(encoding="utf-8"' in fc,
    "files_copy.py ascii fallback": 'msg.encode("ascii", "replace")' in fc,
    "files_copy.py no arabic console text": not any(
        ("\u0600" <= ch <= "\u06ff") for line in fc.splitlines() if "say(" in line and not line.strip().startswith("#")
        for ch in line.split("say(", 1)[-1][:200]),
    "update.ps1 PYTHONIOENCODING": "PYTHONIOENCODING" in ps,
    "update.ps1 PYTHONUTF8": "PYTHONUTF8" in ps,
}
for k, v in checks.items():
    print(("PASS " if v else "FAIL ") + k)
sys.exit(0 if all(checks.values()) else 1)
