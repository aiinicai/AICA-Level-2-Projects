import Link from "next/link";
import { Icon } from "@/components/icons";

/** Shown inside the app when a page does not exist or is not in the person's menu. */
export default function NotFound() {
  return (
    <>
      <div className="phead"><div><h1>Page not found</h1></div></div>
      <section className="card phase-note" aria-label="Page not found">
        <span className="pn-icon"><Icon name="alert" size={20} /></span>
        <div className="grow">
          <h2>This page does not exist, or it is not open to your role</h2>
          <p className="muted" style={{ marginTop: 4, maxWidth: 720 }}>Use the menu on the left, or go back to your start page.</p>
        </div>
        <Link className="btn btn-secondary btn-sm" href="/">Go to my start page</Link>
      </section>
    </>
  );
}
