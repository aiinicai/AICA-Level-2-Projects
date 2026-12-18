import { Route, Routes } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import AssetDetail from './pages/AssetDetail.jsx';
import AssetEdit from './pages/AssetEdit.jsx';
import AssetList from './pages/AssetList.jsx';
import Dashboard from './pages/Dashboard.jsx';
import ImportAssets from './pages/ImportAssets.jsx';
import Login from './pages/Login.jsx';
import People from './pages/People.jsx';
import Repairs from './pages/Repairs.jsx';
import SetPassword from './pages/SetPassword.jsx';
import Settings from './pages/Settings.jsx';
import Vendors from './pages/Vendors.jsx';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/set-password" element={<SetPassword />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="assets" element={<AssetList />} />
          <Route path="assets/:id" element={<AssetDetail />} />
          <Route path="repairs" element={<Repairs />} />
          <Route path="people" element={<People />} />
          <Route path="vendors" element={<Vendors />} />
          <Route element={<ProtectedRoute need="canEdit" />}>
            <Route path="assets/new" element={<AssetEdit />} />
            <Route path="assets/:id/edit" element={<AssetEdit />} />
            <Route path="import" element={<ImportAssets />} />
          </Route>
          <Route element={<ProtectedRoute need="isAdmin" />}>
            <Route path="settings/:tab?" element={<Settings />} />
          </Route>
          <Route path="*" element={<div><h1>Page not found</h1><p className="mt-2 text-zinc-600">Check the address, or use the menu.</p></div>} />
        </Route>
      </Route>
    </Routes>
  );
}
