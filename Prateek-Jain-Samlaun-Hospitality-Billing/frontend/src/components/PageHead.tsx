import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

type Props = {
  kicker?: string;
  title: string;
  sub?: string;
  actions?: ReactNode;
  className?: string;
};

/** Shared page header for daily billing screens. */
export function PageHead({ kicker, title, sub, actions, className }: Props) {
  return (
    <header className={cn("page-head", className)}>
      <div className="page-head-copy">
        {kicker ? <p className="page-head-kicker">{kicker}</p> : null}
        <h1 className="page-head-title">{title}</h1>
        {sub ? <p className="page-head-sub">{sub}</p> : null}
      </div>
      {actions ? <div className="page-head-actions">{actions}</div> : null}
    </header>
  );
}
