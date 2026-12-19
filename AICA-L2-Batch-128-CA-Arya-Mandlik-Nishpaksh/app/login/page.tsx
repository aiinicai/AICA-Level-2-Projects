import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Icon } from "@/components/icons";
import { DEMO_ACCOUNTS } from "@/lib/demo-accounts";
import { FIRM_ROLE_LABEL, initials } from "@/lib/rules/roles";
import { landingPath } from "@/lib/rules/navigation";
import { getCurrentPerson } from "@/lib/session";
import { signInAsDemo, signInWithMicrosoft } from "./actions";

export const metadata: Metadata = { title: "Sign in" };

const DISCLAIMER =
  "Fictional firm and illustrative data for an academic project. No audit or professional relationship with any named company is implied.";

const ERRORS: Record<string, string> = {
  unknown: "That account is not on the demo list. Choose one of the accounts below.",
  config: "Demo sign-in is not set up on this server yet: DEMO_USER_PASSWORD is missing. See README → Environment variables.",
  signin: "Sign-in failed for that demo account. Check that the seed has been loaded and DEMO_USER_PASSWORD matches it.",
  inactive: "This account is inactive. Ask the Admin to reactivate it.",
  microsoft: "Microsoft 365 sign-in did not complete. Please try again, or use a demo account.",
  email_taken: "Another Nishpaksh account already uses this email address. Ask the Admin to check Users & Roles.",
  ms_disabled: "Microsoft 365 sign-in is switched off by the Admin. Use a demo account for now.",
};

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ error?: string }> }) {
  const person = await getCurrentPerson();
  if (person) redirect(landingPath(person.firm_role));
  const { error } = await searchParams;
  const errorText = error ? ERRORS[error] ?? ERRORS.signin : null;
  const microsoftError = ["microsoft", "email_taken", "ms_disabled"].includes(error ?? "");

  return (
    <div className="login">
      <div className="login-main">
          <div className="login-grid">
            <section className="login-hero">
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <span className="logo" style={{ width: 44, height: 44, background: "#fff", color: "#1F3A5F" }}>
                  <Icon name="scale" size={24} />
                </span>
                <div>
                  <div className="brand-name" style={{ color: "#fff", fontSize: 22, lineHeight: "26px" }}>Nishpaksh</div>
                  <div style={{ fontSize: 13, color: "#C9D6E6" }}>Sahyadri Ledger &amp; Co., Chartered Accountants, Pune</div>
                </div>
              </div>
              <div className="hero-mid">
              <div>
                <h1 style={{ color: "#fff", fontSize: 36, lineHeight: "44px" }}>Sign in to Nishpaksh</h1>
                <p style={{ color: "#D8E2EE", fontSize: 16, lineHeight: "24px", marginTop: 12, maxWidth: 440 }}>
                  Independence declarations, conflict checks and audit workspace clearance for every person and every engagement.
                </p>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 12, maxWidth: 380 }}>
                <form action={signInWithMicrosoft} className="signout-form">
                  <button className="btn" type="submit" style={{ height: 48, background: "#fff", color: "#1F3A5F", fontSize: 15 }}>
                    <Icon name="key" />Sign in with Microsoft 365
                  </button>
                </form>
                {errorText && microsoftError ? (
                  <p role="alert" style={{ fontSize: 13, color: "#fff", fontWeight: 600 }}>{errorText}</p>
                ) : (
                  <p style={{ fontSize: 13, color: "#C9D6E6" }}>Use your firm account. Evaluators can use a demo account on the right.</p>
                )}
              </div>
              </div>
              <div style={{ marginTop: "auto", display: "flex", flexDirection: "column", gap: 10 }}>
                <span style={{ fontSize: 12, fontWeight: 600, letterSpacing: ".06em", textTransform: "uppercase", color: "#A9BBD1" }}>Built for</span>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  {["SQC 1", "SA 200", "SA 220", "ICAI Code of Ethics"].map((t) => (
                    <span key={t} className="tag" style={{ background: "rgba(255,255,255,.12)", color: "#fff" }}>{t}</span>
                  ))}
                </div>
              </div>
            </section>

            <div className="login-right">
            <section className="card flush" aria-labelledby="demo-h">
              <div className="card-h">
                <div>
                  <h2 id="demo-h">Demo accounts</h2>
                  <p className="muted small" style={{ marginTop: 2 }}>Email and password accounts for evaluators. Each opens the app as that person.</p>
                </div>
              </div>
              {errorText && !microsoftError && (
                <div className="banner red" role="alert" style={{ margin: "0 24px 16px", padding: "12px 16px" }}>
                  <div>{errorText}</div>
                </div>
              )}
              <div className="demo-list">
                {DEMO_ACCOUNTS.map((a) => (
                  <div key={a.email} className="list-row" style={{ padding: "10px 24px" }}>
                    <span className="avatar soft">{initials(a.name)}</span>
                    <div className="grow">
                      <div style={{ fontWeight: 500 }}>{a.name}</div>
                      <div style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 2 }}>
                        <span className="role">{FIRM_ROLE_LABEL[a.firm_role]}</span>
                        {a.flags?.map((f) => <span key={f} className="flag">{f}</span>)}
                        {a.note && <span className="small muted">{a.note}</span>}
                      </div>
                    </div>
                    <form action={signInAsDemo} className="signout-form">
                      <input type="hidden" name="email" value={a.email} />
                      <button className="btn btn-secondary btn-sm" type="submit" aria-label={`Sign in as ${a.name}`}>Sign in as</button>
                    </form>
                  </div>
                ))}
              </div>
            </section>
            <div className="banner info" role="note" style={{ alignItems: "center" }}>
              <Icon name="info" size={20} />
              <div><span className="bt" style={{ fontSize: 14 }}>Academic project. </span>{DISCLAIMER}</div>
            </div>
            </div>
          </div>
      </div>
      <footer className="footer">
        <span>{DISCLAIMER}</span>
        <span>Nishpaksh · Sahyadri Ledger &amp; Co., Pune</span>
      </footer>
    </div>
  );
}
