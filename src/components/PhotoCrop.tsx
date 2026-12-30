"use client";
/* قص صورة العربية جوه البرنامج: بتفتح الصورة في إطار بمقاس كارت العربية، بتسحبها وبتكبّرها
   بعجلة الماوس أو بالشريط، وبتشوف شكل الكارت بالقص الجديد قبل الحفظ. اللي بيتحفظ هو
   الصورة المقصوصة نفسها (بيتبعت للسيرفر data URL) فالكارت بيطلع مظبوط في القايمة وملف العربية. */
import { useCallback, useEffect, useRef, useState } from "react";
import { Btn, Modal } from "@/components/ui";
import { useApp } from "@/lib/ctx";

const FRAME_W = 420;
const FRAME_H = 280;      // 3:2 — نفس نسبة كارت العربية في القايمة

export default function PhotoCrop({ open, src, onClose, onSave }:
  { open: boolean; src: string | null; onClose: () => void; onSave: (dataUrl: string) => Promise<void> | void }) {
  const { t, toast } = useApp();
  const imgRef = useRef<HTMLImageElement | null>(null);
  const frameRef = useRef<HTMLDivElement | null>(null);
  const drag = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
  const [nat, setNat] = useState({ w: 0, h: 0 });
  const [zoom, setZoom] = useState(1);
  const [off, setOff] = useState({ x: 0, y: 0 });
  const [busy, setBusy] = useState(false);

  const base = nat.w && nat.h ? Math.max(FRAME_W / nat.w, FRAME_H / nat.h) : 1;
  const scale = base * zoom;

  const clamp = useCallback((o: { x: number; y: number }, s: number) => {
    const w = nat.w * s, h = nat.h * s;
    return { x: Math.min(0, Math.max(FRAME_W - w, o.x)), y: Math.min(0, Math.max(FRAME_H - h, o.y)) };
  }, [nat.w, nat.h]);

  useEffect(() => {
    if (!open || !src) return;
    setZoom(1); setNat({ w: 0, h: 0 });
    const img = new Image();
    img.onload = () => {
      const s = Math.max(FRAME_W / img.width, FRAME_H / img.height);
      setNat({ w: img.width, h: img.height });
      setOff({ x: (FRAME_W - img.width * s) / 2, y: (FRAME_H - img.height * s) / 2 });
    };
    img.src = src;
    imgRef.current = img;
  }, [open, src]);

  const setZ = (z: number) => {
    const next = Math.min(3, Math.max(1, z));
    // التكبير حوالين مركز الإطار
    const cx = FRAME_W / 2, cy = FRAME_H / 2;
    const s0 = base * zoom, s1 = base * next;
    const nextOff = { x: cx - ((cx - off.x) / s0) * s1, y: cy - ((cy - off.y) / s0) * s1 };
    setZoom(next);
    setOff(clamp(nextOff, s1));
  };

  const save = async () => {
    if (!nat.w) return;
    const s = scale;
    const sx = -off.x / s, sy = -off.y / s, sw = FRAME_W / s, sh = FRAME_H / s;
    const out = document.createElement("canvas");
    out.width = 1200; out.height = 800;
    const ctx = out.getContext("2d");
    if (!ctx || !imgRef.current) return;
    ctx.drawImage(imgRef.current, sx, sy, sw, sh, 0, 0, out.width, out.height);
    const dataUrl = out.toDataURL("image/jpeg", 0.85);
    setBusy(true);
    try { await onSave(dataUrl); onClose(); }
    catch { toast(t("مقدرتش أحفظ الصورة", "Could not save the photo"), "bad"); }
    finally { setBusy(false); }
  };

  return (
    <Modal open={open} onClose={onClose} title={t("قص صورة العربية", "Crop the car photo")}>
      <div data-photo-crop className="grid gap-3 sm:grid-cols-[420px_210px]">
        <div>
          <div ref={frameRef} data-crop-frame
            style={{ width: FRAME_W, height: FRAME_H }}
            className="relative touch-none overflow-hidden rounded-xl border border-line bg-black"
            onPointerDown={(e) => { drag.current = { x: e.clientX, y: e.clientY, ox: off.x, oy: off.y }; (e.target as HTMLElement).setPointerCapture?.(e.pointerId); }}
            onPointerMove={(e) => {
              const d = drag.current; if (!d) return;
              setOff(clamp({ x: d.ox + (e.clientX - d.x), y: d.oy + (e.clientY - d.y) }, scale));
            }}
            onPointerUp={() => { drag.current = null; }}
            onPointerCancel={() => { drag.current = null; }}
            onWheel={(e) => { e.preventDefault(); setZ(zoom + (e.deltaY < 0 ? 0.08 : -0.08)); }}>
            {src && nat.w ? (
              <div data-crop-img className="absolute inset-0 select-none" style={{
                backgroundImage: `url("${src}")`, backgroundRepeat: "no-repeat",
                backgroundSize: `${nat.w * scale}px ${nat.h * scale}px`,
                backgroundPosition: `${off.x}px ${off.y}px` }} />
            ) : null}
            <span className="pointer-events-none absolute inset-0 rounded-xl ring-1 ring-white/20" />
          </div>
          <div className="mt-2 flex items-center gap-2">
            <span className="text-[11px] font-bold text-mute">{t("تكبير", "Zoom")}</span>
            <input type="range" min={1} max={3} step={0.02} value={zoom} data-crop-zoom
              onChange={(e) => setZ(Number(e.target.value))} className="h-1.5 flex-1 cursor-pointer accent-[rgb(var(--accent))]" />
            <span className="num w-10 text-center text-[11px] font-bold">{zoom.toFixed(1)}×</span>
          </div>
        </div>
        <div>
          <span className="mb-1 block text-[11px] font-bold text-mute">{t("شكل الكارت", "Card preview")}</span>
          {/* معاينة حيّة بنفس نسبة كارت العربية في القايمة */}
          <div data-crop-preview className="relative h-[44px] w-[64px] overflow-hidden rounded-xl border border-line bg-panel2">
            {src && nat.w ? (
              <div className="absolute inset-0" style={{
                backgroundImage: `url("${src}")`, backgroundRepeat: "no-repeat",
                backgroundSize: `${(nat.w * scale) / FRAME_W * 64}px ${(nat.h * scale) / FRAME_H * 44}px`,
                backgroundPosition: `${off.x / FRAME_W * 64}px ${off.y / FRAME_H * 44}px` }} />
            ) : null}
          </div>
          <span className="mb-1 mt-3 block text-[10.5px] font-bold leading-tight text-mute">{t("شكل ملف العربية", "Car file preview")}</span>
          {/* ملف العربية بيعرض الصورة كاملة بنسبة القص (٣:٢) — مش بيتقص تاني، فالمعاينة دي هي اللي هيشوفها العميل */}
          <div data-crop-preview-file className="relative w-[120px] overflow-hidden rounded-xl border border-line bg-black/60" style={{ aspectRatio: "3 / 2" }}>
            {src && nat.w ? (
              <div className="absolute inset-0" style={{
                backgroundImage: `url("${src}")`, backgroundRepeat: "no-repeat",
                backgroundSize: `${(nat.w * scale) / FRAME_W * 104}px ${(nat.h * scale) / FRAME_W * 104}px`,
                backgroundPosition: `${off.x / FRAME_W * 104}px ${off.y / FRAME_W * 104}px` }} />
            ) : null}
          </div>
          <p className="mt-2 text-[10.5px] leading-relaxed text-mute">
            {t("اسحب الصورة بإيدك، وكبّرها بالعجلة أو بالشريط، لحد ما الكارت يبان مظبوط.", "Drag the photo and zoom until the card looks right.")}
          </p>
        </div>
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Btn kind="ghost" onClick={onClose}>{t("إلغاء", "Cancel")}</Btn>
        <Btn data-crop-save onClick={save} disabled={busy || !nat.w}>{t("احفظ القص", "Save crop")}</Btn>
      </div>
    </Modal>
  );
}
