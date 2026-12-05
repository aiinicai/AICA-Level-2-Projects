import { backend } from './client';
import type { ChatResponse } from './types';

export interface ChatRequest {
  session_id?: string | null;
  message: string;
  context: { screen: string; filters: Record<string, unknown> };
}
export const sendChat = (req: ChatRequest) => backend.callFunction<ChatResponse>('chat', req);
