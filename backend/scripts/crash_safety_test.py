"""اختبار الأمان ضد القتل في نص الترحيل: بنقتل العملية بـkill -9 وهي جوّه الترانزاكشن،
وبعدها بنفتح القاعدة ونتأكد إن مفيش نصف عملية ومفيش قيد غير متوازن.

الشرط اللي بيتأكد: القيد بيتكتب كله أو ما بيتكتبش خالص، والقاعدة بتفضل سليمة.
"""
import os
import shutil
import signal
import subprocess
import sys
import time
from decimal import Decimal

BASE = sys.argv[1] if len(sys.argv) > 1 else "/tmp/roles/db/mam.db"
WORK = "/tmp/roles/db/crash.db"
ROUNDS = int(sys.argv[2]) if len(sys.argv) > 2 else 5

CHILD = r'''
import os, sys, time
from decimal import Decimal
from datetime import date
sys.path.insert(0, "/workspace/mahal/backend")
import app.core.sqlite_compat  # noqa
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import Company
from app.services.ledger import Line, post_entry
db = SessionLocal()
cid = db.scalar(select(Company.id))
entry, _ = post_entry(db, company_id=cid, entry_date=date.today(), source_type="crash_test",
                      source_id=int(sys.argv[1]),
                      lines=[Line("1000", debit=Decimal("1234.56")), Line("4000", credit=Decimal("1234.56"))],
                      memo="اختبار القتل")
db.flush()          # الصفوف اتكتبت جوه الترانزاكشن، لسه ما اتعملش commit
print("READY", flush=True)
time.sleep(30)      # هنا بنتقتل
db.commit()
'''


def db_stats(path):
    import sqlite3
    con = sqlite3.connect(path)
    try:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        entries = con.execute("select count(*) from journal_entries").fetchone()[0]
        lines = con.execute("select count(*) from journal_lines").fetchone()[0]
        unbalanced = con.execute("""
            select count(*) from (
              select e.id from journal_entries e join journal_lines l on l.entry_id = e.id
              group by e.id having sum(l.debit) <> sum(l.credit))""").fetchone()[0]
        orphans = con.execute("""
            select count(*) from journal_lines l left join journal_entries e on e.id = l.entry_id
            where e.id is null""").fetchone()[0]
        crash = con.execute("select count(*) from journal_entries where source_type='crash_test'").fetchone()[0]
        return dict(integrity=integrity, entries=entries, lines=lines, unbalanced=unbalanced,
                    orphans=orphans, crash=crash)
    finally:
        con.close()


def main() -> int:
    if os.path.abspath(BASE) == os.path.abspath(WORK):
        raise SystemExit("لازم نسخة، مش الأصل")
    shutil.copyfile(BASE, WORK)
    before = db_stats(WORK)
    print("قبل: قيود", before["entries"], "· سطور", before["lines"], "· سلامة", before["integrity"])
    ok = True
    for i in range(1, ROUNDS + 1):
        env = dict(os.environ, DATABASE_URL="sqlite:///" + os.path.abspath(WORK),
                   PYTHONPATH="/workspace/mahal/backend")
        p = subprocess.Popen([sys.executable, "-c", CHILD, str(i)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, env=env)
        line = p.stdout.readline().strip()
        if line != "READY":
            print("FAIL: العملية ما وصلتش لمرحلة الحفظ —", line, p.stderr.read()[-300:] if p.stderr else "")
            p.kill()
            ok = False
            break
        os.kill(p.pid, signal.SIGKILL)   # قتل فوري في نص الترحيل
        p.wait()
        st = db_stats(WORK)
        clean = (st["integrity"] == "ok" and st["unbalanced"] == 0 and st["orphans"] == 0
                 and st["entries"] == before["entries"] and st["lines"] == before["lines"] and st["crash"] == 0)
        print(f"جولة {i}: سلامة {st['integrity']} · قيود {st['entries']} · سطور {st['lines']} · "
              f"غير متوازن {st['unbalanced']} · سطور يتيمة {st['orphans']} · أثر القتل {st['crash']} · "
              + ("سليم" if clean else "فيه أثر"))
        ok = ok and clean
    print("النتيجة:", "نجح" if ok else "فشل")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
