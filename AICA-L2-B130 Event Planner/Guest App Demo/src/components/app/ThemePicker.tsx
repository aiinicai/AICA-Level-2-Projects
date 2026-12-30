import { Check, Palette } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { THEMES, useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

/** Four cards, each painted with its own theme's tokens, with a check on the chosen one. */
export function ThemeSwatches({ compact = false }: { compact?: boolean }) {
  const { theme, setTheme } = useTheme();
  return (
    <div className={cn("grid gap-3", compact ? "grid-cols-2" : "grid-cols-2 lg:grid-cols-4")}>
      {THEMES.map((t) => {
        const selected = t.id === theme;
        return (
          <button
            key={t.id}
            type="button"
            data-theme={t.id}
            aria-pressed={selected}
            aria-label={`${t.name} theme, ${t.mode.toLowerCase()}`}
            onClick={() => setTheme(t.id)}
            className={cn(
              "press relative rounded-2xl border-2 bg-background p-3 text-left text-foreground",
              selected ? "border-primary shadow-md" : "border-border",
            )}
          >
            <span className="flex gap-1.5">
              <span className="h-8 flex-1 rounded-lg border border-border bg-card" />
              <span className="h-8 flex-1 rounded-lg bg-primary" />
              <span className="h-8 flex-1 rounded-lg bg-gold" />
            </span>
            <span className="mt-2 block font-display text-base font-semibold">{t.name}</span>
            <span className="block text-sm text-muted-foreground">{t.mode}</span>
            {selected ? (
              <span className="absolute right-2 top-2 grid h-7 w-7 place-items-center rounded-full bg-primary text-primary-foreground shadow">
                <Check className="h-4 w-4" aria-hidden />
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}

export function ThemeButton({ className }: { className?: string }) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" size="icon" aria-label="Appearance" className={cn("rounded-full", className)}>
          <Palette aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 rounded-2xl p-4">
        <p className="mb-3 font-display text-lg font-semibold">Appearance</p>
        <ThemeSwatches compact />
      </PopoverContent>
    </Popover>
  );
}
