// Saves the receipt on screen as a PDF file.
// It takes a picture of the receipt, so ₹, Hindi text and fonts look exactly the same.
export async function downloadPdf(node, firmName) {
  // Loaded only when needed, so the page opens faster.
  const [{ toPng }, { jsPDF }] = await Promise.all([import("html-to-image"), import("jspdf")]);

  node.classList.add("exporting"); // hides the × buttons and empty fields
  try {
    await document.fonts.ready;
    const { offsetWidth: w, offsetHeight: h } = node;
    const image = await toPng(node, {
      pixelRatio: 3,
      width: w,
      height: h,
      backgroundColor: "#fffefb",
      style: { margin: "0" },
    });

    // The page is as tall as the bill, so long bills are never cut off or shrunk.
    const width = 100; // mm
    const height = (h / w) * width;
    const pdf = new jsPDF({ unit: "mm", format: [width, height], orientation: height >= width ? "p" : "l" });
    pdf.addImage(image, "PNG", 0, 0, width, height, undefined, "FAST"); // "FAST" compresses the picture

    const safeName = firmName.trim().replace(/[\\/:*?"<>|]+/g, " ").replace(/\s+/g, "-") || "bill";
    pdf.save(`${safeName}-${new Date().toLocaleDateString("en-CA")}.pdf`);
  } finally {
    node.classList.remove("exporting");
  }
}
