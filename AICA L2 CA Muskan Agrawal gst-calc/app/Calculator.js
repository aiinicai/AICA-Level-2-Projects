"use client"; // This component runs in the browser because it reacts to input.

import { useEffect, useRef, useState } from "react";
import { billTotals } from "../lib/bill";
import { downloadPdf } from "../lib/pdf";
import Receipt, { rupees } from "./Receipt";
import InstallApp from "./InstallApp";

const RATES = [
  { value: "0", tag: "Nil", hint: "Fresh vegetables, milk, individual life and health insurance." },
  { value: "5", tag: "Daily", hint: "Soap, toothpaste, packaged food." },
  { value: "18", tag: "Standard", hint: "Most goods and services, electronics, small cars." },
  { value: "40", tag: "Luxury", hint: "Tobacco, aerated drinks, big cars." },
  { value: "3", tag: "Gold", hint: "Gold, silver and jewellery." },
  { value: "0.25", tag: "Diamond", hint: "Rough diamonds." },
  { value: "custom", tag: "Other", hint: "For old bills (12% or 28%) or any other rate." },
];

const STORAGE_KEY = "bahi-bill";

export default function Calculator() {
  const [mode, setMode] = useState("add");
  const [name, setName] = useState("");
  const [price, setPrice] = useState("1000");
  const [qty, setQty] = useState("1");
  const [choice, setChoice] = useState("18");
  const [customRate, setCustomRate] = useState("");

  // These are saved in the browser, so a refresh does not lose the bill.
  const [bill, setBill] = useState({ shop: "", gstin: "", supply: "intra", items: [] });
  const [loaded, setLoaded] = useState(false);
  const [copyText, setCopyText] = useState("Copy");
  const [pdfText, setPdfText] = useState("⬇ Download PDF");
  const paper = useRef(null); // points to the receipt on screen

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
      if (Array.isArray(saved?.items)) setBill(saved);
    } catch {}
    setLoaded(true);
  }, []);

  useEffect(() => {
    if (!loaded) return;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(bill));
    } catch {}
  }, [bill, loaded]);

  const change = (key, value) => setBill((old) => ({ ...old, [key]: value }));

  const rateText = choice === "custom" ? customRate : choice;
  const rate = Number(rateText);

  let error = "";
  if (price === "" || Number(price) < 0) error = "Enter a price of 0 or more.";
  else if (!(Number(qty) > 0)) error = "Quantity must be more than 0.";
  else if (rateText === "" || rate < 0 || rate > 100) error = "Enter a rate from 0 to 100.";

  // The item being typed right now.
  const current = error
    ? null
    : {
        id: "current",
        name: name.trim() || `Item ${bill.items.length + 1}`,
        price: Number(price),
        qty: Number(qty),
        rate,
        mode,
      };
  const now = billTotals(current ? [current] : [], bill.supply).totals;

  // With no saved items, the receipt previews what you are typing.
  const draft = bill.items.length === 0;
  const { lines, totals } = billTotals(
    draft ? (current ? [current] : []) : bill.items,
    bill.supply
  );
  const taxShare = now.total ? (now.gst / now.total) * 100 : 0;

  function addToBill(event) {
    event.preventDefault();
    if (!current) return;
    change("items", [...bill.items, { ...current, id: `${Date.now()}` }]);
    setName("");
  }

  function clearBill() {
    if (window.confirm("Remove all items from this bill?")) change("items", []);
  }

  async function savePdf() {
    setPdfText("Making PDF…");
    try {
      await downloadPdf(paper.current, bill.shop);
      setPdfText("⬇ Download PDF");
    } catch {
      setPdfText("Failed, try again");
    }
  }

  async function copyBill() {
    const text = [
      bill.shop || "Bill estimate",
      ...(bill.gstin ? [`GSTIN: ${bill.gstin}`] : []),
      ...lines.map((l) => `${l.name} (${l.qty}) @ ${l.rate}% = ${rupees.format(l.total)}`),
      `Before GST: ${rupees.format(totals.base)}`,
      `GST: ${rupees.format(totals.gst)}`,
      `Total: ${rupees.format(totals.total)}`,
    ].join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopyText("Copied ✓");
    } catch {
      setCopyText("Could not copy");
    }
    setTimeout(() => setCopyText("Copy"), 1500);
  }

  return (
    <main>
      <header className="masthead">
        <span className="seal" aria-hidden="true">₹</span>
        <div>
          <h1>Bahi</h1>
          <p>Your pocket GST ledger</p>
        </div>
        <InstallApp />
      </header>

      <div className="desk">
        <form className="ledger" onSubmit={addToBill}>
          <div className="switch" data-mode={mode}>
            <button type="button" aria-pressed={mode === "add"} onClick={() => setMode("add")}>
              + Add GST
            </button>
            <button type="button" aria-pressed={mode === "remove"} onClick={() => setMode("remove")}>
              − Remove GST
            </button>
          </div>

          <label className="amount">
            <span>{mode === "add" ? "Price before GST" : "Price you paid, GST included"}</span>
            <div>
              <b>₹</b>
              <input type="number" min="0" step="0.01" inputMode="decimal"
                value={price} onChange={(e) => setPrice(e.target.value)} />
            </div>
          </label>

          <div className="row">
            <label>
              <span>Item name (optional)</span>
              <input value={name} maxLength={40} placeholder="e.g. Phone cover"
                onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="qty">
              <span>Qty</span>
              <input type="number" min="0" step="any" value={qty}
                onChange={(e) => setQty(e.target.value)} />
            </label>
          </div>

          <fieldset>
            <legend>Choose a GST stamp</legend>
            <div className="stamps">
              {RATES.map((r) => (
                <button type="button" key={r.value} aria-pressed={choice === r.value}
                  onClick={() => setChoice(r.value)}>
                  <b>{r.value === "custom" ? "?" : `${r.value}%`}</b>
                  <small>{r.tag}</small>
                </button>
              ))}
            </div>
          </fieldset>
          {choice === "custom" && (
            <input type="number" min="0" max="100" step="0.01" aria-label="Custom GST rate"
              placeholder="Enter rate %, e.g. 12" value={customRate}
              onChange={(e) => setCustomRate(e.target.value)} />
          )}
          <p className="hint">{RATES.find((r) => r.value === choice).hint}</p>

          {error ? (
            <p className="error" role="alert">{error}</p>
          ) : (
            <div className="split" aria-live="polite">
              <div className="bar">
                <i style={{ width: `${100 - taxShare}%` }} />
                <i style={{ width: `${taxShare}%` }} />
              </div>
              <div className="legend">
                <span>Price <b>{rupees.format(now.base)}</b></span>
                <span>GST <b>{rupees.format(now.gst)}</b></span>
              </div>
              <p>
                Out of <b>{rupees.format(now.total)}</b>, <b>{taxShare.toFixed(1)}%</b> is tax.
              </p>
            </div>
          )}

          <button type="submit" className="primary" disabled={!current}>Add to bill ➜</button>

          <details>
            <summary>Sale type (same or other state)</summary>
            <label>
              <span>Buyer is in</span>
              <select value={bill.supply} onChange={(e) => change("supply", e.target.value)}>
                <option value="intra">Same state (CGST + SGST)</option>
                <option value="inter">Another state (IGST)</option>
              </select>
            </label>
          </details>
        </form>

        <section className="printer" aria-label="Your bill">
          <div className="slot" />
          <Receipt
            paperRef={paper}
            shop={bill.shop}
            gstin={bill.gstin}
            supply={bill.supply}
            lines={lines}
            totals={totals}
            draft={draft}
            onChange={change}
            onRemove={(index) => change("items", bill.items.filter((_, i) => i !== index))}
          />
          <div className="actions">
            <button type="button" className="download" onClick={savePdf} disabled={!lines.length}>
              {pdfText}
            </button>
            <button type="button" onClick={() => window.print()}>Print</button>
            <button type="button" onClick={copyBill}>{copyText}</button>
            <button type="button" onClick={clearBill} disabled={draft}>Clear</button>
          </div>
        </section>
      </div>

      <p className="note">
        Rates as per GST 2.0 (from 22 September 2025). This is an estimate, not a tax invoice. Check
        the rate for your item on the CBIC website.
      </p>
    </main>
  );
}
