export const courses = ["CA Inter", "CS Executive", "CMA Inter"] as const;
export const subjects = ["Income Tax", "GST"] as const;
export type Course = (typeof courses)[number];
export type Subject = (typeof subjects)[number];

export const chapters: Record<Subject, string[]> = {
  "Income Tax": [
    "Definitions",
    "Residential Status",
    "Income Tax Calculation",
    "Agriculture Income",
    "Income from Salary",
    "Income from House Property",
    "Profits and Gains of Business and Profession (PGBP)",
    "Income from Capital Gains",
    "Income from Other Sources",
    "Clubbing Of Incomes",
    "Treatment of Losses",
    "Deductions from GTI under section 80C to 80U (Chapter VI-A of Income Tax Act, 1961)",
    "New Tax Regime u/s 115BAC(1A)",
    "Alternate Minimum Tax (Sec 115JC to 115JF)",
    "Exempted Incomes",
    "Income Tax Return",
    "Tax Deducted at Source",
    "Advance Tax and Interest Payable",
  ],
  GST: [
    "Basic Concepts of GST",
    "Concept of Supply",
    "Composition Scheme",
    "Place of Supply",
    "Exemptions",
    "Time of Supply",
    "Value of Supply",
    "Input Tax Credit",
    "Registration Under GST",
    "Invoices Under GST",
    "Accounts & Records",
    "E-Way Bill",
    "Payment of GST",
    "TDS and TCS under GST",
    "GST Returns",
  ],
};
