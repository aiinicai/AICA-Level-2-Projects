"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Shell } from "../components/Shell";

type Client = { id: string; name: string; pan: string | null };

export default function ClientsPage() {
  const [clients, setClients] = useState<Client[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  async function load() {
    try {
      setClients(await api<Client[]>("/clients"));
      setError("");
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not load clients");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function createClient() {
    if (!name.trim()) return;
    setError("");
    try {
      await api("/clients", { method: "POST", body: JSON.stringify({ name: name.trim() }) });
      setName("");
      await load();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not create client");
    }
  }

  return (
    <Shell>
      <h1>Clients / Entities</h1>
      <div className="card">
        <input placeholder="Client name" value={name} onChange={(e) => setName(e.target.value)} />
        <button type="button" onClick={createClient}>
          Add client
        </button>
        {error && <p className="notice notice--error" role="alert">{error}</p>}
      </div>
      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>PAN</th>
            <th>ID</th>
          </tr>
        </thead>
        <tbody>
          {clients.map((c) => (
            <tr key={c.id}>
              <td>{c.name}</td>
              <td>{c.pan || "—"}</td>
              <td className="muted">{c.id}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Shell>
  );
}