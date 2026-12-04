import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { toast } from "@/components/ui";

const REMEMBER_KEY = "samlaun_remember_user";

export function LoginPage() {
  const { user, loading, login, homePath } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(REMEMBER_KEY) || "";
      if (saved) {
        setUsername(saved);
        setRemember(true);
      }
    } catch {
      /* ignore */
    }
  }, []);

  if (!loading && user) return <Navigate to={homePath} replace />;

  return (
    <div className="login-page">
      <div className="login-ambient" aria-hidden>
        <span className="login-orb login-orb-a" />
        <span className="login-orb login-orb-b" />
        <span className="login-orb login-orb-c" />
      </div>

      <main className="login-frame">
        <section className="login-pane-form">
          <div className="login-form-inner">
            <p className="login-kicker">Food &amp; Beverages · Billing</p>
            <h1 className="login-brand">Samlaun</h1>
            <h2 className="login-heading">Login</h2>
            <p className="login-welcome">
              Welcome. Enter your username and password to open the billing desk.
            </p>

            <form
              className="login-form"
              onSubmit={async (e) => {
                e.preventDefault();
                setBusy(true);
                try {
                  await login(username.trim(), password);
                  try {
                    if (remember) localStorage.setItem(REMEMBER_KEY, username.trim());
                    else localStorage.removeItem(REMEMBER_KEY);
                  } catch {
                    /* ignore */
                  }
                  toast("Welcome back");
                } catch (err) {
                  toast(err instanceof Error ? err.message : "Login failed", "err");
                } finally {
                  setBusy(false);
                }
              }}
            >
              <label className="login-field">
                <span className="login-field-icon" aria-hidden>
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="8" r="3.5" stroke="currentColor" strokeWidth="1.6" />
                    <path
                      d="M5 19.5c1.8-3.2 4.2-4.8 7-4.8s5.2 1.6 7 4.8"
                      stroke="currentColor"
                      strokeWidth="1.6"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                  autoFocus
                  placeholder="Username"
                />
              </label>

              <label className="login-field">
                <span className="login-field-icon" aria-hidden>
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                    <rect
                      x="5"
                      y="11"
                      width="14"
                      height="9"
                      rx="2"
                      stroke="currentColor"
                      strokeWidth="1.6"
                    />
                    <path
                      d="M8 11V8a4 4 0 0 1 8 0v3"
                      stroke="currentColor"
                      strokeWidth="1.6"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  placeholder="Password"
                />
              </label>

              <label className="login-remember">
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                />
                <span>Remember Me</span>
              </label>

              <button
                type="submit"
                className="login-submit"
                disabled={busy || !username || !password}
              >
                {busy ? "Signing in…" : "Login"}
              </button>
            </form>
          </div>
        </section>

        <section className="login-pane-visual" aria-hidden>
          <div className="login-visual-wash" />
          <div className="login-plate-wrap">
            <img src="/login-plate.jpg" alt="" className="login-plate" />
          </div>
          <p className="login-visual-caption">Hospitality, plated.</p>
        </section>
      </main>
    </div>
  );
}
