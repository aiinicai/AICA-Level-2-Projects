import { jsPDF } from 'jspdf';
import { Business, Customer, Invoice, Payment } from '../types';
import { formatOMR } from '../i18n';

export function downloadCustomerStatementPdf(params: {
  business: Business;
  customer: Customer;
  invoices: Invoice[];
  payments: Payment[];
}): void {
  const { business, customer, invoices, payments } = params;
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  let y = 48;

  // Header
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(16);
  doc.setTextColor(15, 39, 68);
  doc.text(business.legal_name || business.app_name, 42, y);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.setTextColor(71, 85, 105);
  y += 16;
  if (business.address) {
    doc.text(business.address, 42, y);
    y += 13;
  }
  const regLine = [
    business.cr_number ? `CR: ${business.cr_number}` : '',
    business.vat_number ? `VAT: ${business.vat_number}` : '',
  ]
    .filter(Boolean)
    .join('   |   ');
  if (regLine) {
    doc.text(regLine, 42, y);
    y += 14;
  }

  doc.setDrawColor(203, 213, 225);
  doc.line(42, y, 553, y);
  y += 22;

  // Statement Title & Customer Block
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(13);
  doc.setTextColor(13, 148, 136);
  doc.text('STATEMENT OF ACCOUNT (OMR)', 42, y);
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.setTextColor(71, 85, 105);
  doc.text(`Generated: ${new Date().toISOString().slice(0, 10)} (Asia/Muscat)`, 380, y);

  y += 20;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(10);
  doc.setTextColor(15, 23, 42);
  doc.text(`Customer: ${customer.name}`, 42, y);
  y += 14;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9);
  doc.text(
    `Contact: ${customer.contact_person || '-'}  |  Phone: ${customer.phone}  |  Terms: Net ${customer.payment_terms_days} days`,
    42,
    y
  );

  // Totals Summary
  const totalOrig = invoices.reduce((s, i) => s + i.original_baisa, 0);
  const totalPaid = invoices.reduce((s, i) => s + i.paid_baisa, 0);
  const totalCred = invoices.reduce((s, i) => s + i.credited_baisa + i.written_off_baisa, 0);
  const totalOut = invoices.reduce((s, i) => s + i.outstanding_baisa, 0);

  y += 22;
  doc.setFillColor(248, 250, 252);
  doc.rect(42, y, 511, 38, 'F');
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(9);
  doc.text(`Billed: ${formatOMR(totalOrig, 'en')}`, 52, y + 23);
  doc.text(`Paid: ${formatOMR(totalPaid, 'en')}`, 180, y + 23);
  doc.text(`Credits/Adj: ${formatOMR(totalCred, 'en')}`, 300, y + 23);
  doc.setTextColor(13, 148, 136);
  doc.text(`Balance Due: ${formatOMR(totalOut, 'en')}`, 420, y + 23);

  y += 58;
  // Invoice Table Header
  doc.setTextColor(15, 23, 42);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8.5);
  doc.text('Invoice #', 42, y);
  doc.text('Issue Date', 135, y);
  doc.text('Due Date', 205, y);
  doc.text('Original', 280, y);
  doc.text('Paid/Credit', 360, y);
  doc.text('Outstanding', 445, y);
  doc.text('Status', 515, y);
  y += 6;
  doc.line(42, y, 553, y);
  y += 14;

  doc.setFont('helvetica', 'normal');
  for (const inv of invoices) {
    if (y > 740) {
      doc.addPage();
      y = 48;
    }
    doc.text(inv.invoice_number, 42, y);
    doc.text(inv.issue_date, 135, y);
    doc.text(inv.due_date, 205, y);
    doc.text(formatOMR(inv.original_baisa, 'en'), 280, y);
    doc.text(formatOMR(inv.paid_baisa + inv.credited_baisa + inv.written_off_baisa, 'en'), 360, y);
    doc.text(formatOMR(inv.outstanding_baisa, 'en'), 445, y);
    doc.text(inv.derived_status.replace('_', ' '), 515, y);
    y += 16;
  }

  // Bank transfer instructions footer
  y += 16;
  if (y > 700) {
    doc.addPage();
    y = 48;
  }
  doc.setDrawColor(203, 213, 225);
  doc.line(42, y, 553, y);
  y += 18;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(9.5);
  doc.setTextColor(15, 39, 68);
  doc.text('Payment & Bank Transfer Instructions', 42, y);
  y += 14;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8.5);
  doc.setTextColor(71, 85, 105);
  doc.text(
    `Bank: ${business.bank_name || '-'}  |  Account: ${business.bank_account_name || '-'}`,
    42,
    y
  );
  y += 13;
  doc.text(`IBAN: ${business.bank_iban || '-'}  |  SWIFT: ${business.bank_swift || '-'}`, 42, y);
  if (payments.length > 0) {
    y += 16;
    doc.text(
      `Recent confirmed receipts on account: ${payments
        .filter((p) => p.status === 'confirmed')
        .slice(0, 3)
        .map((p) => `${p.payment_ref} (${formatOMR(p.amount_baisa, 'en')})`)
        .join(', ') || 'None'}`,
      42,
      y
    );
  }

  doc.save(`Statement_${customer.name.replace(/[^a-zA-Z0-9]/g, '_')}.pdf`);
}

export function downloadPaymentReceiptPdf(params: {
  business: Business;
  payment: Payment;
}): void {
  const { business, payment } = params;
  const doc = new jsPDF({ unit: 'pt', format: 'a5' });
  let y = 42;

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(14);
  doc.setTextColor(15, 39, 68);
  doc.text(business.legal_name || business.app_name, 36, y);

  y += 22;
  doc.setFontSize(12);
  doc.setTextColor(13, 148, 136);
  doc.text('PAYMENT RECEIPT', 36, y);

  y += 14;
  doc.setDrawColor(203, 213, 225);
  doc.line(36, y, 384, y);
  y += 22;

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);
  doc.setTextColor(15, 23, 42);
  const rows: Array<[string, string]> = [
    ['Receipt Ref:', payment.payment_ref],
    ['Customer:', payment.customer_name || payment.customer_id],
    ['Payment Date:', payment.payment_date],
    ['Method:', payment.method.replace('_', ' ')],
    ['Bank Reference:', payment.bank_reference || '-'],
    ['Status:', payment.status.replace('_', ' ').toUpperCase()],
    ['Amount Received:', formatOMR(payment.amount_baisa, 'en')],
  ];
  for (const [k, v] of rows) {
    doc.setFont('helvetica', 'bold');
    doc.text(k, 36, y);
    doc.setFont('helvetica', 'normal');
    doc.text(v, 150, y);
    y += 18;
  }

  if (payment.allocations && payment.allocations.length > 0) {
    y += 10;
    doc.setFont('helvetica', 'bold');
    doc.text('Allocated Invoices:', 36, y);
    y += 16;
    doc.setFont('helvetica', 'normal');
    for (const al of payment.allocations) {
      doc.text(`${al.invoice_number} — ${formatOMR(al.amount_baisa, 'en')}`, 46, y);
      y += 15;
    }
  }

  doc.save(`Receipt_${payment.payment_ref}.pdf`);
}
