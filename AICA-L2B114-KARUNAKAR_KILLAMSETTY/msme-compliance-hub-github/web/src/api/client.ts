import type { Backend } from './backend';
import { createSupabaseBackend } from './supabaseBackend';
import { createMockBackend } from '@/mock/mockBackend';

export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';
const url = import.meta.env.VITE_SUPABASE_URL ?? '';
const key = import.meta.env.VITE_SUPABASE_ANON_KEY ?? '';
export const CONFIG_MISSING = !USE_MOCK && (!url || !key);

export const backend: Backend = USE_MOCK || CONFIG_MISSING ? createMockBackend() : createSupabaseBackend(url, key);
