import { backend } from './client';
import type { AuthSession } from './backend';
import type { Me } from './types';

export type { AuthSession };
export const getSession = () => backend.auth.getSession();
export const onAuthChange = (cb: (s: AuthSession | null) => void) => backend.auth.onChange(cb);
export const signInMicrosoft = () => backend.auth.signInMicrosoft();
export const signInEmail = (email: string) => backend.auth.signInEmail(email);
export const signInPassword = (email: string, password: string) => backend.auth.signInPassword(email, password);
export const updatePassword = async (password: string) => {
  await backend.auth.updatePassword(password);
  await backend.rpc<void>('password_changed');
};
export const signOut = () => backend.auth.signOut();
export const fetchMe = () => backend.rpc<Me | null>('me');
