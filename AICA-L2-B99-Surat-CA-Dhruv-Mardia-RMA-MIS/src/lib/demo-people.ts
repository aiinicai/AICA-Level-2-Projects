// Demo people (fictional names in this public copy, demo accounts only). Shared by the seeder and the login page.
// The real demo password is set in the deployed app and is not published here.
export const DEMO_PASSWORD = "CHANGE-ME-demo-password";

export type DemoPerson = {
  email: string;
  full_name: string;
  designation: string;
  level: string;
  team: string; // team code
  role: "partner" | "team_head" | "staff";
  is_team_head: boolean;
  monthly_cost: number;
  skills: Record<string, number>;
};

const SK = {
  GST: { gst_return: 5, gst_annual: 4, tds: 2, advance_tax: 2, itr: 2, audit: 2, roc: 1 },
  IT: { gst_return: 2, gst_annual: 1, tds: 4, advance_tax: 4, itr: 5, audit: 2, roc: 1 },
  TDS: { gst_return: 1, gst_annual: 1, tds: 5, advance_tax: 3, itr: 3, audit: 1, roc: 1 },
  AUD: { gst_return: 2, gst_annual: 3, tds: 2, advance_tax: 2, itr: 3, audit: 5, roc: 3 },
  ROC: { gst_return: 2, gst_annual: 2, tds: 2, advance_tax: 1, itr: 2, audit: 3, roc: 5 },
  PF: { gst_return: 1, gst_annual: 1, tds: 1, advance_tax: 2, itr: 2, audit: 3, roc: 3, general: 5 },
  OPS: { gst_return: 1, gst_annual: 1, tds: 1, advance_tax: 1, itr: 1, audit: 1, roc: 1, general: 5 },
  ALL: { gst_return: 5, gst_annual: 5, tds: 5, advance_tax: 5, itr: 5, audit: 5, roc: 5, general: 5 },
};
const lower = (s: Record<string, number>, by: number) =>
  Object.fromEntries(Object.entries(s).map(([k, v]) => [k, Math.max(1, v - by)]));

const p = (
  first: string, full_name: string, designation: string, level: string, team: string,
  role: DemoPerson["role"], monthly_cost: number, skills: Record<string, number>, is_team_head = false,
): DemoPerson => ({ email: `${first}@rma-demo.in`, full_name, designation, level, team, role, is_team_head, monthly_cost, skills });

export const DEMO_PEOPLE: DemoPerson[] = [
  p("rajeev", "CA RajeevJi Mardia", "Partner", "Partner", "AUD", "partner", 250000, SK.ALL),
  p("dhruv", "CA Dhruv Mardia", "Partner", "Partner", "IT", "partner", 250000, SK.ALL),
  p("meera", "CA Meera Desai", "Audit Head", "Head", "AUD", "team_head", 85000, SK.AUD, true),
  p("karan", "Karan", "Income Tax Head", "Head", "IT", "team_head", 70000, SK.IT, true),
  p("nisha", "Nisha Mehta", "GST Head", "Head", "GST", "team_head", 75000, SK.GST, true),
  p("suresh", "Suresh Iyer", "Accounts Manager", "Head", "ROC", "team_head", 65000, SK.ROC, true),
  p("vikram", "Vikram Joshi", "Project Finance Head", "Head", "PF", "team_head", 80000, SK.PF, true),
  p("anita", "Anita Shah", "Operations Head", "Head", "OPS", "team_head", 60000, SK.OPS, true),
  p("pooja", "Pooja Trivedi", "GST Manager", "Manager", "GST", "staff", 45000, SK.GST),
  p("rohan", "Rohan Sheth", "GST Executive", "Executive", "GST", "staff", 26000, lower(SK.GST, 1)),
  p("kavya", "Kavya Nair", "Income Tax Executive", "Executive", "IT", "staff", 30000, SK.IT),
  p("isha", "Isha Pandya", "Income Tax Executive", "Executive", "IT", "staff", 26000, lower(SK.IT, 1)),
  p("tanvi", "Tanvi Bhatt", "Income Tax Executive", "Executive", "IT", "staff", 24000, lower(SK.IT, 1)),
  p("arjun", "Arjun Rao", "TDS Executive", "Executive", "TDS", "staff", 24000, SK.TDS),
  p("divya", "Divya Menon", "TDS Head", "Head", "TDS", "team_head", 55000, SK.TDS, true),
  p("aman", "Aman Kapoor", "Article Assistant", "Article", "AUD", "staff", 12000, lower(SK.AUD, 2)),
  p("nikhil", "Nikhil Bansal", "Article Assistant", "Article", "AUD", "staff", 10000, lower(SK.AUD, 2)),
  p("tarun", "Tarun Verma", "Article Assistant", "Article", "AUD", "staff", 9000, lower(SK.AUD, 3)),
  p("riya", "Riya Parikh", "Article Assistant", "Article", "IT", "staff", 11000, { ...lower(SK.IT, 1), advance_tax: 4, itr: 4 }),
  p("faisal", "Faisal Khan", "Article Assistant", "Article", "IT", "staff", 9000, lower(SK.IT, 2)),
  p("manish", "Manish Agarwal", "Article Assistant", "Article", "GST", "staff", 10000, lower(SK.GST, 2)),
  p("imran", "Imran Qureshi", "Article Assistant", "Article", "GST", "staff", 8000, lower(SK.GST, 2)),
  p("sneha", "Sneha Kulkarni", "Article Assistant", "Article", "ROC", "staff", 9000, lower(SK.ROC, 2)),
];

export const DEMO_LOGINS = [
  { label: "Partner – Dhruv", email: "dhruv@rma-demo.in" },
  { label: "Team Head – Nisha (GST)", email: "nisha@rma-demo.in" },
  { label: "Staff – Riya (Article Assistant)", email: "riya@rma-demo.in" },
];
