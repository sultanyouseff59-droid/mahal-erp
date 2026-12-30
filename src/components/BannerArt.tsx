import { BANNER_IMG } from "@/lib/bannerimg";
export default function BannerArt() {
  // eslint-disable-next-line @next/next/no-img-element
  return <img src={BANNER_IMG} alt="" className="h-full w-auto max-w-none object-contain object-left" />;
}
