import { useNavigate, useParams } from 'react-router-dom';
import { Loaded, PageHeader } from '../components/Feedback.jsx';
import AssetForm from '../features/assets/AssetForm.jsx';
import { api, useApi } from '../lib/api.js';

export default function AssetEdit() {
  const { id } = useParams();
  const navigate = useNavigate();
  const asset = useApi(id ? `/assets/${id}` : null);
  const types = useApi('/asset-types');
  const locations = useApi('/locations');
  const vendors = useApi('/vendors');

  async function save(values) {
    if (id) await api.put(`/assets/${id}`, values);
    const target = id ?? (await api.post('/assets', values)).id;
    navigate(`/assets/${target}`, { replace: true });
  }

  const sources = [types, locations, vendors, ...(id ? [asset] : [])];
  const failed = sources.find((source) => source.error);
  const ready = sources.every((source) => source.data);
  return (
    <>
      <PageHeader title={id ? `Edit ${asset.data?.asset_number ?? 'asset'}` : 'Add asset'} />
      <Loaded source={failed ?? { data: ready }}>
        {() => <AssetForm asset={asset.data} types={types.data} locations={locations.data} vendors={vendors.data} onSave={save} onCancel={() => navigate(-1)} />}
      </Loaded>
    </>
  );
}
