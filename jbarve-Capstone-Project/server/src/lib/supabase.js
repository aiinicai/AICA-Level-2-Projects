import { createClient } from '@supabase/supabase-js';
import { AppError } from './errors.js';

const BUCKET = 'asset-files';

function adminClient(config) {
  return createClient(config.supabaseUrl, config.supabaseSecretKey, {
    auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
  });
}

export function createAuth(config) {
  const supabase = adminClient(config);

  async function link(type, email) {
    const { data, error } = await supabase.auth.admin.generateLink({ type, email });
    if (error) throw new AppError(400, error.message);
    const token = encodeURIComponent(data.properties.hashed_token);
    // Kept after the # so the token is not written to server logs.
    return { userId: data.user.id, link: `${config.appUrl}/set-password#type=${type}&token=${token}` };
  }

  return {
    /** Returns the user id for a valid login token, otherwise null. */
    async verify(token) {
      const { data, error } = await supabase.auth.getClaims(token);
      return error ? null : data?.claims?.sub ?? null;
    },
    invite: (email) => link('invite', email),
    resetLink: (email) => link('recovery', email),
    async removeUser(userId) {
      await supabase.auth.admin.deleteUser(userId);
    },
  };
}

export function createStorage(config) {
  const bucket = adminClient(config).storage.from(BUCKET);
  return {
    async upload(path, buffer, contentType) {
      const { error } = await bucket.upload(path, buffer, { contentType });
      if (error) throw new AppError(502, `The file could not be stored: ${error.message}`);
    },
    async remove(path) {
      await bucket.remove([path]);
    },
    async signedUrl(path, fileName) {
      const { data, error } = await bucket.createSignedUrl(path, 60, { download: fileName });
      if (error) throw new AppError(502, `The file could not be opened: ${error.message}`);
      return data.signedUrl;
    },
  };
}
