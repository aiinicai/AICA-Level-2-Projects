package com.samlaun.billing.local

import com.google.gson.JsonObject

/** 80mm thermal HTML (matches PC invoice_thermal.html) + Wi‑Fi print button. */
object PrintDocs {

    fun invoiceHtml(db: LocalDb, invNo: String): String {
        val billing = LocalBilling(db)
        val detail = billing.getInvoiceDetail(invNo)
        val inv = detail.getAsJsonObject("invoice")
        val items = detail.getAsJsonArray("items")
        val s = db.readSettings()
        val biz = s.str("Business Name").ifBlank { s.str("Bill Title") }
        val billTitle = s.str("Bill Title")
        val rows = StringBuilder()
        var i = 1
        var qtySum = 0.0
        for (el in items) {
            val it = el.asJsonObject
            val qty = it.str("Qty")
            qtySum += qty.toDoubleOrNull() ?: 0.0
            val mrp = if (it.str("Tax Type").equals("MRP", true)) " (On MRP)" else ""
            rows.append(
                "<tr><td class='sn'>$i</td><td>${esc(it.str("Item Name"))}$mrp</td>" +
                    "<td class='qty'>${esc(qty)}</td>" +
                    "<td class='rate'>${esc(money(it.str("Rate")))}</td>" +
                    "<td class='amt'>${esc(money(it.str("Amount")))}</td></tr>",
            )
            i++
        }
        val wm = inv.str("Payment Status").ifBlank { "PENDING" }.uppercase()
        val wmLine =
            if (wm != "PAID") {
                "<div class=\"c muted\">This Is A ${wm.lowercase().replaceFirstChar { it.titlecase() }} Copy.</div>"
            } else {
                ""
            }
        val discPct = inv.str("Discount %")
        val discAmt = firstMoney(inv, "Discount Amt")
        val showDisc = discAmt.toDoubleOrNull()?.let { it > 0 } == true
        val subTotal = firstMoney(inv, "Food Sub", "Sub Total (GST Items)")
        val taxable = firstMoney(inv, "Taxable", "Taxable Value")
        val bal = inv.str("Balance")
        val showBal = bal.toDoubleOrNull()?.let { it > 0.009 } == true
        val printerIp = s.str("Thermal Printer IP")
        val body = """
            <div class="brand">${esc(biz)}</div>
            ${if (billTitle.isNotBlank() && billTitle != biz) "<div class=\"c muted\">${esc(billTitle)}</div>" else ""}
            ${if (s.str("Email").isNotBlank()) "<div class=\"c muted\">Email: ${esc(s.str("Email"))}</div>" else ""}
            ${if (s.str("Phone").isNotBlank()) "<div class=\"c muted\">Phone: ${esc(s.str("Phone"))}</div>" else ""}
            <div class="c muted">
              ${if (s.str("GSTIN").isNotBlank()) "GST No: ${esc(s.str("GSTIN"))}" else ""}
              ${if (s.str("GSTIN").isNotBlank() && s.str("PAN").isNotBlank()) ", " else ""}
              ${if (s.str("PAN").isNotBlank()) "PAN No: ${esc(s.str("PAN"))}" else ""}
            </div>
            $wmLine
            <hr class="dash"/>
            <table class="meta">
              <tr><td class="k">Bill No:</td><td class="r b">${esc(invNo)}</td></tr>
              <tr><td class="k">Date:</td><td class="r">${esc(inv.str("Date"))}</td></tr>
              ${if (inv.str("Created By").isNotBlank()) "<tr><td class=\"k\">By:</td><td class=\"r\">${esc(inv.str("Created By"))}</td></tr>" else ""}
              ${if (inv.str("Guest Name").isNotBlank()) "<tr><td class=\"k\">Party:</td><td class=\"r\">${esc(inv.str("Guest Name"))}</td></tr>" else ""}
              ${if (inv.str("Mobile").isNotBlank()) "<tr><td class=\"k\">Phone:</td><td class=\"r\">${esc(inv.str("Mobile"))}</td></tr>" else ""}
              ${if (inv.str("Table No").isNotBlank()) "<tr><td class=\"k\">Table:</td><td class=\"r\">${esc(inv.str("Table No"))}</td></tr>" else ""}
              ${if (inv.str("Room No").isNotBlank()) "<tr><td class=\"k\">Room:</td><td class=\"r\">${esc(inv.str("Room No"))}</td></tr>" else ""}
            </table>
            <hr class="dash"/>
            <table class="items">
              <thead><tr><th class="sn">#</th><th>Description</th><th class="qty">QTY</th><th class="rate">Rate</th><th class="amt">Amount</th></tr></thead>
              <tbody>$rows</tbody>
            </table>
            <hr class="dash"/>
            <table class="tot">
              <tr><td class="l">Sub Total</td><td class="r">${esc(money(subTotal))}</td></tr>
              ${if (showDisc) "<tr><td class=\"l\">Discount${if (discPct.isNotBlank()) " (@ ${esc(discPct)}%)" else ""}</td><td class=\"r\">${esc(money(discAmt))}</td></tr>" else ""}
              <tr><td class="l">GST (CGST @ ${esc(s.str("CGST %").ifBlank { "2.5" })}%)</td><td class="r">${esc(money(inv.str("CGST")))}</td></tr>
              <tr><td class="l">SGST (@ ${esc(s.str("SGST %").ifBlank { "2.5" })}%)</td><td class="r">${esc(money(inv.str("SGST")))}</td></tr>
              <tr><td class="l">Total QTY: ${esc(fmtQty(qtySum))}</td><td class="r">Net Cost: ${esc(money(taxable.ifBlank { subTotal }))}</td></tr>
              ${run {
                  val ro = firstMoney(inv, "Round Off")
                  val rov = ro.toDoubleOrNull() ?: 0.0
                  if (kotlin.math.abs(rov) > 0.0001)
                      "<tr><td class=\"l\">Round Off</td><td class=\"r\">${esc(money(ro))}</td></tr>"
                  else ""
              }}
              <tr class="grand"><td class="l">Grand Total</td><td class="r">${esc(money(inv.str("Grand Total")))}</td></tr>
              ${if (showBal) "<tr><td class=\"l\">Balance</td><td class=\"r\">${esc(money(bal))}</td></tr>" else ""}
            </table>
            <hr class="dash"/>
            <div class="foot">${esc(s.str("Footer").ifBlank { "Thank You, Please Visit Again" })}</div>
            ${actions("invoice", invNo, printerIp)}
        """.trimIndent()
        return page(body)
    }

    fun receiptHtml(db: LocalDb, rcNo: String): String {
        val rc = LocalBilling(db).findReceipt(rcNo) ?: throw IllegalArgumentException("Receipt not found")
        val s = db.readSettings()
        val biz = s.str("Business Name").ifBlank { s.str("Bill Title") }
        val un = rc.str("Unadjusted")
        val showUn = un.toDoubleOrNull()?.let { it > 0.009 } == true
        val printerIp = s.str("Thermal Printer IP")
        val body = """
            <div class="brand">${esc(biz)}</div>
            ${if (s.str("Phone").isNotBlank()) "<div class=\"c muted\">Phone: ${esc(s.str("Phone"))}</div>" else ""}
            ${if (s.str("GSTIN").isNotBlank()) "<div class=\"c muted\">GST No: ${esc(s.str("GSTIN"))}</div>" else ""}
            <div class="c b" style="margin-top:2px;">RECEIPT</div>
            <hr class="dash"/>
            <table class="meta">
              <tr><td class="k">Receipt No:</td><td class="r b">${esc(rcNo)}</td></tr>
              <tr><td class="k">Date:</td><td class="r">${esc(rc.str("Date"))}</td></tr>
              ${if (rc.str("Guest Name").isNotBlank()) "<tr><td class=\"k\">Party:</td><td class=\"r\">${esc(rc.str("Guest Name"))}</td></tr>" else ""}
              <tr><td class="k">Type:</td><td class="r">${esc(rc.str("Type"))}</td></tr>
            </table>
            <hr class="dash"/>
            <table class="tot">
              <tr><td class="l">Cash</td><td class="r">${esc(money(rc.str("Cash")))}</td></tr>
              <tr><td class="l">Bank${if (rc.str("Bank Mode").isNotBlank()) " (${esc(rc.str("Bank Mode"))})" else ""}</td><td class="r">${esc(money(rc.str("Bank")))}</td></tr>
              <tr class="grand"><td class="l">Total</td><td class="r">${esc(money(rc.str("Total")))}</td></tr>
              ${if (showUn) "<tr><td class=\"l\">Unadjusted</td><td class=\"r\">${esc(money(un))}</td></tr>" else ""}
            </table>
            <hr class="dash"/>
            <div class="foot">${esc(s.str("Footer").ifBlank { "Thank You, Please Visit Again" })}</div>
            ${actions("receipt", rcNo, printerIp)}
        """.trimIndent()
        return page(body)
    }

    private fun actions(kind: String, id: String, printerIp: String): String {
        val tip = if (printerIp.isBlank()) {
            "Set <b>Thermal Printer IP</b> in Settings (Wi‑Fi printer)."
        } else {
            "Wi‑Fi printer: <b>${esc(printerIp)}</b>"
        }
        val waBtn = if (kind == "invoice") {
            """<button id="btnWa" type="button">Share on WhatsApp</button>"""
        } else {
            ""
        }
        val waScript = if (kind == "invoice") {
            """
              document.getElementById('btnWa').onclick = async () => {
                msg.textContent = 'Preparing invoice PDF…';
                try {
                  if (window.SamlaunAndroid && window.SamlaunAndroid.shareInvoiceWhatsApp) {
                    window.SamlaunAndroid.shareInvoiceWhatsApp(${orgJson(id)});
                    msg.textContent = 'Opening WhatsApp with invoice PDF';
                    return;
                  }
                  const res = await fetch('/api/invoices/' + encodeURIComponent(${orgJson(id)}) + '/pdf?thermal=true', {
                    headers: { 'Authorization': 'Bearer ' + token }
                  });
                  if (!res.ok) throw new Error('PDF failed');
                  const blob = await res.blob();
                  const file = new File([blob], ${orgJson(id.replace("/", "-"))} + '.pdf', { type: 'application/pdf' });
                  if (navigator.canShare && navigator.canShare({ files: [file] })) {
                    await navigator.share({ files: [file], title: 'Invoice' });
                    msg.textContent = 'Shared';
                    return;
                  }
                  throw new Error('Install the Samlaun app to share PDF on WhatsApp');
                } catch (e) {
                  msg.textContent = e.message || 'WhatsApp failed';
                }
              };
            """.trimIndent()
        } else {
            ""
        }
        return """
            <div class="actions">
              <div class="tip">$tip</div>
              <button id="btnWifi" type="button">Send to Wi‑Fi thermal</button>
              $waBtn
              <button id="btnSys" type="button" class="sec">System print</button>
              <button id="btnBack" type="button" class="sec">Back to app</button>
              <div id="msg" class="msg"></div>
            </div>
            <script>
              const params = new URLSearchParams(location.search);
              const token = params.get('access_token') || (localStorage.getItem('samlaun_token')||'');
              const msg = document.getElementById('msg');
              document.getElementById('btnSys').onclick = () => window.print();
              document.getElementById('btnBack').onclick = () => {
                const back = sessionStorage.getItem('samlaun_print_return') || '/';
                location.href = back;
              };
              $waScript
              document.getElementById('btnWifi').onclick = async () => {
                msg.textContent = 'Sending to printer…';
                try {
                  const res = await fetch('/api/print/thermal', {
                    method: 'POST',
                    headers: {
                      'Content-Type': 'application/json',
                      'Authorization': 'Bearer ' + token
                    },
                    body: JSON.stringify({ kind: '$kind', id: ${orgJson(id)} })
                  });
                  const data = await res.json().catch(() => ({}));
                  if (!res.ok) throw new Error(data.detail || 'Print failed');
                  msg.textContent = 'Sent to Wi‑Fi printer';
                } catch (e) {
                  msg.textContent = e.message || 'Print failed';
                }
              };
            </script>
        """.trimIndent()
    }

    private fun orgJson(s: String) = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""

    private fun page(body: String) = """
        <!DOCTYPE html><html><head><meta charset="utf-8"/>
        <meta name="viewport" content="width=device-width,initial-scale=1"/>
        <title>Thermal Print</title>
        <style>
          @page { size: 80mm 297mm; margin: 2mm 2.5mm; }
          * { box-sizing: border-box; }
          html, body {
            margin: 0; padding: 0; width: 75mm; max-width: 75mm;
            font-family: Arial, Helvetica, sans-serif;
            font-size: 9.5px; line-height: 1.25; color: #000;
            background: #fff;
          }
          .c { text-align: center; }
          .r { text-align: right; }
          .b { font-weight: 700; }
          .muted { font-size: 8.5px; }
          .brand {
            font-size: 12px; font-weight: 700; text-align: center;
            margin: 0 0 2px; text-transform: uppercase; letter-spacing: 0.2px;
          }
          .meta { width: 100%; border-collapse: collapse; margin: 2px 0; }
          .meta td { padding: 0; vertical-align: top; border: 0; }
          .meta td.k { width: 28%; white-space: nowrap; }
          .dash { border: none; border-top: 1px dashed #000; margin: 4px 0; }
          .items { width: 100%; border-collapse: collapse; }
          .items th {
            font-size: 8.5px; font-weight: 700; text-align: left;
            padding: 1px 0; border: 0; border-bottom: 1px dashed #000;
          }
          .items th.r, .items td.r { text-align: right; }
          .items td { padding: 1px 0; vertical-align: top; border: 0; word-wrap: break-word; }
          .items .sn { width: 4mm; }
          .items .qty { width: 8mm; text-align: center; }
          .items .rate { width: 14mm; text-align: right; }
          .items .amt { width: 16mm; text-align: right; }
          .tot { width: 100%; border-collapse: collapse; margin-top: 2px; }
          .tot td { padding: 1px 0; border: 0; }
          .tot td.l { text-align: left; }
          .tot td.r { text-align: right; }
          .grand td { font-size: 11px; font-weight: 700; padding-top: 3px; }
          .foot { text-align: center; margin-top: 6px; font-size: 9px; font-weight: 700; }
          .actions { margin-top: 10px; text-align: center; }
          .actions button {
            display: block; width: 100%; margin: 4px 0; padding: 8px;
            font-size: 12px; font-weight: 700; border: 1px solid #000; background: #143d32; color: #fff;
          }
          .actions button.sec { background: #fff; color: #000; }
          .tip, .msg { font-size: 10px; margin: 4px 0; }
          .msg { color: #143d32; font-weight: 700; }
          @media print {
            .actions { display: none !important; }
            html, body { width: 75mm; }
          }
        </style></head><body>$body</body></html>
    """.trimIndent()

    private fun JsonObject.str(key: String) =
        try {
            get(key)?.asString?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }

    private fun esc(s: String?) =
        (s ?: "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    private fun money(raw: String): String {
        val v = raw.toDoubleOrNull() ?: return raw.ifBlank { "0.00" }
        return "%.2f".format(v)
    }

    private fun firstMoney(inv: JsonObject, vararg keys: String): String {
        for (k in keys) {
            val v = inv.str(k)
            if (v.isNotBlank()) return v
        }
        return ""
    }

    private fun fmtQty(v: Double): String =
        if (v == v.toLong().toDouble()) v.toLong().toString() else "%.2f".format(v)
}
