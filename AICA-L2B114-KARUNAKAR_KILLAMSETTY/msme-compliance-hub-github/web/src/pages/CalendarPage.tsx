import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { listEvents, updateEvent } from '@/api/calendar';
import type { ComplianceEvent, EventStatus } from '@/api/types';
import { Button, Card, ErrorBox, Field, Input, Modal, PageHeader, Select, Spinner, StatusPill, Textarea, useToast } from '@/components/ui';
import { HelpLink } from '@/context/HelpContext';
import { useAuth } from '@/context/AuthContext';
import { formatDate } from '@/lib/format';
import { diffDays, todayISO } from '@/lib/dates';

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

export default function CalendarPage() {
  const q = useQuery({ queryKey: ['events'], queryFn: listEvents });
  const { can } = useAuth();
  const [edit, setEdit] = useState<ComplianceEvent | null>(null);
  const groups = useMemo(() => {
    const m = new Map<string, ComplianceEvent[]>();
    for (const e of q.data ?? []) {
      const k = e.due_date.slice(0, 7);
      m.set(k, [...(m.get(k) ?? []), e]);
    }
    return [...m.entries()];
  }, [q.data]);
  const t = todayISO();

  return (
    <div>
      <PageHeader title={<span className="inline-flex items-center gap-2">Compliance calendar <HelpLink helpKey="calendar" /></span>} sub="Statutory filings and internal deadlines with owner and status." />
      {q.isLoading && <Spinner />}
      {q.error && <ErrorBox error={q.error} onRetry={() => q.refetch()} />}
      <div className="space-y-3">
        {groups.map(([month, evs]) => (
          <Card key={month} title={`${MONTHS[Number(month.slice(5, 7)) - 1]} ${month.slice(0, 4)}`} bodyClass="p-0">
            <table className="tbl w-full text-sm">
              <tbody>
                {evs.map((e) => {
                  const d = diffDays(t, e.due_date);
                  return (
                    <tr key={e.id}>
                      <td className="num w-28 whitespace-nowrap">{formatDate(e.due_date)}</td>
                      <td className={`num w-20 whitespace-nowrap text-xs font-semibold ${e.status === 'DONE' ? 'text-emerald-600' : d < 0 ? 'text-red-600' : d <= 15 ? 'text-amber-600' : 'text-slate-500'}`}>
                        {e.status === 'DONE' ? 'Done' : d < 0 ? `${-d} d late` : `${d} d`}
                      </td>
                      <td>
                        <div className="font-medium">{e.title}</div>
                        <div className="text-2xs text-slate-500">{e.law}{e.notes ? ` · ${e.notes}` : ''}{e.evidence_path ? ` · evidence: ${e.evidence_path}` : ''}</div>
                      </td>
                      <td className="text-xs">{e.owner_role}</td>
                      <td><StatusPill value={e.status} /></td>
                      <td className="w-20 text-right">{can('calendarUpdate') && <Button size="sm" onClick={() => setEdit(e)}>Update</Button>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>
        ))}
      </div>
      {edit && <EditEvent ev={edit} onClose={() => setEdit(null)} />}
    </div>
  );
}

function EditEvent({ ev, onClose }: { ev: ComplianceEvent; onClose: () => void }) {
  const qc = useQueryClient();
  const { toast, error } = useToast();
  const [status, setStatus] = useState<EventStatus>(ev.status);
  const [notes, setNotes] = useState(ev.notes ?? '');
  const [evidence, setEvidence] = useState(ev.evidence_path ?? '');
  const m = useMutation({
    mutationFn: () => updateEvent(ev.id, status, notes || null, evidence || null),
    onSuccess: () => {
      toast('Calendar updated');
      void qc.invalidateQueries({ queryKey: ['events'] });
      void qc.invalidateQueries({ queryKey: ['dashboard'] });
      onClose();
    },
    onError: error,
  });
  return (
    <Modal open onClose={onClose} title={ev.title} footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="space-y-3">
        <Field label="Status"><Select value={status} onChange={(e) => setStatus(e.target.value as EventStatus)} options={['PLANNED', 'IN_PROGRESS', 'DONE']} /></Field>
        <Field label="Notes"><Textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
        <Field label="Evidence path" hint="Path in the 'evidence' storage bucket (e.g. 2026/msme1-h1-ack.pdf)"><Input value={evidence} onChange={(e) => setEvidence(e.target.value)} /></Field>
      </div>
    </Modal>
  );
}
