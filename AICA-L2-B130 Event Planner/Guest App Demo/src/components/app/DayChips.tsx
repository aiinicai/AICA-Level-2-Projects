import { Heart, Users } from "lucide-react";

import { cn } from "@/lib/utils";

/** The two things happening on the day. `onPhoto` styles them for sitting on top of a photo. */
export function DayChips({ onPhoto, className }: { onPhoto: boolean; className?: string }) {
  const chip = cn(
    "inline-flex items-center gap-2 rounded-full px-3.5 py-2 text-[15px] font-semibold",
    onPhoto ? "bg-white/15 text-white ring-1 ring-white/30 backdrop-blur-md" : "bg-soft text-foreground ring-1 ring-border",
  );
  const icon = cn("h-4 w-4", onPhoto ? "text-white" : "text-primary");
  return (
    <div className={cn("flex flex-wrap gap-2", className)}>
      <span className={chip}>
        <Heart className={icon} aria-hidden />
        Wedding · 10:30 am
      </span>
      <span className={chip}>
        <Users className={icon} aria-hidden />
        Elimullil family get-together · 6:30 pm
      </span>
    </div>
  );
}