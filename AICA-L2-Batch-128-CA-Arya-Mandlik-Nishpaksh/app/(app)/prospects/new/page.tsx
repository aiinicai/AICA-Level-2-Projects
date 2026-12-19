import { redirect } from "next/navigation";

/** "New prospect" opens the shared add form with Prospect selected (design S13). */
export default function NewProspectPage() {
  redirect("/clients/new?type=prospect");
}
