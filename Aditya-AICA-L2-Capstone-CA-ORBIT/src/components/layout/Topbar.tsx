import { logout } from "@/app/actions/auth";
import { GlobalSearch } from "@/components/layout/GlobalSearch";

export function Topbar({ userName, role }: { userName: string; role: string }) {
  const today = new Date().toLocaleDateString("en-IN", {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  });

  return (
    <header className="flex items-center justify-between border-b border-(--color-border) bg-(--color-surface) px-6 py-3.5">
      <div>
        <h1 className="text-lg font-semibold text-(--color-text)">Good Morning, {userName}</h1>
        <p className="text-xs text-(--color-text-soft)">{today}</p>
      </div>

      <div className="flex items-center gap-4">
        <GlobalSearch />
        <div className="flex items-center gap-3">
          <span className="text-right text-xs">
            <span className="block font-medium text-(--color-text)">{userName}</span>
            <span className="block text-(--color-text-soft)">{role}</span>
          </span>
          <form action={logout}>
            <button
              type="submit"
              className="rounded-md border border-(--color-border) px-3 py-1.5 text-xs font-medium text-(--color-text-muted) hover:bg-(--color-surface-alt)"
            >
              Sign out
            </button>
          </form>
        </div>
      </div>
    </header>
  );
}
