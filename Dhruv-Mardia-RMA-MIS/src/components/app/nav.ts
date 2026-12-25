import {
  LayoutDashboard, Sun, ListChecks, Clock, CheckCheck, CalendarRange, Building2, Users,
  CalendarCheck, Trophy, IndianRupee, Activity, Settings, Bell, Timer, Contact,
} from "lucide-react";

export type NavItem = { to: string; label: string; icon: typeof Sun; who: "all" | "manager" | "partner"; group?: string };
export const NAV: NavItem[] = [
  { to: "/cockpit", label: "Cockpit", icon: LayoutDashboard, who: "manager" },
  { to: "/my-day", label: "My Day", icon: Sun, who: "all" },
  { to: "/tasks", label: "Tasks", icon: ListChecks, who: "all" },
  { to: "/timesheet", label: "Timesheet", icon: Clock, who: "all" },
  { to: "/approvals", label: "Approvals", icon: CheckCheck, who: "manager" },
  { to: "/compliance", label: "Compliance calendar", icon: CalendarRange, who: "all" },
  { to: "/task-master", label: "Task Master", icon: Timer, who: "all", group: "Masters" },
  { to: "/employees", label: "Employee Master", icon: Contact, who: "manager", group: "Masters" },
  { to: "/clients", label: "Clients", icon: Building2, who: "all" },
  { to: "/staff", label: "Staff", icon: Users, who: "manager" },
  { to: "/attendance", label: "Attendance & Leave", icon: CalendarCheck, who: "all" },
  { to: "/scorecard", label: "Scorecard", icon: Trophy, who: "all" },
  { to: "/profitability", label: "Profitability", icon: IndianRupee, who: "manager" },
  { to: "/monitoring", label: "Monitoring", icon: Activity, who: "manager" },
  { to: "/notifications", label: "Notifications", icon: Bell, who: "all" },
  { to: "/settings", label: "Settings", icon: Settings, who: "partner" },
];
export function visibleNav(isManager: boolean, isPartner: boolean) {
  return NAV.filter((n) => n.who === "all" || (n.who === "manager" && isManager) || (n.who === "partner" && isPartner));
}
