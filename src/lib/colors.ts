const MAP: Record<string, string> = { black: "اسود", white: "ابيض", red: "احمر", blue: "ازرق", green: "اخضر", yellow: "اصفر",
  grey: "رمادي", gray: "رمادي", brown: "بني", beige: "بيج", navy: "كحلي", pink: "وردي", purple: "بنفسجي", orange: "برتقالي",
  burgundy: "عنابي", maroon: "عنابي", olive: "زيتي", khaki: "كاكي", gold: "ذهبي", silver: "فضي", cream: "كريمي", turquoise: "تركواز" };
/** Colour names are typed by the user; old English seed names show in Arabic when the app is in Arabic. */
export function colorName(name: string | null | undefined, lang: "ar" | "en"): string {
  if (!name) return "";
  if (lang === "ar") return MAP[name.trim().toLowerCase()] ?? name;
  return name;
}
