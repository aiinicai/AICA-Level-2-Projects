// The GST maths. Nothing here touches the page, so it is easy to test.
//
// Add GST:    GST = amount x rate / 100          total = amount + GST
// Remove GST: base = total x 100 / (100 + rate)  GST = total - base

// Money is worked out in paise (whole numbers) to avoid decimal errors.
function roundPaise(value) {
  return Math.round(value + 1e-7);
}

// mode: "add" or "remove"
// supply: "intra" (same state: CGST + SGST) or "inter" (other state: IGST)
function calculateGST(amount, rate, mode, supply) {
  const paise = roundPaise(amount * 100);
  const exactGst =
    mode === "add" ? (paise * rate) / 100 : (paise * rate) / (100 + rate);

  // Within a state, CGST and SGST must be equal, so round one half and double it.
  const half = roundPaise(exactGst / 2);
  const gst = supply === "intra" ? half * 2 : roundPaise(exactGst);

  const base = mode === "add" ? paise : paise - gst;
  const total = mode === "add" ? paise + gst : paise;

  return {
    base: base / 100,
    gst: gst / 100,
    total: total / 100,
    cgst: supply === "intra" ? half / 100 : 0,
    sgst: supply === "intra" ? half / 100 : 0,
    igst: supply === "inter" ? gst / 100 : 0,
  };
}

// Lets test.js use this file in Node. The browser skips this line.
if (typeof module !== "undefined") module.exports = { calculateGST };
