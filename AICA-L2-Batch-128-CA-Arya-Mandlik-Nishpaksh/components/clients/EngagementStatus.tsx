import { Icon } from "@/components/icons";

/** Draft / Awaiting partner / Active / Rejected chip for an engagement. */
export function EngagementStatus({ e }: { e: { status: string; ep_status: string } }) {
  if (e.status === "rejected") return <span className="chip s-neutral">Rejected</span>;
  if (e.ep_status === "awaiting") return <span className="chip s-pending"><Icon name="clock" size={14} />Awaiting partner</span>;
  if (e.status === "draft") return <span className="chip s-neutral"><Icon name="edit" size={14} />Draft</span>;
  if (e.status === "completed") return <span className="chip s-neutral">Completed</span>;
  return <span className="chip s-neutral" style={{ background: "#E6F4EC", color: "#116A3A", borderColor: "#BFE3CD" }}>Active</span>;
}

