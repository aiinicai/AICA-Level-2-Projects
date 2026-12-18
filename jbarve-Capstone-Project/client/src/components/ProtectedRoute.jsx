import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { Loading } from './Feedback.jsx';

/** need = "canEdit" or "isAdmin" for pages that some roles may not open. */
export default function ProtectedRoute({ need }) {
  const session = useAuth();
  const location = useLocation();
  if (session.loading) return <Loading />;
  if (session.error) {
    return (
      <main className="mx-auto max-w-md p-8">
        <h1>You cannot open the app</h1>
        <p className="my-4 text-zinc-600">{session.error.message}</p>
        <div className="flex gap-2">
          <button className="btn" onClick={() => window.location.reload()}>Try again</button>
          <button className="btn" onClick={() => session.auth.signOut()}>Sign out</button>
        </div>
      </main>
    );
  }
  if (!session.user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (need && !session[need]) return <div><h1>No access</h1><p className="mt-2 text-zinc-600">Your role does not include this page.</p></div>;
  return <Outlet />;
}
