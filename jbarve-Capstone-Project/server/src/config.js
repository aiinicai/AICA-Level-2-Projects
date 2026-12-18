const REQUIRED = ['DATABASE_URL', 'SUPABASE_URL', 'SUPABASE_PUBLISHABLE_KEY', 'SUPABASE_SECRET_KEY', 'APP_URL'];

export function loadConfig(env = process.env) {
  const missing = REQUIRED.filter((name) => !env[name]);
  if (missing.length) {
    throw new Error(`Missing settings in .env: ${missing.join(', ')}. See .env.example.`);
  }
  // Checked here so that a typing mistake gives a clear message and never prints a password.
  if (!/^postgres(ql)?:\/\//.test(env.DATABASE_URL) || !URL.canParse(env.DATABASE_URL)) {
    throw new Error('DATABASE_URL in .env is not a valid address. It must start with postgresql:// and symbols in the password must be URL-encoded.');
  }
  if (!URL.canParse(env.SUPABASE_URL)) throw new Error('SUPABASE_URL in .env is not a valid address.');
  if (env.SUPABASE_SECRET_KEY.startsWith('sb_publishable_')) {
    throw new Error('SUPABASE_SECRET_KEY in .env holds the publishable key. Use the key that starts with sb_secret_.');
  }
  return {
    databaseUrl: env.DATABASE_URL,
    databaseCaFile: env.DATABASE_CA_FILE || null,
    supabaseUrl: env.SUPABASE_URL.replace(/\/$/, ''),
    supabasePublishableKey: env.SUPABASE_PUBLISHABLE_KEY,
    supabaseSecretKey: env.SUPABASE_SECRET_KEY,
    appUrl: env.APP_URL.replace(/\/$/, ''),
    port: Number(env.PORT) || 3001,
    production: env.NODE_ENV === 'production',
    currency: env.CURRENCY || 'INR',
    locale: env.LOCALE || 'en-IN',
    timezone: env.TIMEZONE || 'Asia/Kolkata',
  };
}

/** Today's date as YYYY-MM-DD in the organisation's own time zone. */
export function today(config) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: config.timezone }).format(new Date());
}
