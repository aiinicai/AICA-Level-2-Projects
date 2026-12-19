/**
 * Clients, engagements, engagement types and settings for the demo firm
 * (DESIGN_BRIEF.md §6; the clients list S11 and client detail S12).
 * CIN, PAN and the fictional companies' ISINs are illustrative.
 */

export const SETTINGS: Record<string, unknown> = {
  firm: { name: "Sahyadri Ledger & Co.", description: "Chartered Accountants", city: "Pune" },
  risk_partner_label: "Risk Partner",
  financial_year: { start_month: 4, annual_launch: "04-01", annual_due: "04-30" },
  due_days: { new_joiner: 7, engagement: 3 },
  reminders: {
    at_issue: true,
    days_before_due: [7, 2],
    on_due_date: true,
    every_days_after_due: 3,
    escalate_engagement_partner_after_days: 3,
    escalate_risk_partner_after_days: 10,
  },
  retention_years: 7,
  disclaimer:
    "Fictional firm and illustrative data for an academic project. No audit or professional relationship with any named company is implied.",
  extensions: {
    cas_import: false,
    in_app_notifications: false,
    teams_alerts: false,
    rotation_tracking: false,
    entra_groups: false,
  },
};

export interface SeedEngagementType {
  name: string;
  is_assurance: boolean;
  /** Section 144, Companies Act 2013 — prohibited non-audit services for audit clients. */
  prohibited: boolean;
  /** Makes the firm the company's auditor for Section 144 (prohibited services are blocked against it). */
  statutory_audit?: boolean;
}

export const ENGAGEMENT_TYPES: SeedEngagementType[] = [
  { name: "Statutory Audit", is_assurance: true, prohibited: false, statutory_audit: true },
  { name: "Limited Review", is_assurance: true, prohibited: false, statutory_audit: true },
  { name: "Tax Audit", is_assurance: true, prohibited: false },
  { name: "Certification", is_assurance: true, prohibited: false },
  { name: "Tax Advisory", is_assurance: false, prohibited: false },
  { name: "Accounting Outsourcing", is_assurance: false, prohibited: true },
  { name: "Internal Audit", is_assurance: false, prohibited: true },
  { name: "Financial Information System Design", is_assurance: false, prohibited: true },
  { name: "Actuarial Services", is_assurance: false, prohibited: true },
  { name: "Investment Advisory", is_assurance: false, prohibited: true },
  { name: "Investment Banking", is_assurance: false, prohibited: true },
  { name: "Outsourced Financial Services", is_assurance: false, prohibited: true },
  { name: "Management Services", is_assurance: false, prohibited: true },
];

/** Illustrative ISINs for the fictional listed companies (not in the NSE list). */
export const DEMO_ISINS = [
  { isin: "INE0IM101013", company_name: "Indrayani Motors Limited", symbol: "INDRAYANI" },
  { isin: "INE0PV101018", company_name: "Pavana Textiles Limited", symbol: "PAVANATEX" },
  { isin: "INE0MM101015", company_name: "Mula Mutha Renewables Limited", symbol: "MULAMUTHA" },
];

/** Real listed companies used for the ISIN auto-flag story (from the NSE list). */
export const REAL_ISINS = [
  { isin: "INE0LEZ01016", company_name: "Ather Energy Limited", symbol: "ATHERENERG", series: "EQ", listed_on: "2025-05-06", face_value: 1 },
  { isin: "INE917I01010", company_name: "Bajaj Auto Limited", symbol: "BAJAJ-AUTO", series: "EQ", listed_on: "2008-05-26", face_value: 10 },
  { isin: "INE262H01021", company_name: "Persistent Systems Limited", symbol: "PERSISTENT", series: "EQ", listed_on: "2010-04-06", face_value: 5 },
  { isin: "INE04I401011", company_name: "KPIT Technologies Limited", symbol: "KPITTECH", series: "EQ", listed_on: "2019-04-22", face_value: 10 },
];

export interface SeedClient {
  name: string;
  cin: string;
  pan: string;
  is_listed: boolean;
  is_pie: boolean;
  status: "active" | "inactive" | "prospect";
  group?: { name: string; relation: "parent" | "subsidiary" | "associate" };
  partner: string | null;
  isins: string[];
  proposed_services?: string[];
  created_by: string;
}

export const CLIENTS: SeedClient[] = [
  { name: "Ather Energy Ltd", cin: "L40100KA2013PLC0XXXX1", pan: "AAJCA0000A", is_listed: true, is_pie: true, status: "active", partner: "CA Anjali Gokhale", isins: ["INE0LEZ01016"], created_by: "CA Anjali Gokhale" },
  { name: "Indrayani Motors Ltd", cin: "L34100MH1998PLC0XXXX2", pan: "AAACI0000X", is_listed: true, is_pie: true, status: "active", group: { name: "Indrayani group", relation: "parent" }, partner: "CA Vikram Deshpande", isins: ["INE0IM101013"], created_by: "CA Vikram Deshpande" },
  { name: "Indrayani Components Pvt Ltd", cin: "U34300MH2006PTC0XXXX3", pan: "AABCI0000C", is_listed: false, is_pie: false, status: "active", group: { name: "Indrayani group", relation: "subsidiary" }, partner: "CA Vikram Deshpande", isins: [], created_by: "CA Vikram Deshpande" },
  { name: "Kalyani Agro Foods Pvt Ltd", cin: "U15100MH2010PTC0XXXX4", pan: "AADCK0000F", is_listed: false, is_pie: false, status: "active", partner: "CA Anjali Gokhale", isins: [], created_by: "Neha Joshi" },
  { name: "Pavana Textiles Ltd", cin: "L17110MH1985PLC0XXXX5", pan: "AAACP0000T", is_listed: true, is_pie: false, status: "active", partner: "CA Meera Kulkarni", isins: ["INE0PV101018"], created_by: "Neha Joshi" },
  // Real listed companies (Pune-based), for ISIN auto-flagging demos. Names and ISINs from the NSE list;
  // CIN and PAN are masked placeholders, not the companies' real numbers.
  { name: "Bajaj Auto Ltd", cin: "L65993PN2007PLC0XXXX8", pan: "AAFCB0000B", is_listed: true, is_pie: true, status: "active", partner: "CA Vikram Deshpande", isins: ["INE917I01010"], created_by: "Neha Joshi" },
  { name: "Persistent Systems Ltd", cin: "L72300PN1990PLC0XXXX9", pan: "AABCP0000P", is_listed: true, is_pie: true, status: "active", partner: "CA Meera Kulkarni", isins: ["INE262H01021"], created_by: "Neha Joshi" },
  { name: "KPIT Technologies Ltd", cin: "L74999PN2018PLC0XXX10", pan: "AAGCK0000K", is_listed: true, is_pie: true, status: "active", partner: "CA Anjali Gokhale", isins: ["INE04I401011"], created_by: "Neha Joshi" },
  { name: "Sinhagad Logistics LLP", cin: "LLPIN AAB-0XX6", pan: "ABQFS0000L", is_listed: false, is_pie: false, status: "inactive", partner: null, isins: [], created_by: "Neha Joshi" },
  { name: "Mula Mutha Renewables Ltd", cin: "L40106MH2015PLC0XXXX7", pan: "AAFCM0000R", is_listed: true, is_pie: true, status: "prospect", partner: "CA Anjali Gokhale", isins: ["INE0MM101015"], proposed_services: ["Statutory Audit"], created_by: "CA Anjali Gokhale" },
];

export interface SeedEngagement {
  code: string;
  client: string;
  type: string;
  title: string;
  engagement_partner: string;
  partner_start_year: number;
  eqcr: string | null;
  managers: string[];
  seniors: string[];
  articles: string[];
}

/** FY 2026-27 engagements (DESIGN_BRIEF.md §6). Teams use only the 12 demo accounts (Arya, 15 Dec 2026). */
export const ENGAGEMENTS: SeedEngagement[] = [
  { code: "ENG-0142", client: "Ather Energy Ltd", type: "Statutory Audit", title: "Statutory Audit", engagement_partner: "CA Anjali Gokhale", partner_start_year: 2024, eqcr: "CA Rohit Bapat",
    managers: ["Sameer Patwardhan"], seniors: ["Aditya Sathe"], articles: [] },
  { code: "ENG-0143", client: "Ather Energy Ltd", type: "Limited Review", title: "Limited Review Q2", engagement_partner: "CA Anjali Gokhale", partner_start_year: 2024, eqcr: "CA Rohit Bapat",
    managers: ["Sameer Patwardhan"], seniors: [], articles: [] },
  { code: "ENG-0150", client: "Indrayani Motors Ltd", type: "Statutory Audit", title: "Statutory Audit", engagement_partner: "CA Vikram Deshpande", partner_start_year: 2022, eqcr: "CA Rohit Bapat",
    managers: ["Pooja Ranade"], seniors: ["Aditya Sathe"], articles: [] },
  { code: "ENG-0151", client: "Indrayani Components Pvt Ltd", type: "Tax Audit", title: "Tax Audit", engagement_partner: "CA Vikram Deshpande", partner_start_year: 2023, eqcr: null,
    managers: ["Pooja Ranade"], seniors: ["Kavya Iyer"], articles: [] },
  { code: "ENG-0160", client: "Kalyani Agro Foods Pvt Ltd", type: "Accounting Outsourcing", title: "Accounting Outsourcing", engagement_partner: "CA Anjali Gokhale", partner_start_year: 2025, eqcr: null,
    managers: [], seniors: ["Omkar Dhole"], articles: ["Rahul Mehendale"] },
  { code: "ENG-0161", client: "Pavana Textiles Ltd", type: "Internal Audit", title: "Internal Audit", engagement_partner: "CA Meera Kulkarni", partner_start_year: 2025, eqcr: null,
    managers: [], seniors: [], articles: [] },
];
