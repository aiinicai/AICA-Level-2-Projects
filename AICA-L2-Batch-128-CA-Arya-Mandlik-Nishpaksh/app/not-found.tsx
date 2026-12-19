import Link from "next/link";

/** Any unknown address outside the signed-in area. */
export default function NotFound() {
  return (
    <main style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <section className="card" style={{ maxWidth: 520, textAlign: "center" }}>
        <h1 style={{ fontSize: 22 }}>Page not found</h1>
        <p className="muted" style={{ margin: "8px 0 16px" }}>The address may be mistyped, or the page has moved.</p>
        <Link className="btn btn-primary" href="/">Go to Nishpaksh</Link>
      </section>
    </main>
  );
}
