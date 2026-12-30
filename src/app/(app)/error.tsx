"use client";
export default function AppError({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div dir="rtl" className="grid min-h-[60vh] place-items-center p-6">
      <div className="max-w-xl space-y-3 rounded-2xl border border-line bg-panel p-6 text-center">
        <div className="text-xl font-black">حصلت غلطة في الصفحة دي</div>
        <div className="text-sm text-mute">Something went wrong on this page.</div>
        <div dir="ltr" className="break-words rounded-lg bg-panel2 p-3 text-start text-xs font-semibold" data-error-text>{String(error?.message || error)}</div>
        <button onClick={() => reset()} className="rounded-xl bg-accent px-5 py-2 font-bold text-accentink">حاول تاني / Retry</button>
      </div>
    </div>);
}
