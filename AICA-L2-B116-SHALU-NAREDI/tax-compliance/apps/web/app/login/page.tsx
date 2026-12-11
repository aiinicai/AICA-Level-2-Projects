"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, beginSso, login } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [error, setError] = useState("");
  const [ssoAvailable, setSsoAvailable] = useState(false);
  const [ssoCheckFailed, setSsoCheckFailed] = useState(false);

  useEffect(() => {
    const loginError = new URLSearchParams(window.location.search).get("error");
    if (loginError === "sso_failed") {
      setError("Organization sign-in failed. Use an active account with a verified email or contact your administrator.");
    } else if (loginError === "sso_unavailable") {
      setError("Organization sign-in is not configured. Use your email and password.");
    }

    api<{ sso_enabled: boolean }>("/auth/methods")
      .then(({ sso_enabled }) => setSsoAvailable(sso_enabled))
      .catch(() => setSsoCheckFailed(true));
  }, []);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      await login(String(fd.get("email")), String(fd.get("password")));
      router.push("/");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Sign-in failed");
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="login-mark" aria-hidden="true">Tax Compliance · India</div>
        <h1>Welcome back</h1>
        <p className="muted">Sign in to your compliance workspace.</p>
        <form onSubmit={onSubmit}>
          <label htmlFor="email">Email</label>
          <input id="email" name="email" type="email" autoComplete="username" required />
          <label htmlFor="password">Password</label>
          <input id="password" name="password" type="password" autoComplete="current-password" required />
          {error && <p className="notice notice--error" role="alert">{error}</p>}
          <button type="submit">Sign in</button>
        </form>
        {ssoAvailable && (
          <button type="button" className="sso-button" onClick={beginSso}>
            Continue with organization SSO
          </button>
        )}
        {ssoCheckFailed && (
          <p className="muted" role="status">
            SSO availability could not be checked. Email and password sign-in remains available.
          </p>
        )}
      </div>
    </div>
  );
}