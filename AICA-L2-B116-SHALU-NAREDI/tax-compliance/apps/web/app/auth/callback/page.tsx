"use client";

import { useEffect, useRef } from "react";

export default function SsoCallbackPage() {
  const handled = useRef(false);

  useEffect(() => {
    if (handled.current) return;
    handled.current = true;

    const token = new URLSearchParams(window.location.hash.slice(1)).get("access_token");
    window.history.replaceState(null, "", window.location.pathname);
    if (!token) {
      window.location.replace("/login?error=sso_failed");
      return;
    }

    localStorage.setItem("access_token", token);
    window.location.replace("/");
  }, []);

  return (
    <main className="login-wrap">
      <div className="login-card">
        <h1>Completing sign-in</h1>
        <p className="muted">Please wait while we return you to the workspace.</p>
      </div>
    </main>
  );
}
