import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { getInvoice, invoiceInterest, listAllocations } from '@/api/invoices';
import { invoiceTimeline } from '@/api/tasks';
import { Card, ErrorBox, KV, PageHeader, Pill, Spinner, StatusPill } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { formatDate, formatINR, humanize } from '@/lib/format';
import { Timeline } from './ActionQueuePage';
import { SlicesTable } from './InterestPage';

export default function InvoiceDetailPage() {
  const { id = '' } = useParams();
  const invId = Number(id);
  const nav = useNavigate();
  const inv = useQuery({ queryKey: ['invoice', invId], queryFn: () => getInvoice(invId), enabled: Number.isFinite(invId) });
  const tl = useQuery({ queryKey: ['timeline', invId], queryFn: () => invoiceTimeline(invId), enabled: Number.isFinite(invId) });
  const int = useQuery({ queryKey: ['inv-interest', invId], queryFn: () => invoiceInterest(invId), enabled: Number.isFinite(invId) });
  const alloc = useQuery({ queryKey: ['alloc', invId], queryFn: () => listAllocations(invId), enabled: Number.isFinite(invId) });

  if (inv.isLoading) return <Spinner />;
  if (inv.error) return <ErrorBox error={inv.error} onRetry={() => inv.refetch()} />;
  const i = inv.data;
  if (!i) return <div className="p-4 text-sm">Invoice not found or not in your scope.</div>;

  return (
    <div>
      <PageHeader
        title={
          <span className="flex items-center gap-2">
            <button onClick={() => nav(-1)} className="rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Back">
              <ArrowLeft className="h-4 w-4" />
            </button>
            Invoice {i.doc_no} / {i.invoice_ref ?? '—'}
            <StatusPill value={i.status} />
            {i.dispute_flag && <Pill tone="amber">Disputed</Pill>}
          </span>
        }
        sub={<>{i.udyam_no ? <Link className="hover:underline" to={`/vendors/${encodeURIComponent(i.udyam_no)}`}>{i.vendor_name}</Link> : i.vendor_name} · {i.company_code}/{i.fiscal_year} line {i.line_item} · Plant {i.plant_name ?? i.plant}</>}
        actions={i.open_task_id ? <Link to={`/actions?q=${encodeURIComponent(i.vendor_name ?? '')}`} className="text-xs text-brand-600 hover:underline">Open task #{i.open_task_id} →</Link> : undefined}
      />
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        <Card title="Details" className="lg:col-span-2">
          <KV
            items={[
              ['MSME status', <span>{i.msme_status} {i.msme_class ? `· ${i.msme_class}` : ''}</span>],
              ['In scope', i.in_scope ? 'Yes' : 'No'],
              ['BP number', i.bp_number],
              ['PO number', i.po_number],
              ['GL type', i.gl_type],
              ['Invoice date', formatDate(i.invoice_date)],
              ['Posting date', formatDate(i.posting_date)],
              ['Delivery / GRN', formatDate(i.delivery_date)],
              ['Objection date', formatDate(i.objection_date)],
              ['Defect cleared', formatDate(i.defect_cleared_date)],
              ['Acceptance date', <span>{formatDate(i.acceptance_date)} <span className="text-2xs text-slate-500">{humanize(i.acceptance_source)}</span></span>],
              ['Credit days', `${i.credit_days ?? '—'}${i.agreed_credit_days != null ? ` (agreed ${i.agreed_credit_days})` : ' (default)'}`],
              ['Appointed day', <b>{formatDate(i.appointed_day)}</b>],
              ['Days overdue', i.days_overdue ?? '—'],
              ['Gross', formatINR(i.gross_amount, { decimals: true })],
              ['GST', formatINR(i.gst_amount, { decimals: true })],
              ['TDS', formatINR(i.tds_amount, { decimals: true })],
              ['Net payable', formatINR(i.net_payable, { decimals: true })],
              ['Paid / adjusted', formatINR(i.paid_amount, { decimals: true })],
              ['Retention held (payable on release)', i.retention_amount ? formatINR(i.retention_amount, { decimals: true }) : '—'],
              ['Outstanding', <b>{formatINR(i.outstanding, { decimals: true })}</b>],
              ['Last payment', formatDate(i.last_payment_date)],
              ['Hold reason', i.hold_reason ?? '—'],
            ]}
          />
        </Card>
        <Card title="Timeline">
          {tl.isLoading && <Spinner />}
          {tl.error && <ErrorBox error={tl.error} />}
          {tl.data && <Timeline events={tl.data.events} interest={tl.data.interest_to_date} />}
        </Card>
        <Card title={<span className="inline-flex items-center gap-1">Sec 16 interest working <HelpLink helpKey="interest.calc" /></span>} className="lg:col-span-2" bodyClass="p-0">
          {int.isLoading && <Spinner />}
          {int.error && <ErrorBox error={int.error} />}
          {int.data && (
            <>
              <div className="flex flex-wrap gap-4 border-b border-slate-100 p-3 text-sm dark:border-slate-800">
                <span>Total <b className="num">{formatINR(int.data.total)}</b></span>
                <span>Days <b className="num">{int.data.days}</b></span>
                <span>Basis <b>{int.data.basis}</b></span>
              </div>
              <SlicesTable slices={int.data.slices} />
            </>
          )}
        </Card>
        <Card title="Payments" bodyClass="p-0">
          <table className="tbl w-full text-sm">
            <thead><tr><th>Date</th><th>Doc</th><th>Mode</th><th className="text-right">Amount</th></tr></thead>
            <tbody>
              {(alloc.data ?? []).map((a) => (
                <tr key={a.id}><td className="num">{formatDate(a.clearing_date)}</td><td>{a.clearing_doc}</td><td>{a.mode}</td><td className="num text-right">{formatINR(a.amount, { symbol: false })}</td></tr>
              ))}
              {alloc.data?.length === 0 && <tr><td colSpan={4} className="text-center text-slate-500">No payments</td></tr>}
            </tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}
