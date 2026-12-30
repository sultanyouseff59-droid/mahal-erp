"""مسودة قيد يدوي بيعتمدها سوبر يوزر (نفس المنشئ) — لإظهار ملاحظة التدقيق في الشاشة."""
import json, urllib.request, sqlite3
API = "http://127.0.0.1:8948/api/v1"
def call(path, body=None, tok=None, method=None):
    data = json.dumps(body).encode() if body is not None else None
    h = {"content-type": "application/json"}
    if tok: h["authorization"] = "Bearer " + tok
    req = urllib.request.Request(API + path, data=data, headers=h, method=method or ("POST" if data else "GET"))
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as e:
        return {"_err": e.code, "_body": e.read().decode()[:200]}

tok = json.load(urllib.request.urlopen(urllib.request.Request(API + "/auth/login",
    data="username=admin&password=ChangeMe123!".encode(),
    headers={"content-type": "application/x-www-form-urlencoded"})))["access_token"]
d = call("/accounting/drafts", {"entry_date": "2026-12-28", "memo": "تسوية عهدة الكاشير — فرق تقفيل يومي",
    "lines": [{"account": "6900", "debit": "1250"}, {"account": "1000", "credit": "1250"}]}, tok)
print("draft", d.get("id"), d.get("status_ar"), d.get("_err"))
a = call(f"/accounting/drafts/{d['id']}/approve", {}, tok)
print("approve", a.get("status"), a.get("status_ar"), a.get("entry_number"), a.get("note"), a.get("_err"))
c = sqlite3.connect("/tmp/db348.db")
print("audit:", [r for r in c.execute("select action, entity, after from audit_logs where entity='journal_drafts' order by id desc limit 2")])
print("entries:", c.execute("select count(*) from journal_entries").fetchone())
