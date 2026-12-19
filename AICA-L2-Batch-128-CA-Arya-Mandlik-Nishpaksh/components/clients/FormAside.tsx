import { Icon } from "@/components/icons";

/** Side panel next to the add-client form: what the details are used for. */
export function FormAside() {
  const items: [string, string][] = [
    ["Duplicate check", "PAN, CIN and the name (ignoring Ltd, Limited, Pvt and punctuation) are checked against every client and prospect before saving."],
    ["ISINs", "Holdings that people declare are matched against these ISINs, for the client and every company in its group."],
    ["PIE", "Engagements for a public interest entity need an EQCR who is cleared before they can be activated."],
    ["Group", "Section 144 blocks and conflict checks apply across the whole group: parent, subsidiaries and associates."],
    ["Prospect", "Every active partner is asked to declare. A partner conflict makes the prospect Not cleared until the Risk Partner decides."],
  ];
  return (
    <aside className="card" aria-label="How these details are used" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <h3>How these details are used</h3>
      {items.map(([h, t]) => (
        <div key={h} style={{ display: "flex", gap: 10 }}>
          <span style={{ color: "#1F3A5F", marginTop: 2 }}><Icon name="info" size={16} /></span>
          <div><div style={{ fontWeight: 600 }}>{h}</div><p className="small muted" style={{ marginTop: 2 }}>{t}</p></div>
        </div>
      ))}
    </aside>
  );
}
