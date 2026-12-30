"use client";
// The result card the phone draws after a read. It lives in its own file so the camera page and
// any harness can show the same card, and so the camera work never has to touch this markup.
import { useEffect, useState } from "react";

export type Cell = { label: string; qty: number; variant_id: number | null; sku: string | null };
export type Colour = { name: string; hex: string | null; total: number; sizes: Cell[] };
export type Lookup = {
  found: boolean; kind?: string; name?: string; brand?: string | null; code?: string;
  price?: number; total?: number; low?: boolean; out?: boolean;
  sizes?: { label: string; v: number }[]; colours?: { label: string; v: number }[];
  plate?: string | null; chassis?: string | null; status?: string; barcode?: string;
  // the fuller answer the laptop sends now: the model, the piece that was read, and the grid
  product?: { id: number; name: string; code: string; brand: string | null;
              image: string | null; has_image: boolean };
  scanned?: { colour: string; size: string; qty: number; variant_id: number; sku: string };
  where?: { warehouse_id: number; warehouse: string; branch: string };
  matrix?: { sizes: string[]; colours: Colour[] };
  other_branches?: { branch: string; qty: number }[];
  total_elsewhere?: number;
};
// The result of a lookup, drawn in every state where a barcode can arrive: the camera, a photo,
// or the typed code. It stays until the next read. Nothing here has reached the till yet — the
// button below is the only thing that does.
//
// The card is one model, one colour at a time: the colour that was read is the tab that opens,
// the other colours are one tap away, and every size of the model is on the grid — a size with
// nothing on hand shows a red zero instead of disappearing, because "we don't have it" is the
// answer he came for.
export function ResultCard({ card, sentCode, onPush, onRescan }: {
  card: Lookup | null;
  sentCode: string;
  onPush: (code: string) => void | Promise<boolean>;
  onRescan: () => void;
}) {
  const [picked, setPicked] = useState<string | null>(null);
  useEffect(() => { setPicked(null); }, [card]);
  if (!card) return null;

  const key = String(card.barcode || card.code || "");
  const isSent = Boolean(sentCode) && sentCode === key;
  const colours = card.matrix?.colours ?? [];
  const scanned = card.scanned;
  const openColour = picked ?? scanned?.colour ?? colours[0]?.name ?? "";
  const active = colours.find((c) => c.name === openColour) ?? colours[0];
  const image = card.product?.image || null;
  const elsewhere = card.other_branches ?? [];

  return (
    <div className="w-full max-w-sm rounded-2xl bg-white p-3 text-start text-[#111]" data-scan-card>
      {card.found ? (
        <>
          {image && (
            <img src={image} alt="" data-card-image
              className="mx-auto mb-2 h-28 w-auto max-w-full rounded-xl object-contain" />
          )}
          <div className="text-[12px] font-bold text-[#555]">اسم الصنف</div>
          <div className="text-[17px] font-black" data-card-name>{card.name}</div>
          <div className="text-[12px] font-bold text-[#555]">{card.brand ? card.brand + " · " : ""}{card.code}</div>

          {card.kind === "car" ? (
            <div className="mt-1 text-[12.5px] font-bold">
              {card.plate ? <div>اللوحة: <span className="num" dir="ltr">{card.plate}</span></div> : null}
              <div>الشاسيه: <span className="num" dir="ltr">{card.chassis ?? "—"}</span></div>
              <div>الحالة: {card.status === "available" ? "متاحة" : card.status === "reserved" ? "محجوزة" : card.status === "sold" ? "متباعة" : "في الخدمة"}</div>
            </div>
          ) : (
            <>
              <div className="mt-1 text-[13px] font-black">السعر: <span className="num" dir="ltr">{card.price}</span></div>

              {scanned && (
                <div className="mt-2 rounded-xl bg-[#f1f5f9] px-2 py-1 text-[12.5px] font-black" data-card-scanned>
                  اللي في إيدك: {scanned.colour} · {scanned.size} · متاح هنا{" "}
                  <span className="num" dir="ltr">{scanned.qty}</span>
                </div>
              )}

              {colours.length > 0 && (
                <>
                  <div className="mt-2 flex gap-1 overflow-x-auto pb-1" data-card-colours>
                    {colours.map((c) => {
                      const on = c.name === active?.name;
                      return (
                        <button type="button" key={c.name} onClick={() => setPicked(c.name)}
                          data-colour-tab={c.name} data-on={on ? "1" : "0"}
                          className={"flex shrink-0 items-center gap-1 rounded-xl px-3 py-1.5 text-[13px] font-black " +
                            (on ? "bg-[#111] text-white" : "bg-[#e5e7eb] text-[#111]")}>
                          {c.hex && <span className="inline-block h-3 w-3 rounded-full border border-black/20" style={{ background: c.hex }} />}
                          {c.name}
                          <span className="num text-[11px] opacity-70" dir="ltr">{c.total}</span>
                        </button>
                      );
                    })}
                  </div>

                  <div className="mt-1 grid grid-cols-4 gap-1" data-card-grid>
                    {(active?.sizes ?? []).map((cell) => {
                      const zero = cell.qty <= 0;
                      const mine = Boolean(scanned) && active?.name === scanned?.colour && cell.label === scanned?.size;
                      return (
                        <div key={cell.label} data-size-cell={cell.label} data-qty={cell.qty} data-mine={mine ? "1" : "0"}
                          className={"rounded-lg px-1 py-1.5 text-center " +
                            (zero ? "bg-red-50 text-red-700 ring-1 ring-red-200" : "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200") +
                            (mine ? " outline outline-2 outline-offset-1 outline-[#111]" : "")}>
                          <div className="text-[11px] font-bold">{cell.label}</div>
                          <div className="num text-[16px] font-black leading-tight" dir="ltr">{cell.qty}</div>
                        </div>
                      );
                    })}
                  </div>
                </>
              )}

              {elsewhere.length > 0 && (
                <div className="mt-2" data-card-elsewhere>
                  <div className="text-[12px] font-black text-[#555]">متاح في فروع تانية</div>
                  {elsewhere.map((r) => (
                    <div key={r.branch} className="flex items-baseline gap-2 text-[12.5px] font-bold"
                      data-branch-row={r.branch}>
                      <span>{r.branch}</span>
                      <span className="num font-black" dir="ltr">{r.qty}</span>
                    </div>
                  ))}
                </div>
              )}

              {colours.length === 0 && (
                <>
                  <div className="mt-1 text-[12px] font-bold">المقاسات: {(card.sizes ?? []).length ? (card.sizes ?? []).map((x) => `${x.label}: ${x.v}`).join(" · ") : "—"}</div>
                  <div className="text-[12px] font-bold">الألوان: {(card.colours ?? []).length ? (card.colours ?? []).map((x) => `${x.label}: ${x.v}`).join(" · ") : "—"}</div>
                </>
              )}
            </>
          )}

          <div className="mt-1 flex items-baseline gap-2 text-[12.5px] font-black" data-here-row>
            <span>المتاح{card.where ? " في " + card.where.branch : ""}</span>
            <span className="num" dir="ltr">{card.total}</span>
          </div>
          {card.out ? <div className="mt-1 rounded-lg bg-red-100 px-2 py-1 text-[12px] font-black text-red-700">خلصان من المخزن</div>
            : card.low ? <div className="mt-1 rounded-lg bg-amber-100 px-2 py-1 text-[12px] font-black text-amber-800">الكمية قربت تخلص</div> : null}
        </>
      ) : (
        <>
          <div className="text-[13px] font-black" data-card-missing>الباركود ده مش مسجل في البرنامج</div>
          <div className="num mt-1 text-[12px] font-bold text-[#555]" dir="ltr">{key}</div>
        </>
      )}

      {isSent ? (
        <div className="mt-2 rounded-xl bg-emerald-100 px-3 py-2 text-center text-[13px] font-black text-emerald-800" data-scan-sent>
          اتبعت للابتوب ✓
        </div>
      ) : (
        <button type="button" data-scan-push onClick={() => { void onPush(key); }}
          className="mt-2 w-full rounded-xl bg-emerald-600 px-3 py-2 text-center text-[14px] font-black text-white active:brightness-90">
          ابعت للابتوب
        </button>
      )}
      <button type="button" data-scan-rescan onClick={onRescan}
        className="mt-1 w-full rounded-xl bg-[#111] px-3 py-3 text-center text-[15px] font-black text-white active:brightness-90">
        امسح حاجة تانية
      </button>
    </div>
  );
}

