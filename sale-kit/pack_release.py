"""يبني باكدجين من الشجرة: أبديت اللابتوب + نسخة المعرض النضيفة.

بيشتغل على لينكس وويندوز (بايثون ستاندرد لايبراري بس، من غير zip/tar/rsync)، ومحتاج
`next build` يكون خلص قبل ما يتشغّل. مفيش أي ملف بيانات جوه أي باكدج، والقاعدة:
- الأبديت: UPDATE.cmd + update.ps1 + اقرأني-التحديث.txt + update/{resources,version}
- المعرض: resources/{web,backend,app} + profile.txt + Mahal.ico + README-first.txt + version
  (مفيش START.cmd: البرنامج بيفتح من الأيقونة/الملف التنفيذي على طول، من غير شباك أسود)

الاستخدام: python sale-kit/pack_release.py v10.12.53-r213 [--out /tmp]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKIP_DIRS = {"__pycache__", ".pytest_cache", "backups", "node_modules/.cache"}
SKIP_FILES = {".db", ".db-wal", ".db-shm", ".pyc", ".pyo"}


def _skip(path: Path) -> bool:
    if path.name in SKIP_DIRS:
        return True
    return path.suffix in SKIP_FILES


def _copy_tree(src: Path, dst: Path) -> None:
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = Path(root).relative_to(src)
        target = dst / rel
        target.mkdir(parents=True, exist_ok=True)
        for name in files:
            f = Path(root) / name
            if _skip(f):
                continue
            shutil.copy2(f, target / name)


def _zip_dir(root: Path, out: Path, extra_prefix: str | None = None) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for base, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                f = Path(base) / name
                if _skip(f):
                    continue
                arc = f.relative_to(root).as_posix()
                if extra_prefix:
                    arc = f"{extra_prefix}/{arc}"
                z.write(f, arc)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _need(path: Path, what: str) -> Path:
    if not path.exists():
        raise SystemExit(f"مفيش {what}: {path} — شغّل next build الأول")
    return path


def _stamp_and_check(version: str) -> None:
    """رقم النسخة مصدر واحد: بيتكتب في src/lib/build.ts قبل الباكدج، والبيلد لازم يكون فيه.

    من غير كده الباكدج بيطلع برقم قديم على شاشة صاحب المعرض وهو فاكر إن التحديث ما نزلش.
    """
    import re
    build_ts = REPO / "src" / "lib" / "build.ts"
    text = build_ts.read_text(encoding="utf-8")
    new, n = re.subn(r'BUILD\s*=\s*"[^"]*"', f'BUILD = "{version}"', text)
    if n == 0:
        raise SystemExit("مفيش BUILD في src/lib/build.ts — مش هقدر أختم رقم النسخة.")
    if new != text:
        build_ts.write_text(new, encoding="utf-8")
    bundle = REPO / ".next"
    if not bundle.is_dir():
        raise SystemExit("مفيش .next — اعمل next build بعد ختم الرقم، وبعدها شغّل الباكدج.")
    hit = 0
    stale = set()
    for f in bundle.rglob("*"):
        if not f.is_file() or f.suffix not in (".js", ".html", ".json"):
            continue
        if "standalone" in f.parts or "node_modules" in f.parts or "cache" in f.parts:
            continue
        try:
            txt = f.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if version in txt:
            hit += 1
        for m in re.finditer(r"v\d+\.\d+\.\d+-r\d+[a-z]?", txt):
            if m.group(0) != version:
                stale.add(m.group(0))
    if not hit:
        raise SystemExit(f"البيلد مش حامل الرقم {version} — شغّل next build بعد ختم الرقم وبعدها ابني الباكدج.")
    if stale:
        raise SystemExit(f"البيلد لسه فيه أرقام قديمة: {', '.join(sorted(stale))} — rebuild الأول.")


def build(version: str, out_dir: Path) -> list[Path]:
    web_src = _need(REPO / ".next" / "standalone", "بناء الويب (.next/standalone)")
    static_src = _need(REPO / ".next" / "static", "ملفات .next/static")
    backend_src = _need(REPO / "backend", "مجلد الباك اند")
    shell_src = _need(REPO / "desktop-shell" / "main-win.js", "شِل ويندوز")
    kit = REPO / "sale-kit"
    upd_kit = kit / "update-package"
    # الاقرأني بيتولد من رقم النسخة آليًا (sale-kit/release_notes.py) — مفيش نسخة مكتوبة بإيد.
    import sys as _sys
    _sys.path.insert(0, str(kit))
    import release_notes  # noqa: E402

    _stamp_and_check(version)
    work = out_dir / f"build-{version}"
    if work.exists():
        shutil.rmtree(work)
    rel = work / "rel"
    web = rel / "resources" / "web"
    _copy_tree(web_src, web)
    _copy_tree(static_src, web / ".next" / "static")
    if (REPO / "public").exists():
        _copy_tree(REPO / "public", web / "public")
    _copy_tree(backend_src, rel / "resources" / "backend")
    (rel / "resources" / "app").mkdir(parents=True, exist_ok=True)
    shutil.copy2(shell_src, rel / "resources" / "app" / "main.js")
    # وضع الجهاز (خادم/عميل): الملفات اللي الشل بيقراها جنبه في resources/app
    for extra in ("mode.js", "client-offline.html", "client-setup.html", "client-choice.html"):
        src_extra = REPO / "desktop-shell" / extra
        if src_extra.exists():
            shutil.copy2(src_extra, rel / "resources" / "app" / extra)
    # بوابة: أي صفحة الشل بيفتحها بـloadFile لازم تكون جوه الباكدج.
    # client-choice.html كان بيتنادى وهو مش متشحن، فأول تشغيل كان بيقف على شباك أسود.
    import re as _re
    _shell_text = (rel / "resources" / "app" / "main.js").read_text(encoding="utf-8")
    _missing = [n for n in set(_re.findall(r'loadFile\(path\.join\(__dirname,\s*"([^"]+)"\)', _shell_text))
                if not (rel / "resources" / "app" / n).exists()]
    if _missing:
        raise SystemExit("pack_release: صفحات الشل دي مش موجودة في الباكدج: " + ", ".join(sorted(_missing)))

    # أداة تغيير نوع النشاط: بتتنقل مع البرنامج في المكانين، ومكانها برّه الشاشات
    tools_src = REPO / "desktop-shell" / "tools"
    tool_cmd = tools_src / "تغيير-نوع-النشاط.cmd"
    reset_cmd = tools_src / "اعادة-اختيار-النشاط.cmd"
    if tools_src.exists():
        _copy_tree(tools_src, rel / "resources" / "app" / "tools")

    # ---- أبديت اللابتوب
    upd = work / "update-pkg"
    (upd / "update").mkdir(parents=True, exist_ok=True)
    shutil.copy2(upd_kit / "UPDATE.cmd", upd / "UPDATE.cmd")
    shutil.copy2(upd_kit / "update.ps1", upd / "update.ps1")
    # مسار الرجوع: ملف واحد على الديسكتوب يرجّع web و backend القديمين من غير ما يلمس البيانات
    for extra in ("ROLLBACK.cmd", "rollback.ps1"):
        if (upd_kit / extra).exists():
            shutil.copy2(upd_kit / extra, upd / extra)
    (upd / "اقرأني-التحديث.txt").write_text(release_notes.render(version), encoding="utf-8")
    # محرّك النسخ الصبور: بيتنقل مع التحديث، update.ps1 بينده عليه
    if (upd_kit / "files_copy.py").exists():
        shutil.copy2(upd_kit / "files_copy.py", upd / "update" / "files_copy.py")
    if (upd_kit / "rollback_copy.py").exists():
        shutil.copy2(upd_kit / "rollback_copy.py", upd / "update" / "rollback_copy.py")
    _copy_tree(rel / "resources" / "web", upd / "update" / "resources" / "web")
    _copy_tree(rel / "resources" / "backend", upd / "update" / "resources" / "backend")
    _copy_tree(rel / "resources" / "app", upd / "update" / "resources" / "app")
    (upd / "update" / "version").write_text(version, encoding="utf-8")
    # الأيقونة بتتنقل مع التحديث كمان: الاختصار على الديسكتوب بياخد أيقونة ماهال
    ico = REPO / "public" / "brand" / "mahal.ico"
    if ico.exists():
        shutil.copy2(ico, upd / "update" / "Mahal.ico")
    if tool_cmd.exists():
        shutil.copy2(tool_cmd, upd / tool_cmd.name)
    if reset_cmd.exists():
        shutil.copy2(reset_cmd, upd / reset_cmd.name)
    update_zip = out_dir / f"Mahal-Update-{version}.zip"
    _zip_dir(upd, update_zip)

    # ---- نسخة المعرض النضيفة
    clean = work / "clean-pkg"
    clean.mkdir(parents=True, exist_ok=True)
    _copy_tree(rel / "resources", clean / "resources")
    # النسخة النضيفة بتتعرف من ملف profile.txt (مجلد بيانات لوحده) — من غير أي سكربت تشغيل
    shutil.copy2(kit / "profile.txt", clean / "profile.txt")
    # نشاط البناء: البرنامج بيتسلّم بنشاطه من أول تشغيل، من غير أي اختيار جوه البرنامج
    if (kit / "activity.txt").exists():
        shutil.copy2(kit / "activity.txt", clean / "activity.txt")
    ico = REPO / "public" / "brand" / "mahal.ico"
    if ico.exists():
        shutil.copy2(ico, clean / "Mahal.ico")
    if (kit / "README-first.txt").exists():
        # نفس القاعدة: رقم النسخة بيتكتب آليًا من النسخة اللي بتتبني
        (clean / "README-first.txt").write_text(
            release_notes.first_readme((kit / "README-first.txt").read_text(encoding="utf-8"), version),
            encoding="utf-8")
    (clean / "version").write_text(version, encoding="utf-8")
    if tool_cmd.exists():
        shutil.copy2(tool_cmd, clean / tool_cmd.name)
    if reset_cmd.exists():
        shutil.copy2(reset_cmd, clean / reset_cmd.name)
    clean_zip = out_dir / f"Mahal-Clean-Showroom-{version}.zip"
    _zip_dir(clean, clean_zip)

    return [update_zip, clean_zip]


def type_gate() -> None:
    """بوابة الأنواع: أي اسم مش متعرّف أو خطأ نوع بيوقف الباكدج.

    ٤ شاشات وصلت لصاحب المعرض بترمي error boundary لأن الفحص ده كان متعطّل في البيلد.
    لو node_modules موجودة بنشغّل tsc --noEmit، ولو رجّع أي خطأ مفيش باكدج.
    """
    if not (REPO / "node_modules" / ".bin" / "tsc").exists() and not (REPO / "node_modules" / "typescript").exists():
        print("type-gate: SKIP (مفيش typescript مثبّت)")
        return
    exe = REPO / "node_modules" / ".bin" / "tsc"
    cmd = [str(exe), "--noEmit"] if exe.exists() else ["npx", "tsc", "--noEmit"]
    res = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True)
    if res.returncode != 0:
        print((res.stdout or "")[-4000:])
        raise SystemExit("type-gate: FAIL — فيه أخطاء أنواع، مفيش باكدج")
    print("type-gate: PASS (tsc --noEmit نضيف)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("version")
    ap.add_argument("--out", default=str(Path(os.environ.get("TEMP", "/tmp")) / "mahal-pkg"))
    ap.add_argument("--skip-type-gate", action="store_true")
    args = ap.parse_args()
    if not args.skip_type_gate:
        type_gate()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = build(args.version, out_dir)
    for z in zips:
        print(f"{z} size={z.stat().st_size} sha256={_sha256(z)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
