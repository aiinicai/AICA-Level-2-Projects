import { backend } from './client';
import type { Notification } from './types';

export async function listNotifications(limit = 30) {
  return (await backend.list<Notification>('notification', { order: [{ col: 'created_at', asc: false }], range: [0, limit - 1] })).rows;
}
export const markRead = (ids: number[]) => backend.rpc<void>('notifications_mark_read', { p_ids: ids });
