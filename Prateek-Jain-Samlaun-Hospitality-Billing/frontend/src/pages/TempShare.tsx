import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

/** Guest opens /s/{opaqueToken} → load PDF from API (1-hour unguessable link). */
export function TempSharePage() {
  const { token = "" } = useParams();
  const [err, setErr] = useState("");

  useEffect(() => {
    const t = (token || "").trim();
    if (!t) {
      setErr("Invalid link");
      return;
    }
    // Direct PDF — no invoice number in the URL guests see or share
    window.location.replace(`/api/public/s/${encodeURIComponent(t)}`);
  }, [token]);

  if (err) {
    return (
      <div style={{ fontFamily: "system-ui", padding: "2rem", textAlign: "center" }}>
        <p>{err}</p>
      </div>
    );
  }

  return (
    <div style={{ fontFamily: "system-ui", padding: "2rem", textAlign: "center" }}>
      <p>Opening invoice PDF…</p>
      <p style={{ color: "#666", fontSize: "0.9rem" }}>This link expires after one hour.</p>
    </div>
  );
}
