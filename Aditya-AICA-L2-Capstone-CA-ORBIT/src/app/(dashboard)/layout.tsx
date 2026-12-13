import { getCurrentUser } from "@/lib/dal";
import { Sidebar } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";

export default async function DashboardLayout({ children }: { children: React.ReactNode }) {
  const user = await getCurrentUser();

  return (
    <div className="flex h-screen w-full overflow-hidden">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <Topbar userName={user.name} role={user.role} />
        <main className="flex-1 overflow-y-auto bg-(--color-surface-alt) p-6">{children}</main>
      </div>
    </div>
  );
}
