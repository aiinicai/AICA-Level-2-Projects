import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import { AuthProvider } from './context/AuthContext.jsx';
import { startAuth } from './lib/supabase.js';
import './index.css';

const root = createRoot(document.getElementById('root'));

startAuth().then(
  (auth) => root.render(
    <StrictMode>
      <BrowserRouter>
        <AuthProvider auth={auth}><App /></AuthProvider>
      </BrowserRouter>
    </StrictMode>,
  ),
  () => root.render(
    <main className="mx-auto max-w-md p-8">
      <h1>The server cannot be reached</h1>
      <p className="my-4 text-zinc-600">It may be starting up. Wait a minute, then try again.</p>
      <button className="btn" onClick={() => window.location.reload()}>Try again</button>
    </main>,
  ),
);
