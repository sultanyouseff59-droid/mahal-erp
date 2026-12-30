/** The owner's approved home banner: his own two files, 2124x300, one per language, as his build renders it. */
export default function HomeBanner() {
  const m = { boxShadow: "0 34px 64px -38px rgba(42,26,132,.9)" } as const;
  return (
    <div className="relative overflow-hidden rounded-3xl" style={{ aspectRatio: "2124 / 300" }} data-home-banner-card>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/brand/home-banner.png" alt="" draggable={false} data-home-banner data-home-banner-lang="ar"
        className="absolute inset-0 h-full w-full select-none object-cover [html[lang='en']_&]:hidden" style={m} />
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/brand/home-banner-en.png" alt="" draggable={false} data-home-banner data-home-banner-lang="en"
        className="absolute inset-0 h-full w-full select-none object-cover [html[lang='ar']_&]:hidden" style={m} />
    </div>
  );
}
