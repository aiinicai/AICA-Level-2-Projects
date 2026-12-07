import { useEffect, useMemo, useState } from "react";
import { useLocation, useParams } from "react-router-dom";
import { formatInr } from "@/lib/format";

type BillPayload = {
  invoice: Record<string, string>;
  items: Record<string, string>[];
  settings: Record<string, string>;
};

function invoiceNoFromPath(pathname: string): string {
  // /i/SH%2F2026-27%2FA-0001/ or /i/SH/2026-27/A-0001
  const raw = pathname.replace(/^\/i\/?/i, "").replace(/\/$/, "");
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

export function PublicBillPage() {
  const params = useParams();
  const location = useLocation();
  const invoiceNo = useMemo(() => {
    if (params["*"]) {
      try {
        return decodeURIComponent(params["*"].replace(/\/$/, ""));
      } catch {
        return params["*"].replace(/\/$/, "");
      }
    }
    return invoiceNoFromPath(location.pathname);
  }, [params, location.pathname]);

  const k = useMemo(() => new URLSearchParams(location.search).get("k") || "", [location.search]);
  const [data, setData] = useState<BillPayload | null>(null);
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setErr("");
      try {
        const res = await fetch(
          `/api/public/bills/${encodeURIComponent(invoiceNo)}?k=${encodeURIComponent(k)}`
        );
        const text = await res.text();
        let body: unknown = null;
        try {
          body = text ? JSON.parse(text) : null;
        } catch {
          body = text;
        }
        if (!res.ok) {
          const detail =
            typeof body === "object" && body && "detail" in body
              ? String((body as { detail: unknown }).detail)
              : text || res.statusText;
          throw new Error(detail || "Bill not found");
        }
        if (!cancelled) setData(body as BillPayload);
      } catch (e) {
        if (!cancelled) setErr(e instanceof Error ? e.message : "Failed to load bill");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    if (invoiceNo && k) load();
    else {
      setLoading(false);
      setErr("Invalid bill link");
    }
    return () => {
      cancelled = true;
    };
  }, [invoiceNo, k]);

  const pdfUrl = `/api/public/bills/${encodeURIComponent(invoiceNo)}/pdf?k=${encodeURIComponent(k)}&thermal=true`;

  if (loading) {
    return (
      <div className="min-h-full grid place-items-center p-6 text-sm text-[#444]">Loading bill…</div>
    );
  }

  if (err || !data) {
    return (
      <div className="min-h-full grid place-items-center p-6">
        <div className="max-w-md text-center space-y-2">
          <div className="text-lg font-semibold text-[#143d32]">Bill unavailable</div>
          <div className="text-sm text-[#666]">{err || "Not found"}</div>
        </div>
      </div>
    );
  }

  const inv = data.invoice;
  const s = data.settings;

  return (
    <div className="min-h-full bg-[#f4f6f5] text-[#143d32]">
      <div className="max-w-lg mx-auto p-4 space-y-3">
        <div className="bg-white border border-[#c5d0cb] rounded-sm p-4 space-y-1">
          <div className="text-lg font-bold">{s["Business Name"] || "Samlaun"}</div>
          {s["Bill Title"] && s["Bill Title"] !== s["Business Name"] && (
            <div className="text-sm">{s["Bill Title"]}</div>
          )}
          {s.Address && <div className="text-xs text-[#555]">{s.Address}</div>}
          {s.Phone && <div className="text-xs text-[#555]">Ph: {s.Phone}</div>}
          {s.GSTIN && <div className="text-xs text-[#555]">GSTIN: {s.GSTIN}</div>}
        </div>

        <div className="bg-white border border-[#c5d0cb] rounded-sm p-4 space-y-1 text-sm">
          <div>
            <b>Bill No:</b> {inv["Invoice No"] || invoiceNo}
          </div>
          <div>
            <b>Date:</b> {inv.Date}
            {inv.Time ? ` ${inv.Time}` : ""}
          </div>
          {inv["Guest Name"] && (
            <div>
              <b>Party:</b> {inv["Guest Name"]}
            </div>
          )}
          {inv["Table No"] && (
            <div>
              <b>Table:</b> {inv["Table No"]}
            </div>
          )}
          {inv["Payment Status"] && (
            <div>
              <b>Status:</b> {inv["Payment Status"]}
            </div>
          )}
        </div>

        <div className="bg-white border border-[#c5d0cb] rounded-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-[#e8eeeb] text-left">
                <th className="p-2">Item</th>
                <th className="p-2 text-right">Qty</th>
                <th className="p-2 text-right">Amt</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((it, i) => (
                <tr key={i} className="border-t border-[#e0e6e3]">
                  <td className="p-2">{it["Item Name"]}</td>
                  <td className="p-2 text-right">{it.Qty}</td>
                  <td className="p-2 text-right tabular-nums">{formatInr(it.Amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-white border border-[#c5d0cb] rounded-sm p-4 text-sm space-y-1">
          {inv["Discount Amt"] && Number(inv["Discount Amt"]) > 0 && (
            <div className="flex justify-between">
              <span>Discount</span>
              <span className="tabular-nums">{formatInr(inv["Discount Amt"])}</span>
            </div>
          )}
          {inv.CGST && (
            <div className="flex justify-between">
              <span>CGST</span>
              <span className="tabular-nums">{formatInr(inv.CGST)}</span>
            </div>
          )}
          {inv.SGST && (
            <div className="flex justify-between">
              <span>SGST</span>
              <span className="tabular-nums">{formatInr(inv.SGST)}</span>
            </div>
          )}
          <div className="flex justify-between font-bold text-base pt-1 border-t border-[#e0e6e3]">
            <span>Grand Total</span>
            <span className="tabular-nums">{formatInr(inv["Grand Total"])}</span>
          </div>
          {Number(inv.Balance || 0) > 0.009 && (
            <div className="flex justify-between text-[#8a4b08]">
              <span>Balance</span>
              <span className="tabular-nums">{formatInr(inv.Balance)}</span>
            </div>
          )}
          <div className="text-xs text-[#666] pt-2 text-center">
            {s.Footer || "Thank You, Please Visit Again"}
          </div>
        </div>

        <div className="flex gap-2">
          <a
            className="flex-1 text-center py-2 bg-[#143d32] text-white text-sm rounded-sm"
            href={pdfUrl}
            target="_blank"
            rel="noreferrer"
          >
            Open PDF / Print
          </a>
          <button
            type="button"
            className="flex-1 py-2 border border-[#143d32] text-[#143d32] text-sm rounded-sm bg-white"
            onClick={() => window.print()}
          >
            Print page
          </button>
        </div>
      </div>
    </div>
  );
}
