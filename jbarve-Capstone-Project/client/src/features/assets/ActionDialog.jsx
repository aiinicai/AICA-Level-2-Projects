import { Loading } from '../../components/Feedback.jsx';
import Modal, { FormDialog } from '../../components/Modal.jsx';
import { api, useApi } from '../../lib/api.js';
import { today } from '../../lib/format.js';
import { choices, conditionField, personLabel, purchaseFields, repairFields } from './fields.js';

const notes = { name: 'notes', label: 'Notes', type: 'textarea', wide: true };
const personField = (people, label) => ({ name: 'person_id', label, type: 'select', required: true, wide: true, options: choices(people, personLabel) });
const dateField = (name, label) => ({ name, label, type: 'date', required: true, max: today() });

/** Describes every pop-up on the asset page: which list it needs, its fields and where it saves. */
const ACTIONS = {
  issue: {
    list: '/people',
    build: (asset, people) => ({
      title: `Issue ${asset.asset_number}`, saveLabel: 'Issue',
      initial: { issued_on: today(), issue_condition: asset.condition },
      fields: [personField(people, 'Issue to'), dateField('issued_on', 'Issue date'), conditionField('issue_condition'), notes],
    }),
  },
  return: {
    build: (asset) => ({
      title: `Return ${asset.asset_number}`, saveLabel: 'Return', note: `Currently with ${asset.custodian_name}.`,
      initial: { returned_on: today(), return_condition: asset.condition },
      fields: [dateField('returned_on', 'Return date'), conditionField('return_condition'), notes],
    }),
  },
  transfer: {
    list: '/people',
    build: (asset, people) => ({
      title: `Transfer ${asset.asset_number}`, saveLabel: 'Transfer', note: `Currently with ${asset.custodian_name}.`,
      initial: { transferred_on: today(), condition: asset.condition },
      fields: [personField(people.filter((p) => p.id !== asset.custodian_id), 'Transfer to'), dateField('transferred_on', 'Transfer date'), conditionField(), notes],
    }),
  },
  move: {
    list: '/locations',
    build: (asset, locations) => ({
      title: `Move ${asset.asset_number}`, saveLabel: 'Move', note: `Currently at ${asset.location_name ?? 'no location'}.`,
      initial: { moved_on: today() },
      fields: [
        { name: 'to_location_id', label: 'New location', type: 'select', required: true, wide: true, options: choices(locations.filter((l) => l.id !== asset.location_id), (l) => l.name) },
        dateField('moved_on', 'Move date'), { name: 'reason', label: 'Reason' },
      ],
    }),
  },
  retire: {
    build: (asset) => ({
      title: `Retire ${asset.asset_number}`, saveLabel: 'Confirm', note: 'The asset and its history are kept. An Admin can restore it later.',
      initial: { lifecycle: 'retired', lifecycle_date: today() },
      fields: [
        { name: 'lifecycle', label: 'Mark as', type: 'select', required: true, options: [{ value: 'retired', label: 'Retired' }, { value: 'lost', label: 'Lost' }] },
        dateField('lifecycle_date', 'Date'), { name: 'lifecycle_note', label: 'Reason', type: 'textarea', required: true, wide: true },
      ],
    }),
  },
  purchase: {
    list: '/vendors', method: 'put',
    build: (asset, vendors) => ({
      title: `Purchase details for ${asset.asset_number}`,
      initial: Object.fromEntries(purchaseFields([]).map(({ name }) => [name, asset[name] ?? ''])),
      fields: purchaseFields(vendors, asset.vendor_id),
    }),
  },
  maintenance: {
    list: '/vendors',
    build: (asset, vendors) => ({
      title: `Log repair for ${asset.asset_number}`, saveLabel: 'Log repair',
      initial: { type: 'repair', opened_on: today() }, fields: repairFields(vendors),
    }),
  },
};

export default function ActionDialog({ action, asset, onSaved, onClose }) {
  const { list, method = 'post', build } = ACTIONS[action];
  const source = useApi(list ?? null);
  if (list && !source.data) return <Modal title="One moment" onClose={onClose}>{source.error ? <p>{source.error.message}</p> : <Loading />}</Modal>;
  return (
    <FormDialog {...build(asset, source.data)} onClose={onClose}
      onSave={async (values) => { await api[method](`/assets/${asset.id}/${action}`, values); onSaved(); }} />
  );
}

/** Edit or close an existing repair. Also used by the Repairs page. */
export function RepairDialog({ repair, onSaved, onClose }) {
  const vendors = useApi('/vendors');
  if (!vendors.data) return <Modal title="One moment" onClose={onClose}>{vendors.error ? <p>{vendors.error.message}</p> : <Loading />}</Modal>;
  return (
    <FormDialog title="Update repair" initial={repair} fields={repairFields(vendors.data, repair.vendor_id)} onClose={onClose}
      onSave={async (values) => { await api.put(`/maintenance/${repair.id}`, values); onSaved(); }} />
  );
}
