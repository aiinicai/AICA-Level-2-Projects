// Backend port. The only place that knows about Supabase is ./supabaseBackend.ts.
// A future AWS move implements this same interface (e.g. API Gateway + Cognito).

export type FilterOp = 'eq' | 'neq' | 'in' | 'ilike' | 'gte' | 'lte' | 'lt' | 'gt' | 'contains' | 'is_null' | 'not_null';

export interface Filter {
  col: string;
  op: FilterOp;
  value?: unknown;
}

export interface ListOptions {
  filters?: Filter[];
  /** case-insensitive "contains" across several text columns (OR) */
  search?: { cols: string[]; text: string };
  order?: { col: string; asc?: boolean }[];
  /** inclusive row range, 0-based, like PostgREST */
  range?: [number, number];
  count?: boolean;
}

export interface AuthSession {
  access_token: string;
  email: string | null;
  user_id: string;
}

export interface Backend {
  readonly kind: 'supabase' | 'mock';
  list<T>(table: string, opts?: ListOptions): Promise<{ rows: T[]; count: number | null }>;
  rpc<T>(fn: string, args?: Record<string, unknown>): Promise<T>;
  insert<T>(table: string, row: Record<string, unknown>): Promise<T>;
  upload(bucket: string, path: string, file: File): Promise<string>;
  signedUrl(bucket: string, path: string, seconds?: number): Promise<string>;
  callFunction<T>(name: string, body: unknown): Promise<T>;
  auth: {
    getSession(): Promise<AuthSession | null>;
    onChange(cb: (s: AuthSession | null) => void): () => void;
    signInMicrosoft(): Promise<void>;
    signInEmail(email: string): Promise<void>;
    signInPassword(email: string, password: string): Promise<void>;
    updatePassword(password: string): Promise<void>;
    signOut(): Promise<void>;
  };
}

export class ApiError extends Error {
  code?: string;
  details?: string;
  constructor(message: string, code?: string, details?: string) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.details = details;
  }
}
