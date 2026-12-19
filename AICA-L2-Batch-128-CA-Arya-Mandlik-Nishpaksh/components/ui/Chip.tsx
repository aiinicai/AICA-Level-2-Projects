import { Icon } from "@/components/icons";
import type { Chip as ChipDef } from "@/lib/rules/engagements";

/** Status chip (design system .chip). */
export function Chip({ chip, label, size = 14 }: { chip: ChipDef; label?: string; size?: number }) {
  return (
    <span className={`chip ${chip.cls}`}>
      {chip.icon && <Icon name={chip.icon} size={size} />}
      {label ?? chip.label}
    </span>
  );
}

/** Yes / No with a tick or cross (clients list). */
export function YesNo({ value }: { value: boolean }) {
  return (
    <span style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
      <Icon name={value ? "check" : "x"} size={14} />
      {value ? "Yes" : "No"}
    </span>
  );
}

export function Crumbs({ items }: { items: { label: string; href?: string }[] }) {
  return (
    <nav className="crumbs" aria-label="Breadcrumb">
      {items.map((it, i) => (
        <span key={i} style={{ display: "contents" }}>
          {i > 0 && <Icon name="chevron-right" size={14} />}
          {it.href ? <a href={it.href}>{it.label}</a> : <span aria-current="page">{it.label}</span>}
        </span>
      ))}
    </nav>
  );
}
