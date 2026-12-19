import { amountInWords } from "../lib/bill";

export const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

// The paper receipt on the right. It only displays what it is given.
export default function Receipt({ shop, gstin, supply, lines, totals, draft, onRemove, onChange, paperRef }) {
  const taxes =
    supply === "intra" ? [["CGST", totals.cgst], ["SGST", totals.sgst]] : [["IGST", totals.igst]];

  return (
    <div className="receipt" ref={paperRef}>
      <header>
        {/* Type straight on the receipt. A textarea lets long names wrap. */}
        <textarea
          className="firm"
          rows={1}
          maxLength={60}
          aria-label="Firm name"
          placeholder="✎ Your Firm Name"
          value={shop}
          onChange={(e) => onChange("shop", e.target.value.replace(/\n/g, ""))}
        />
        <label className={gstin ? "gstin" : "gstin empty"}>
          GSTIN:
          <input
            maxLength={15}
            placeholder="✎ add number"
            value={gstin}
            onChange={(e) => onChange("gstin", e.target.value.toUpperCase())}
          />
        </label>
        <p>{draft ? "ESTIMATE PREVIEW" : "BILL ESTIMATE"}</p>
      </header>

      <ul>
        {lines.map((line, i) => (
          <li key={line.id}>
            <div>
              <strong>{line.name}</strong>
              <small>
                {line.qty} × {rupees.format(line.price)} · {line.rate}%{" "}
                {line.mode === "add" ? "extra" : "included"}
              </small>
            </div>
            <span>{rupees.format(line.total)}</span>
            {!draft && (
              <button type="button" onClick={() => onRemove(i)} aria-label={`Remove ${line.name}`}>
                ×
              </button>
            )}
          </li>
        ))}
      </ul>

      <dl>
        <div><dt>Before GST</dt><dd>{rupees.format(totals.base)}</dd></div>
        {taxes.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{rupees.format(value)}</dd></div>
        ))}
        <div className="grand"><dt>TOTAL</dt><dd>{rupees.format(totals.total)}</dd></div>
      </dl>
      <p className="words">{amountInWords(totals.total)}</p>
      <p className="thanks">* * * धन्यवाद · THANK YOU * * *</p>
    </div>
  );
}
