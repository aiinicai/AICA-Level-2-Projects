/* CompliDesk AI - rule book.
   Position of law: Companies Act, 2013 and Rules as on 11-12-2026. The Corporate Laws
   (Amendment) Bill, 2026 (Bill No. 85 of 2026) is pending and is NOT reflected.
   Verify every provision with the bare Act (indiacode.nic.in) and MCA (mca.gov.in). */
(function (CD) {
  "use strict";
  const L = (CD.LAW = {});
  L.APP = "CompliDesk AI";
  L.VERSION = "2.0";
  L.AS_ON = "11-12-2026";

  L.RULES = {
    AGM: { title: "Hold Annual General Meeting", form: "-", provision: "Section 96(1)", basis: "First AGM within 9 months from close of first FY; thereafter within 6 months from close of FY and not more than 15 months between two AGMs. ROC may extend by up to 3 months (not first AGM). OPC exempt." },
    "AOC-4": { title: "File financial statements with Registrar", form: "AOC-4", provision: "Section 137(1)", basis: "Within 30 days of AGM; where AGM not held, within 30 days from the last date on which AGM should have been held. OPC: within 180 days from close of FY." },
    "MGT-7": { title: "File annual return", form: "MGT-7 / MGT-7A", provision: "Section 92(4); Rule 11, Companies (Management and Administration) Rules, 2014", basis: "Within 60 days from AGM, or from the date on which AGM should have been held. MGT-7A for OPC and small company." },
    "ADT-1": { title: "Notice of appointment of auditor", form: "ADT-1", provision: "Section 139(1) & 139(8); Rule 4(2), Companies (Audit and Auditors) Rules, 2014", basis: "Within 15 days of the meeting in which the auditor is appointed (including casual vacancy)." },
    "DPT-3": { title: "Return of deposits / outstanding receipts", form: "DPT-3", provision: "Section 73; Rule 16, Companies (Acceptance of Deposits) Rules, 2014", basis: "On or before 30 June every year, for information as on 31 March." },
    "MSME-1": { title: "Half-yearly return of dues to micro and small enterprises", form: "MSME-1", provision: "Section 405; Specified Companies (Furnishing of information about payment to micro and small enterprise suppliers) Order, 2019", basis: "Where dues to micro/small suppliers exceed 45 days. Apr-Sep by 31 October; Oct-Mar by 30 April." },
    BM: { title: "Board meetings", form: "-", provision: "Section 173(1), 173(5); SS-1", basis: "First meeting within 30 days of incorporation; four meetings a year with not more than 120 days between two meetings. OPC, small, dormant and start-up private company: one meeting in each half of the calendar year, gap at least 90 days. OPC with one director: not applicable." },
    "MBP-1": { title: "Disclosure of interest by directors", form: "MBP-1", provision: "Section 184(1); Rule 9(1), Companies (Meetings of Board and its Powers) Rules, 2014", basis: "At the first Board meeting in which the director participates and at the first Board meeting of every FY." },
    MIN: { title: "Minutes", form: "-", provision: "Section 118(1); SS-1, SS-2", basis: "Minutes to be prepared and signed within 30 days of the meeting." },
    "DIR-8": { title: "Intimation of non-disqualification", form: "DIR-8", provision: "Section 164(2); Rule 14(1), Companies (Appointment and Qualification of Directors) Rules, 2014", basis: "Before appointment or re-appointment." },
    "DIR-2": { title: "Consent to act as director", form: "DIR-2", provision: "Section 152(5); Rule 8, Companies (Appointment and Qualification of Directors) Rules, 2014", basis: "Consent in DIR-2 before appointment; filed with ROC through DIR-12 within 30 days." },
    "DIR-12": { title: "Particulars of appointment / change / cessation of directors and KMP", form: "DIR-12", provision: "Sections 168 & 170(2); Rules 15 & 18, Companies (Appointment and Qualification of Directors) Rules, 2014", basis: "Within 30 days of appointment, change in designation or cessation of a director or KMP." },
    "MR-1": { title: "Return of appointment of MD / WTD / Manager", form: "MR-1", provision: "Section 196(4); Rule 3, Companies (Appointment and Remuneration of Managerial Personnel) Rules, 2014", basis: "Within 60 days of appointment. Private companies are exempt from section 196(4) and (5) (notification dated 05-06-2015)." },
    "DIR-3 KYC": { title: "Director KYC (DIR-3-KYC-Web)", form: "DIR-3-KYC-Web", provision: "Rule 12A, Companies (Appointment and Qualification of Directors) Rules, 2014, as substituted by G.S.R. 943(E) dated 31-12-2025 (w.e.f. 31-03-2026)", basis: "Once every three consecutive FYs, by 30 June of the year following the third FY. Changes in mobile, e-mail or address within 30 days." },
    S161: { title: "Additional director to be regularised", form: "-", provision: "Section 161(1); Section 152(2)", basis: "Additional director holds office up to the next AGM or the last date on which it should have been held, whichever is earlier." },
    S165: { title: "Limit on number of directorships", form: "-", provision: "Section 165(1)", basis: "Not more than 20 companies (dormant excluded), of which not more than 10 public companies (private holding/subsidiary of public counted)." },
    S164: { title: "Disqualification for non-filing", form: "-", provision: "Section 164(2)(a)", basis: "Financial statements or annual returns not filed for any continuous period of three FYs: directors ineligible for five years." },
    S149: { title: "Board composition", form: "-", provision: "Section 149(1), 149(3), 149(4); Rules 3 & 4, Companies (Appointment and Qualification of Directors) Rules, 2014", basis: "Minimum directors: public 3, private 2, OPC 1. At least one director resident in India (182 days in FY). Independent directors (at least 2) and a woman director for public companies above prescribed thresholds." },
    S203: { title: "Whole-time key managerial personnel", form: "-", provision: "Section 203; Rules 8 & 8A, Companies (Appointment and Remuneration of Managerial Personnel) Rules, 2014", basis: "Listed companies and public companies with paid-up capital of Rs. 10 crore or more: MD/CEO/Manager (or WTD), CS and CFO. Other companies with paid-up capital of Rs. 10 crore or more: whole-time CS." },
    "SH-7": { title: "Notice of alteration of share capital", form: "SH-7", provision: "Sections 61 & 64(1)", basis: "Within 30 days of the alteration (e.g. increase in authorised capital)." },
    "MGT-14": { title: "Filing of resolutions", form: "MGT-14", provision: "Section 117(1), 117(3)", basis: "Within 30 days of passing special resolutions and other specified resolutions. Private companies are exempt from filing Board resolutions under section 179(3) (s.117(3)(g), notification dated 05-06-2015)." },
    "PAS-3": { title: "Return of allotment", form: "PAS-3", provision: "Section 39(4) & Rule 12; Section 42(9) for private placement, Companies (Prospectus and Allotment of Securities) Rules, 2014", basis: "Within 30 days of allotment; within 15 days of allotment for private placement." },
    S56: { title: "Delivery of share certificates", form: "-", provision: "Section 56(4)(a); Rules 9A / 9B, Companies (Prospectus and Allotment of Securities) Rules, 2014", basis: "Certificates within two months of allotment where issued in physical form. Public companies and private companies other than small companies: securities to be issued in dematerialised form (verify applicability)." },
    S62: { title: "Rights issue offer period", form: "-", provision: "Section 62(1)(a), 62(2)", basis: "Offer open not less than 15 days (or lesser number of days as prescribed) and not exceeding 30 days; letter of offer to reach members at least 3 days before opening. Private companies: lesser periods where 90% of members consent in writing or electronic mode." },
    S42: { title: "Private placement allotment", form: "-", provision: "Section 42(6); Rule 14, Companies (Prospectus and Allotment of Securities) Rules, 2014", basis: "Allot within 60 days of receipt of application money, else refund within 15 days thereafter. Offer letter in PAS-4; record in PAS-5; special resolution of members." },
  };

  L.EVENT_RULES = {
    AGM_NOTICE_DAYS: [21, "Section 101(1): 21 clear days' notice of general meeting (shorter notice with consent of at least 95% of members entitled to vote)."],
    BM_NOTICE_DAYS: [7, "Section 173(3): at least 7 days' notice of Board meeting."],
    MINUTES_DAYS: [30, "Section 118(1): minutes within 30 days of conclusion of the meeting."],
  };

  /* Fees - Companies (Registration Offices and Fees) Rules, 2014 */
  L.NORMAL_FEE_SLABS = [[100000, 200], [500000, 300], [2500000, 400], [10000000, 500], [Infinity, 600]];
  L.PER_DAY_FEE_FORMS = { "AOC-4": 100, "MGT-7": 100 };
  L.MULTIPLE_SLABS = [[30, 2], [60, 4], [90, 6], [180, 10], [Infinity, 12]];
  L.DIR3_KYC_LATE_FEE = 5000;
  L.NO_FEE_FORMS = { "MSME-1": 1 };
  L.FEE_NOTE = "Fee estimates are indicative (Companies (Registration Offices and Fees) Rules, 2014). Confirm on the MCA21 fee calculator.";

  /* Designations for directors and KMP */
  L.DESIGNATIONS = [
    "Director", "Additional Director", "Managing Director", "Whole-time Director", "Independent Director",
    "Nominee Director", "Alternate Director", "Manager", "Chief Executive Officer", "Chief Financial Officer", "Company Secretary",
  ];
  L.KMP = ["Managing Director", "Whole-time Director", "Manager", "Chief Executive Officer", "Chief Financial Officer", "Company Secretary"];
  L.MANAGERIAL = ["Managing Director", "Whole-time Director", "Manager"];
  L.NON_DIRECTOR = ["Manager", "Chief Executive Officer", "Chief Financial Officer", "Company Secretary"];
  L.isDirector = (designation) => !L.NON_DIRECTOR.includes(designation);
  L.CESSATION_REASONS = ["Resignation (s.168)", "Removal (s.169)", "Completion of term", "Vacation of office (s.167)", "Disqualification (s.164)", "Not regularised at AGM (s.161)", "Death"];

  /* Registrations and authorisations under various statutes */
  L.STATUTES = [
    { id: "gst", group: "GST, PAN/TAN, Income-tax/TDS", label: "GST registration, returns and authorised signatory", text: "registration, amendment, cancellation, filing of returns, replies and other documents, and acting as Authorised Signatory of the Company on the GST portal, under the Central Goods and Services Tax Act, 2017, the Karnataka Goods and Services Tax Act, 2017, the Integrated Goods and Services Tax Act, 2017 and the rules made thereunder" },
    { id: "pan_tan", group: "GST, PAN/TAN, Income-tax/TDS", label: "PAN / TAN application and correction", text: "application for, and correction of, the Permanent Account Number (PAN) and the Tax Deduction and Collection Account Number (TAN) of the Company" },
    { id: "income_tax", group: "GST, PAN/TAN, Income-tax/TDS", label: "Income-tax and TDS/TCS returns and representation", text: "filing of returns of income, statements of tax deducted or collected at source, replies, appeals and other documents, and representing the Company before the income-tax authorities, under the Income-tax Act, 2025 (and the Income-tax Act, 1961 in respect of periods up to 31 March 2026)" },
    { id: "pf", group: "PF, ESI, Professional Tax (KA)", label: "Provident Fund (EPFO)", text: "registration, filing of returns and other compliances under the Employees' Provident Funds and Miscellaneous Provisions Act, 1952 and the schemes framed thereunder" },
    { id: "esi", group: "PF, ESI, Professional Tax (KA)", label: "Employees' State Insurance (ESIC)", text: "registration, filing of returns and other compliances under the Employees' State Insurance Act, 1948" },
    { id: "pt_ka", group: "PF, ESI, Professional Tax (KA)", label: "Professional Tax - Karnataka", text: "registration, enrolment, payment and filing of returns under the Karnataka Tax on Professions, Trades, Callings and Employments Act, 1976" },
    { id: "shops_ka", group: "Shops & Est., Udyam, IEC, FSSAI", label: "Shops & Establishments - Karnataka", text: "registration, renewal and other compliances under the Karnataka Shops and Commercial Establishments Act, 1961" },
    { id: "udyam", group: "Shops & Est., Udyam, IEC, FSSAI", label: "Udyam registration (MSME)", text: "registration and updation on the Udyam Registration portal under the Micro, Small and Medium Enterprises Development Act, 2006" },
    { id: "iec", group: "Shops & Est., Udyam, IEC, FSSAI", label: "Importer-Exporter Code (IEC)", text: "obtaining, updating and renewing the Importer-Exporter Code under the Foreign Trade (Development and Regulation) Act, 1992" },
    { id: "fssai", group: "Shops & Est., Udyam, IEC, FSSAI", label: "FSSAI licence / registration", text: "obtaining and renewing licence or registration under the Food Safety and Standards Act, 2006" },
    { id: "trade", group: "Shops & Est., Udyam, IEC, FSSAI", label: "Trade licence (local authority)", text: "obtaining and renewing the trade licence and other licences from the local municipal authority" },
  ];
})((globalThis.CD = globalThis.CD || {}));
