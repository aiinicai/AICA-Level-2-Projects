import type { ReactNode } from "react";

export function PageHeader({ eyebrow, title, description, children }: { eyebrow: string; title: string; description: string; children?: ReactNode }) {
  return (
    <section className="bg-hero-pattern border-b border-primary/10">
      <div className="section-shell py-10 md:py-14">
        <p className="eyebrow">{eyebrow}</p>
        <div className="mt-3 flex flex-col justify-between gap-5 md:flex-row md:items-end">
          <div className="max-w-3xl">
            <h1 className="font-display text-3xl font-bold tracking-tight text-navy md:text-5xl">{title}</h1>
            <p className="mt-3 text-base leading-relaxed text-muted-foreground md:text-lg">{description}</p>
          </div>
          {children}
        </div>
      </div>
    </section>
  );
}
