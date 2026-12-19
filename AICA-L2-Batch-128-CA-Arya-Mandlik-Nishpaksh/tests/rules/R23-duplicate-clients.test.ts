/**
 * R23 Duplicate client check on CIN, PAN and normalised name before saving; who may add clients.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import type { Client } from "pg";
import { createFirm, rpc, type Firm } from "../db/firm-fixture";

let f: Firm;
beforeAll(async () => { f = await createFirm(); }, 120_000);
afterAll(async () => { await f?.db.drop(); });

const as = <T>(who: string, fn: (c: Client) => Promise<T>) => f.db.as("authenticated", f.ids[who], fn);
const base = { kind: "client", name: "Sahyadri Dairy Ltd", cin: "U15200MH2012PTC0XXX99", pan: "AAXCS1234D", is_listed: false, is_pie: false, isins: [] };
const save = (c: Client, p: Record<string, unknown>) => rpc<string>(c, "save_client", JSON.stringify({ ...base, ...p }));

describe("R23 duplicate clients", () => {
  it("refuses a PAN that already exists", async () => {
    await expect(as("Neha Joshi", (c) => save(c, { name: "Pavana Textiles Limited", pan: "AAACP0000T" })))
      .rejects.toThrow("DUPLICATE: A client with this PAN already exists: Pavana Textiles Ltd");
  });

  it("refuses a CIN that already exists", async () => {
    await expect(as("Neha Joshi", (c) => save(c, { cin: "l17110mh1985plc0xxxx5" })))
      .rejects.toThrow(/this CIN already exists: Pavana Textiles Ltd/);
  });

  it("refuses the same name written differently (Ltd vs Limited, case, punctuation)", async () => {
    await expect(as("Neha Joshi", (c) => save(c, { name: "PAVANA TEXTILES LIMITED." })))
      .rejects.toThrow(/this name already exists: Pavana Textiles Ltd/);
  });

  it("the live check on the form names the existing client", async () => {
    const rows = await as("Anjali Gokhale", async (c) =>
      (await c.query("select name, matched_on from public.find_client_duplicates($1, $2, $3, null)",
        ["Something else", "", "AAACP0000T"])).rows);
    expect(rows).toEqual([{ name: "Pavana Textiles Ltd", matched_on: "PAN" }]);
  });

  it("saves a genuinely new client with its ISINs and group", async () => {
    const r = await as("Neha Joshi", async (c) => {
      const id = await save(c, { isins: ["INE0PV101018"], new_group_name: "Sahyadri group", group_relation: "parent" });
      return (await c.query(`select c.status, g.name as grp, c.group_relation, array(select isin from public.client_isins where client_id = c.id) as isins
                             from public.clients c join public.client_groups g on g.id = c.group_id where c.id = $1`, [id])).rows[0];
    });
    expect(r).toEqual({ status: "active", grp: "Sahyadri group", group_relation: "parent", isins: ["INE0PV101018"] });
  });

  it("editing a client does not flag the client itself as its own duplicate", async () => {
    await expect(as("Neha Joshi", (c) => save(c, { id: f.clients["Pavana Textiles Ltd"], name: "Pavana Textiles Ltd", cin: "L17110MH1985PLC0XXXX5", pan: "AAACP0000T", is_listed: true })))
      .resolves.toBe(f.clients["Pavana Textiles Ltd"]);
  });

  it("refuses a malformed PAN and ISINs that are not in the ISIN master", async () => {
    await expect(as("Neha Joshi", (c) => save(c, { pan: "12345" }))).rejects.toThrow(/valid PAN/);
    await expect(as("Neha Joshi", (c) => save(c, { isins: ["INE000000000"] }))).rejects.toThrow(/not in the ISIN master/);
  });

  it("a group needs a relation", async () => {
    await expect(as("Neha Joshi", (c) => save(c, { new_group_name: "Sahyadri group" }))).rejects.toThrow(/relation in the group/);
  });

  it("Managers and Staff cannot add clients; the Admin cannot add prospects", async () => {
    await expect(as("Sameer Patwardhan", (c) => save(c, {}))).rejects.toThrow(/Only the Admin and partners/);
    await expect(as("Omkar Dhole", (c) => save(c, {}))).rejects.toThrow(/Only the Admin and partners/);
    await expect(as("Neha Joshi", (c) => save(c, { kind: "prospect", proposed_services: ["Statutory Audit"] }))).rejects.toThrow(/Only partners/);
  });
});
