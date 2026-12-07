import { backend } from './client';
import type { HelpArticle, HelpSearchHit } from './types';

export async function listArticles() {
  return (await backend.list<HelpArticle>('help_article', { order: [{ col: 'section_no' }, { col: 'id' }] })).rows;
}
export async function getArticle(id: string) {
  const { rows } = await backend.list<HelpArticle>('help_article', { filters: [{ col: 'id', op: 'eq', value: id }] });
  return rows[0] ?? null;
}
export async function getArticleByKey(key: string) {
  const { rows } = await backend.list<HelpArticle>('help_article', { filters: [{ col: 'help_keys', op: 'contains', value: [key] }], order: [{ col: 'section_no' }] });
  return rows[0] ?? null;
}
export const searchHelp = (q: string, limit = 8) => backend.rpc<HelpSearchHit[]>('search_help', { p_query: q, p_limit: limit });
