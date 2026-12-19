import { redirect } from "next/navigation";
import { getCurrentPerson } from "@/lib/session";
import { landingPath } from "@/lib/rules/navigation";

export default async function Root() {
  const p = await getCurrentPerson();
  redirect(p ? landingPath(p.firm_role) : "/login");
}
