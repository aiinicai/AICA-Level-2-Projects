import { guardPage } from "@/lib/guard";

/** Prospects: partners only (and the Risk Partner). */
export default async function ProspectsLayout({ children }: { children: React.ReactNode }) {
  await guardPage("/prospects");
  return <>{children}</>;
}
