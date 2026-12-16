import jsPDF from 'jspdf';
import 'jspdf-autotable';
import { CompanySettings, Quotation, Invoice, VendorBill, VendorPayment, Customer, Vendor } from '../types';

export function generateQuotationPDF(quotation: Quotation, customer: Customer, settings: CompanySettings) {
  const doc = new jsPDF() as any;
  const primaryColor = [15, 23, 42]; // Slate 900

  // Header
  doc.setFillColor(primaryColor[0], primaryColor[1], primaryColor[2]);
  doc.rect(0, 0, 210, 40, 'F');
  
  doc.setTextColor(255, 255, 255);
  doc.setFontSize(22);
  doc.setFont('helvetica', 'bold');
  doc.text(settings.companyName, 14, 20);

  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  doc.text(settings.tagline, 14, 28);
  doc.text(`GSTIN: ${settings.gstin} | Email: ${settings.email}`, 14, 34);

  // Document Title
  doc.setTextColor(15, 23, 42);
  doc.setFontSize(16);
  doc.setFont('helvetica', 'bold');
  doc.text('TRAVEL QUOTATION / PROPOSAL', 14, 52);

  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  doc.text(`Quotation #: ${quotation.quotationNumber} (Rev ${quotation.version})`, 14, 60);
  doc.text(`Date: ${quotation.createdAt}`, 14, 66);
  doc.text(`Valid Until: ${quotation.validUntil}`, 14, 72);

  // Customer Details Box
  doc.setDrawColor(203, 213, 225);
  doc.setFillColor(248, 250, 252);
  doc.roundedRect(120, 48, 76, 32, 2, 2, 'FD');
  doc.setFont('helvetica', 'bold');
  doc.text('Prepared For:', 124, 54);
  doc.setFont('helvetica', 'normal');
  doc.text(customer.name, 124, 60);
  doc.text(`Contact: ${customer.contactPerson || customer.mobile}`, 124, 66);
  doc.text(`Email: ${customer.email}`, 124, 72);

  // Itinerary
  doc.setFont('helvetica', 'bold');
  doc.text('Itinerary & Tour Plan:', 14, 88);
  doc.setFont('helvetica', 'normal');
  const splitItinerary = doc.splitTextToSize(quotation.itinerary, 180);
  doc.text(splitItinerary, 14, 94);

  let currentY = 94 + (splitItinerary.length * 6) + 6;

  // Items Table
  const tableColumns = ['Service', 'Description', 'Qty', 'Rate (₹)', 'Tax %', 'Amount (₹)'];
  const tableRows = quotation.items.map(item => [
    item.serviceType,
    item.description,
    item.quantity.toString(),
    item.unitRate.toLocaleString('en-IN'),
    `${item.taxRate}%`,
    item.amount.toLocaleString('en-IN')
  ]);

  doc.autoTable({
    startY: currentY,
    head: [tableColumns],
    body: tableRows,
    theme: 'grid',
    headStyles: { fillColor: [15, 23, 42], textColor: [255, 255, 255] },
    styles: { fontSize: 9, cellPadding: 4 },
  });

  currentY = doc.lastAutoTable.finalY + 10;

  // Totals
  doc.setFont('helvetica', 'normal');
  doc.text(`Subtotal:`, 140, currentY);
  doc.text(`${settings.currencySymbol} ${quotation.subtotal.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });

  currentY += 6;
  doc.text(`Tax Total (GST):`, 140, currentY);
  doc.text(`${settings.currencySymbol} ${quotation.taxTotal.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });

  if (quotation.discount > 0) {
    currentY += 6;
    doc.text(`Special Discount:`, 140, currentY);
    doc.text(`- ${settings.currencySymbol} ${quotation.discount.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });
  }

  currentY += 8;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text(`Grand Total:`, 140, currentY);
  doc.text(`${settings.currencySymbol} ${quotation.grandTotal.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });

  currentY += 16;
  doc.setFontSize(10);
  doc.setFont('helvetica', 'bold');
  doc.text('Inclusions:', 14, currentY);
  doc.setFont('helvetica', 'normal');
  quotation.inclusions.forEach((inc, idx) => {
    currentY += 6;
    doc.text(`• ${inc}`, 18, currentY);
  });

  currentY += 10;
  doc.setFont('helvetica', 'bold');
  doc.text('Payment & Cancellation Terms:', 14, currentY);
  doc.setFont('helvetica', 'normal');
  currentY += 6;
  doc.text(`Payment: ${quotation.paymentTerms}`, 14, currentY);
  currentY += 6;
  doc.text(`Cancellation: ${quotation.cancellationTerms}`, 14, currentY);

  doc.save(`${quotation.quotationNumber}.pdf`);
}

export function generateInvoicePDF(invoice: Invoice, customer: Customer, settings: CompanySettings) {
  const doc = new jsPDF() as any;
  const primaryColor = [15, 23, 42];

  doc.setFillColor(primaryColor[0], primaryColor[1], primaryColor[2]);
  doc.rect(0, 0, 210, 40, 'F');
  
  doc.setTextColor(255, 255, 255);
  doc.setFontSize(22);
  doc.setFont('helvetica', 'bold');
  doc.text(settings.companyName, 14, 20);

  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  doc.text(`TAX INVOICE | GSTIN: ${settings.gstin}`, 14, 30);

  doc.setTextColor(15, 23, 42);
  doc.setFontSize(14);
  doc.setFont('helvetica', 'bold');
  doc.text('INVOICE', 14, 52);

  doc.setFontSize(10);
  doc.setFont('helvetica', 'normal');
  doc.text(`Invoice Number: ${invoice.invoiceNumber}`, 14, 60);
  doc.text(`Booking Reference: ${invoice.bookingId}`, 14, 66);
  doc.text(`Invoice Date: ${invoice.invoiceDate}`, 14, 72);
  doc.text(`Due Date: ${invoice.dueDate}`, 14, 78);

  doc.setDrawColor(203, 213, 225);
  doc.setFillColor(248, 250, 252);
  doc.roundedRect(120, 48, 76, 36, 2, 2, 'FD');
  doc.setFont('helvetica', 'bold');
  doc.text('Billed To:', 124, 54);
  doc.setFont('helvetica', 'normal');
  doc.text(customer.name, 124, 60);
  doc.text(`Address: ${customer.billingAddress}, ${customer.state}`, 124, 66, { maxWidth: 68 });
  if (customer.gstin) {
    doc.text(`GSTIN: ${customer.gstin}`, 124, 76);
  }

  const tableColumns = ['#', 'Description', 'HSN/SAC', 'Qty', 'Rate (₹)', 'Tax %', 'Amount (₹)'];
  const tableRows = invoice.items.map((item, index) => [
    (index + 1).toString(),
    item.description,
    item.hsnSac || '9985',
    item.quantity.toString(),
    item.unitRate.toLocaleString('en-IN'),
    `${item.taxRate}%`,
    item.amount.toLocaleString('en-IN')
  ]);

  doc.autoTable({
    startY: 92,
    head: [tableColumns],
    body: tableRows,
    theme: 'grid',
    headStyles: { fillColor: [15, 23, 42], textColor: [255, 255, 255] },
    styles: { fontSize: 9, cellPadding: 4 },
  });

  let currentY = doc.lastAutoTable.finalY + 10;

  doc.text(`Subtotal:`, 140, currentY);
  doc.text(`${settings.currencySymbol} ${invoice.subtotal.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });

  currentY += 6;
  doc.text(`Tax Total (GST):`, 140, currentY);
  doc.text(`${settings.currencySymbol} ${invoice.taxTotal.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });

  if (invoice.discount > 0) {
    currentY += 6;
    doc.text(`Discount:`, 140, currentY);
    doc.text(`- ${settings.currencySymbol} ${invoice.discount.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });
  }

  if (invoice.advancesApplied > 0) {
    currentY += 6;
    doc.text(`Advances Applied:`, 140, currentY);
    doc.text(`- ${settings.currencySymbol} ${invoice.advancesApplied.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });
  }

  currentY += 8;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text(`Grand Total:`, 140, currentY);
  doc.text(`${settings.currencySymbol} ${invoice.grandTotal.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });

  currentY += 8;
  doc.setFontSize(11);
  doc.setTextColor(185, 28, 28); // Red for balance due
  doc.text(`Balance Due:`, 140, currentY);
  doc.text(`${settings.currencySymbol} ${invoice.balanceDue.toLocaleString('en-IN')}`, 180, currentY, { align: 'right' });

  currentY += 20;
  doc.setTextColor(15, 23, 42);
  doc.setFontSize(10);
  doc.setFont('helvetica', 'bold');
  doc.text('Bank Details for Wire Transfer:', 14, currentY);
  doc.setFont('helvetica', 'normal');
  currentY += 6;
  doc.text(`Bank Name: ${settings.bankName} | Branch: ${settings.bankBranch}`, 14, currentY);
  currentY += 6;
  doc.text(`Account Number: ${settings.bankAccountNo} | IFSC: ${settings.bankIfsc}`, 14, currentY);

  doc.save(`${invoice.invoiceNumber}.pdf`);
}
