import { redirect } from "next/navigation";

export default function RootPage() {
  // /dashboard is a protected route, so proxy.ts handles the rest: in
  // local dev it auto-signs-in as the demo Partner, in production it
  // sends an unauthenticated visitor to /login.
  redirect("/dashboard");
}
