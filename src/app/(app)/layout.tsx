import Shell from "@/components/Shell";
import AutoRowNav from "@/components/AutoRowNav";
import { AutoSelectOnFocus } from "@/components/ui";
export default function AppLayout({ children }: { children: React.ReactNode }) { return <Shell><AutoRowNav /><AutoSelectOnFocus />{children}</Shell>; }
