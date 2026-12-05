import { marked } from 'marked';
import DOMPurify from 'dompurify';
import { useMemo } from 'react';

marked.setOptions({ gfm: true, breaks: false });

export function renderMarkdown(md: string): string {
  const html = marked.parse(md ?? '', { async: false }) as string;
  return DOMPurify.sanitize(html, { USE_PROFILES: { html: true }, FORBID_TAGS: ['style', 'iframe', 'form', 'input'], FORBID_ATTR: ['style'] });
}

export function Markdown({ md, className = '' }: { md: string; className?: string }) {
  const html = useMemo(() => renderMarkdown(md), [md]);
  return <div className={`md text-sm ${className}`} dangerouslySetInnerHTML={{ __html: html }} />;
}
