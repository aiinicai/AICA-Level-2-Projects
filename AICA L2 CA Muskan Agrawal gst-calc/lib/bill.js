// Adds up a bill with many items, and writes amounts in words.
const { calculateGST } = require("./calc");

// Each item: { name, price, qty, rate, mode }
function billTotals(items, supply) {
  const lines = items.map((item) => ({
    ...item,
    ...calculateGST(item.price * item.qty, item.rate, item.mode, supply),
  }));

  // Add in paise so decimals stay exact.
  const sum = (key) => lines.reduce((t, line) => t + Math.round(line[key] * 100), 0) / 100;
  const totals = {};
  for (const key of ["base", "cgst", "sgst", "igst", "gst", "total"]) totals[key] = sum(key);
  return { lines, totals };
}

const ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
  "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"];
const TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];

// Indian system: thousand, lakh, crore.
function numberWords(n) {
  if (n < 20) return ONES[n];
  if (n < 100) return [TENS[Math.floor(n / 10)], ONES[n % 10]].filter(Boolean).join(" ");
  for (const [size, name] of [[10000000, "Crore"], [100000, "Lakh"], [1000, "Thousand"], [100, "Hundred"]]) {
    if (n >= size) {
      return [numberWords(Math.floor(n / size)), name, numberWords(n % size)].filter(Boolean).join(" ");
    }
  }
}

function amountInWords(amount) {
  const paise = Math.round(amount * 100);
  const rupees = Math.floor(paise / 100);
  const rest = paise % 100;
  const main = `Rupees ${numberWords(rupees) || "Zero"}`;
  return rest ? `${main} and ${numberWords(rest)} Paise Only` : `${main} Only`;
}

module.exports = { billTotals, amountInWords };
