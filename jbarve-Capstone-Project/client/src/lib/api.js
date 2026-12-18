import { useCallback, useEffect, useState } from 'react';

let getToken = async () => null;
export const setTokenSource = (source) => { getToken = source; };

async function send(method, path, body) {
  const token = await getToken();
  const isForm = body instanceof FormData;
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        ...(token && { Authorization: `Bearer ${token}` }),
        ...(body && !isForm && { 'Content-Type': 'application/json' }),
      },
      body: isForm ? body : body && JSON.stringify(body),
    });
  } catch {
    throw new Error('The server cannot be reached. Check your connection and try again.');
  }
  if (response.ok) return response;
  const details = await response.json().catch(() => ({}));
  const error = new Error(details.error ?? 'Something went wrong. Please try again.');
  error.fields = details.fields ?? {};
  error.status = response.status;
  throw error;
}

const json = async (...args) => (await send(...args)).json();

/** Hands a file to the browser's downloads. */
export function saveFile(blob, fileName) {
  const url = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement('a'), { href: url, download: fileName });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const api = {
  get: (path) => json('GET', path),
  post: (path, body) => json('POST', path, body),
  put: (path, body) => json('PUT', path, body),
  /** Files need the login token too, so they are fetched first and then saved. */
  async download(path, fileName) {
    saveFile(await (await send('GET', path)).blob(), fileName);
  },
};

/** Loads data for a screen. Pass null to load nothing. */
export function useApi(path) {
  const [state, setState] = useState({ data: null, error: null, path: null });
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (!path) return undefined;
    let current = true;
    api.get(path).then(
      (data) => current && setState({ data, error: null, path }),
      (error) => current && setState({ data: null, error, path }),
    );
    return () => { current = false; };
  }, [path, version]);
  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data: state.data, error: state.error, loading: Boolean(path) && state.path !== path, reload };
}

/** Builds "?a=1&b=2", leaving out empty values. */
export function query(values) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value !== '' && value !== null && value !== undefined) params.set(key, value);
  }
  const text = params.toString();
  return text && `?${text}`;
}
