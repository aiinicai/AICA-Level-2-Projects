// Run with: node --test
const test = require("node:test");
const assert = require("node:assert");
const { calculateGST } = require("./lib/calc.js");

test("adds 18% GST to 1000", () => {
  const r = calculateGST(1000, 18, "add", "intra");
  assert.deepStrictEqual([r.base, r.cgst, r.sgst, r.gst, r.total], [1000, 90, 90, 180, 1180]);
});

test("removes 18% GST from 1000", () => {
  const r = calculateGST(1000, 18, "remove", "inter");
  assert.deepStrictEqual([r.base, r.igst, r.total], [847.46, 152.54, 1000]);
});

test("0% means no GST", () => {
  assert.strictEqual(calculateGST(500, 0, "remove", "intra").gst, 0);
});

test("parts always add up to the total, and CGST equals SGST", () => {
  for (const rate of [0, 0.25, 3, 5, 18, 40]) {
    for (const mode of ["add", "remove"]) {
      for (let paise = 1; paise <= 100000; paise += 37) {
        const r = calculateGST(paise / 100, rate, mode, "intra");
        const p = (x) => Math.round(x * 100);
        assert.strictEqual(p(r.base) + p(r.cgst) + p(r.sgst), p(r.total));
        assert.strictEqual(r.cgst, r.sgst);
      }
    }
  }
});

const { billTotals, amountInWords } = require("./lib/bill.js");

test("adds up a bill with different rates", () => {
  const { totals } = billTotals(
    [
      { price: 1000, qty: 1, rate: 18, mode: "add" },
      { price: 105, qty: 2, rate: 5, mode: "remove" },
    ],
    "intra"
  );
  assert.deepStrictEqual([totals.base, totals.cgst, totals.sgst, totals.total], [1200, 95, 95, 1390]);
});

test("writes amounts in Indian words", () => {
  assert.strictEqual(amountInWords(0), "Rupees Zero Only");
  assert.strictEqual(amountInWords(1180), "Rupees One Thousand One Hundred Eighty Only");
  assert.strictEqual(amountInWords(12500000.5), "Rupees One Crore Twenty Five Lakh and Fifty Paise Only");
});
