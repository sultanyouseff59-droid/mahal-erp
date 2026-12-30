"use client";
import { cx } from "@/components/ui";

/* بديل «مفيش صورة»: صورة عربية حديثة مولّدة للمنتج (مفيش ترخيص طرف تالت — التفاصيل في
   src/components/assets/README-licenses.md). بتتحط كخلفية المربع بنفس لون الصورة،
   ولما السطر يبقى مختار بيتحطلها إطار برتقالي ووهج خفيف — نفس باليت البرنامج. */
export function CarPlaceholder({ active = false, large = false, className }: { active?: boolean; large?: boolean; className?: string }) {
  return (
    <span data-car-art={active ? "active" : "rest"}
      className={cx("relative block h-full w-full overflow-hidden rounded-[inherit] bg-[#232427]", className)}
      style={active ? { boxShadow: "inset 0 0 0 2px rgb(var(--accent)), 0 0 0 3px rgb(var(--accent) / .18)" } : undefined}>
      <img src={large ? "/car-placeholder-lg.png" : "/car-placeholder.png"} alt="عربية"
        className="h-full w-full object-cover" draggable={false}
        style={{ filter: active ? "saturate(1.05) brightness(1.04)" : undefined }} />
    </span>
  );
}
