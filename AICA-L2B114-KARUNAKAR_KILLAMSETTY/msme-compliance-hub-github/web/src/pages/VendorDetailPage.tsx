import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Upload, FileDown, Info } from 'lucide-react';
import {
  getVendor, listClassifications, listVendorBps, listVendorDocs, listVendorInvoices, updateVendor, uploadVendorDoc, vendorDocUrl, vendorStatusExplain,
} from '@/api/vendors';
import type { InvoiceV } from '@/api/types';
import { Button, Card, Checkbox, DataTable, ErrorBox, Field, Input, KV, PageHeader, Pill, Select, Spinner, StatusPill, Textarea, type ColumnDef, useToast } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useAuth } from '@/context/AuthContext';
import { formatDate, formatDateTime, formatINR } from '@/lib/format';
import { todayISO } from '@/lib/dates';

const DOC_TYPES = ['UDYAM_CERT', 'DECLARATION', 'PORTAL_SCREENSHOT', 'OTHER'];

export default function VendorDetailPage() {
  const { udyam = '' } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const v = useQuery({ queryKey: ['vendor', udyam], queryFn: () => getVendor(udyam) });
  const ex = useQuery({ queryKey: ['vendor-explain', udyam], queryFn: () => vendorStatusExplain(udyam) });
  const cls = useQuery({ queryKey: ['vendor-class', udyam], queryFn: () => listClassifications(udyam) });
  const bps = useQuery({ queryKey: ['vendor-bp', udyam], queryFn: () => listVendorBps(udyam) });
  const inv = useQuery({ queryKey: ['vendor-inv', udyam], queryFn: () => listVendorInvoices(udyam) });

  if (v.isLoading) return <Spinner />;
  if (v.error) return <ErrorBox error={v.error} onRetry={() => v.refetch()} />;
  const d = v.data;
  if (!d) return <div className="p-4 text-sm">Vendor {udyam} not found or not in your scope.</div>;
  const invs = inv.data ?? [];
  const open = invs.reduce((s, i) => s + (i.outstanding ?? 0), 0);
  const overdue = invs.filter((i) => i.status === 'OVERDUE').reduce((s, i) => s + (i.outstanding ?? 0), 0);
  const interest = invs.reduce((s, i) => s + (i.interest_to_date ?? 0), 0);
  const tagExpired = !!d.sap_tag_valid_to && d.sap_tag_valid_to < todayISO();

  const invCols: ColumnDef<InvoiceV>[] = [
    { header: 'Doc / ref', accessorKey: 'doc_no', cell: ({ row: { original: i } }) => <span className="whitespace-nowrap">{i.doc_no} / {i.invoice_ref ?? '—'}</span> },
    { header: 'Plant', accessorKey: 'plant' },
    { header: 'Accepted', accessorKey: 'acceptance_date', cell: ({ getValue }) => formatDate(getValue<string>()) },
    { header: 'Due', accessorKey: 'appointed_day', cell: ({ getValue }) => formatDate(getValue<string>()) },
    { header: 'Outstanding', accessorKey: 'outstanding', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
    { header: 'Status', accessorKey: 'status', cell: ({ getValue }) => <StatusPill value={getValue<string>()} /> },
    { header: 'Interest', accessorKey: 'interest_to_date', meta: { align: 'right' }, cell: ({ getValue }) => formatINR(getValue<number>(), { symbol: false }) },
  ];

  return (
    <div>
      <PageHeader
        title={
          <span className="flex items-center gap-2">
            <button onClick={() => nav(-1)} className="rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800" aria-label="Back">
              <ArrowLeft className="h-4 w-4" />
            </button>
            Vendor master › {d.udyam_no}
          </span>
        }
        sub={d.enterprise_name}
        actions={
          <a className="text-xs text-brand-600 hover:underline" href="https://udyamregistration.gov.in/Udyam_Verify.aspx" target="_blank" rel="noreferrer">
            Re-verify on portal ↗
          </a>
        }
      />
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          <Card title="Profile">
            <KV
              items={[
                ['Enterprise', d.enterprise_name],
                ['SAP BP(s)', (d.bp_numbers ?? []).join(', ') || '—'],
                ['Org type', d.org_type],
                ['Major activity', d.major_activity],
                ['Udyam reg. date', formatDate(d.registration_date)],
                ['Incorporation', formatDate(d.incorporation_date)],
                ['Derived status', <span className="inline-flex items-center gap-1"><StatusPill value={d.derived_status} /> {d.derived_class ?? ''} from {formatDate(d.status_from)}</span>],
                ['Protected till', formatDate(d.protected_till)],
                ['SAP tag (BUT0ID)', <span className="inline-flex items-center gap-1">{d.sap_tag_class ?? '—'} · valid to {formatDate(d.sap_tag_valid_to)} {tagExpired && <Pill tone="red">Expired – renew</Pill>}{d.sap_mismatch && !tagExpired && <Pill tone="red">Mismatch</Pill>}</span>],
                ['PSL-only trader', d.psl_only ? 'Yes' : 'No'],
                ['Next re-verify', formatDate(d.reverify_due)],
                ['Last verified', `${formatDate(d.last_verified_on)}${d.verification_source ? ` (${d.verification_source})` : ''}`],
              ]}
            />
          </Card>

          <Card title={<span className="inline-flex items-center gap-1">Why this status? <HelpLink helpKey="vendor.status" /></span>}>
            {ex.isLoading && <Spinner />}
            {ex.error && <ErrorBox error={ex.error} />}
            {ex.data && (
              <div className="space-y-2 text-sm">
                <div className="flex items-start gap-2 rounded-md bg-slate-50 p-2.5 dark:bg-slate-800/60">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                  <div>
                    <div className="mb-0.5 flex items-center gap-2">
                      <StatusPill value={ex.data.status} /> <span className="text-xs text-slate-500">{ex.data.class ?? ''}{ex.data.status_from ? ` · from ${formatDate(ex.data.status_from)}` : ''}{ex.data.protected_till ? ` · protected till ${formatDate(ex.data.protected_till)}` : ''}</span>
                    </div>
                    {ex.data.reason ?? 'No reason recorded.'}
                  </div>
                </div>
                {ex.data.sap_mismatch && <div className="text-xs text-red-600">SAP tag does not match the Udyam classification (or has expired). Raise a correction with MDM.</div>}
              </div>
            )}
          </Card>

          <Card title={`Exposure · ${invs.length} invoices`} bodyClass="p-0">
            <div className="grid grid-cols-3 gap-2 border-b border-slate-100 p-3 text-sm dark:border-slate-800">
              <div>Open <div className="num font-semibold">{formatINR(open)}</div></div>
              <div>Overdue <div className="num font-semibold text-red-600">{formatINR(overdue)}</div></div>
              <div>Interest to date <div className="num font-semibold">{formatINR(interest)}</div></div>
            </div>
            <DataTable data={invs} columns={invCols} loading={inv.isLoading} error={inv.error} onRowClick={(i) => nav(`/invoices/${i.id}`)} maxHeight="max-h-96" />
          </Card>
        </div>

        <div className="space-y-3">
          <Card title="Classification history" bodyClass="p-0">
            <table className="tbl w-full text-sm">
              <thead>
                <tr><th>FY</th><th>Type</th><th>Date</th><th>Source</th></tr>
              </thead>
              <tbody>
                {(cls.data ?? []).map((c) => (
                  <tr key={c.fy}>
                    <td className="num">{c.fy}</td>
                    <td>{c.class_type}</td>
                    <td className="num">{formatDate(c.class_date)}</td>
                    <td className="text-2xs text-slate-500">{c.source}</td>
                  </tr>
                ))}
                {cls.data?.length === 0 && <tr><td colSpan={4} className="text-center text-slate-500">No history</td></tr>}
              </tbody>
            </table>
          </Card>

          <Card title={<span className="inline-flex items-center gap-1">SAP tags (BUT0ID) <HelpLink helpKey="vendor.sap_tag" /></span>} bodyClass="p-0">
            <table className="tbl w-full text-sm">
              <thead>
                <tr><th>BP</th><th>SAP name</th><th>PAN / GSTIN</th><th>Type</th><th>Valid to</th><th>TReDS</th></tr>
              </thead>
              <tbody>
                {(bps.data ?? []).map((b) => (
                  <tr key={b.bp_number}>
                    <td className="num">{b.bp_number}</td>
                    <td className="text-xs">{b.vendor_name ?? '—'}</td>
                    <td className="num text-xs">{b.pan ?? '—'}{b.gstin ? <div className="text-slate-500">{b.gstin}</div> : null}</td>
                    <td>{b.sap_id_type}</td>
                    <td className={`num ${b.sap_valid_to && b.sap_valid_to < todayISO() ? 'text-red-600' : ''}`}>{formatDate(b.sap_valid_to)}</td>
                    <td>{b.treds_enabled ? <Pill tone="blue">Yes</Pill> : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <DocumentsCard udyam={d.udyam_no} canUpload={can('vendorEdit')} />
          <NotesCard udyam={d.udyam_no} notes={d.notes} reverify={d.reverify_due} psl={!!d.psl_only} lastVerified={d.last_verified_on} editable={can('vendorEdit')} />
          <div className="text-2xs text-slate-500">
            Updated {formatDateTime(d.updated_at)} · <Link className="hover:underline" to={`/invoices?vendor=${encodeURIComponent(d.udyam_no)}`}>all invoices →</Link>
          </div>
        </div>
      </div>
    </div>
  );
}

function DocumentsCard({ udyam, canUpload }: { udyam: string; canUpload: boolean }) {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [docType, setDocType] = useState(DOC_TYPES[0]);
  const docs = useQuery({ queryKey: ['vendor-docs', udyam], queryFn: () => listVendorDocs(udyam) });
  const up = useMutation({
    mutationFn: (file: File) => uploadVendorDoc(udyam, file, docType),
    onSuccess: () => {
      toast('Document uploaded');
      void qc.invalidateQueries({ queryKey: ['vendor-docs', udyam] });
    },
    onError: error,
  });
  return (
    <Card title="Documents">
      <ul className="space-y-1 text-sm">
        {(docs.data ?? []).map((doc) => (
          <li key={doc.id} className="flex items-center gap-2">
            <button
              className="inline-flex min-w-0 items-center gap-1 text-brand-600 hover:underline"
              onClick={async () => {
                try {
                  window.open(await vendorDocUrl(doc.file_path), '_blank', 'noopener');
                } catch (e) {
                  error(e);
                }
              }}
            >
              <FileDown className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{doc.file_name}</span>
            </button>
            <span className="ml-auto shrink-0 text-2xs text-slate-500">{formatDate(doc.uploaded_at?.slice(0, 10))}</span>
          </li>
        ))}
        {docs.data?.length === 0 && <li className="text-xs text-slate-500">No documents.</li>}
      </ul>
      {canUpload && (
        <div className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-2 dark:border-slate-800">
          <Select className="h-8 flex-1 py-0 text-xs" value={docType} onChange={(e) => setDocType(e.target.value)} options={DOC_TYPES} aria-label="Document type" />
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            accept=".pdf,.png,.jpg,.jpeg"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) up.mutate(f);
              e.target.value = '';
            }}
          />
          <Button size="sm" icon={<Upload className="h-3.5 w-3.5" />} loading={up.isPending} onClick={() => fileRef.current?.click()}>
            Upload
          </Button>
        </div>
      )}
    </Card>
  );
}

function NotesCard({ udyam, notes, reverify, psl, lastVerified, editable }: { udyam: string; notes: string | null; reverify: string | null; psl: boolean; lastVerified: string | null; editable: boolean }) {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [n, setN] = useState(notes ?? '');
  const [r, setR] = useState(reverify ?? '');
  const [p, setP] = useState(psl);
  const [lv, setLv] = useState(lastVerified ?? '');
  const m = useMutation({
    mutationFn: () => updateVendor(udyam, { notes: n || null, reverify_due: r || null, psl_only: p, last_verified_on: lv || null }),
    onSuccess: () => {
      toast('Vendor updated');
      void qc.invalidateQueries({ queryKey: ['vendor', udyam] });
      void qc.invalidateQueries({ queryKey: ['vendor-explain', udyam] });
    },
    onError: error,
  });
  if (!editable) return <Card title="Notes"><p className="whitespace-pre-wrap text-sm">{notes || '—'}</p></Card>;
  return (
    <Card title="Notes & verification">
      <div className="space-y-2">
        <Textarea rows={3} value={n} onChange={(e) => setN(e.target.value)} />
        <div className="grid grid-cols-2 gap-2">
          <Field label="Re-verify due"><Input type="date" value={r} onChange={(e) => setR(e.target.value)} /></Field>
          <Field label="Last verified on"><Input type="date" value={lv} onChange={(e) => setLv(e.target.value)} /></Field>
        </div>
        <Checkbox label="PSL-only trader" checked={p} onChange={setP} />
        <div className="flex justify-end">
          <Button variant="primary" size="sm" loading={m.isPending} onClick={() => m.mutate()}>Save</Button>
        </div>
      </div>
    </Card>
  );
}
