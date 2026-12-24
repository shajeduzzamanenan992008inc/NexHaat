import React, { useState } from 'react';
import { Check, Copy, ExternalLink } from 'lucide-react';
import {
  type InlineToken,
  type MarkdownBlock,
  parseMarkdownBlocks,
} from '../lib/unifiedAiEngine';

interface SafeMarkdownProps {
  content: string;
  className?: string;
}

const CodeBlock: React.FC<{ language: string; code: string }> = ({ language, code }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable in restricted iframe.
    }
  };

  return (
    <div className="my-2.5 overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-900 text-slate-100">
      <div className="flex items-center justify-between px-3 py-1.5 bg-slate-800/90 border-b border-slate-700/80 text-[11px]">
        <span className="font-mono text-slate-300">{language || 'text'}</span>
        <button
          type="button"
          onClick={handleCopy}
          aria-label="Copy code snippet"
          className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-slate-200 hover:bg-slate-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400"
        >
          {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="p-3 overflow-x-auto text-xs leading-relaxed font-mono">
        <code>{code}</code>
      </pre>
    </div>
  );
};

function renderInline(tokens: InlineToken[], keyPrefix: string): React.ReactNode {
  return tokens.map((token, idx) => {
    const key = `${keyPrefix}-${idx}`;
    switch (token.type) {
      case 'text':
        return <React.Fragment key={key}>{token.value}</React.Fragment>;
      case 'strong':
        return (
          <strong key={key} className="font-semibold text-inherit">
            {renderInline(token.children, key)}
          </strong>
        );
      case 'em':
        return (
          <em key={key} className="italic">
            {renderInline(token.children, key)}
          </em>
        );
      case 'code':
        return (
          <code
            key={key}
            className="rounded-md bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 font-mono text-[0.85em] text-slate-800 dark:text-slate-100 border border-slate-200/80 dark:border-slate-700"
          >
            {token.value}
          </code>
        );
      case 'link':
        return (
          <a
            key={key}
            href={token.href}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-0.5 font-medium text-blue-700 dark:text-sky-400 underline underline-offset-2 hover:text-blue-900 dark:hover:text-sky-300"
          >
            <span>{token.label}</span>
            <ExternalLink className="w-3 h-3 shrink-0" aria-hidden="true" />
          </a>
        );
      default:
        return null;
    }
  });
}

function renderBlock(block: MarkdownBlock, idx: number): React.ReactNode {
  const key = `blk-${idx}`;
  switch (block.type) {
    case 'heading': {
      const cls =
        block.level === 1
          ? 'text-base font-bold mt-3 mb-1.5'
          : block.level === 2
            ? 'text-sm font-bold mt-2.5 mb-1'
            : 'text-sm font-semibold mt-2 mb-1';
      return (
        <p key={key} role="heading" aria-level={Math.min(block.level + 2, 6)} className={cls}>
          {renderInline(block.children, key)}
        </p>
      );
    }
    case 'paragraph':
      return (
        <p key={key} className="leading-relaxed my-1.5 first:mt-0 last:mb-0">
          {renderInline(block.children, key)}
        </p>
      );
    case 'code_block':
      return <CodeBlock key={key} language={block.language} code={block.code} />;
    case 'blockquote':
      return (
        <blockquote
          key={key}
          className="my-2 border-l-2 border-blue-500/70 pl-3 py-0.5 text-slate-600 dark:text-slate-300 italic"
        >
          {renderInline(block.children, key)}
        </blockquote>
      );
    case 'list':
      return block.ordered ? (
        <ol key={key} className="my-1.5 list-decimal list-inside space-y-1">
          {block.items.map((item, itemIdx) => (
            <li key={`${key}-${itemIdx}`} className="leading-relaxed">
              {renderInline(item, `${key}-${itemIdx}`)}
            </li>
          ))}
        </ol>
      ) : (
        <ul key={key} className="my-1.5 list-disc list-inside space-y-1">
          {block.items.map((item, itemIdx) => (
            <li key={`${key}-${itemIdx}`} className="leading-relaxed">
              {renderInline(item, `${key}-${itemIdx}`)}
            </li>
          ))}
        </ul>
      );
    case 'table':
      return (
        <div key={key} className="my-2 overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
          <table className="w-full border-collapse text-left text-xs tabular-nums">
            <thead className="bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200">
              <tr>
                {block.headers.map((head, hIdx) => (
                  <th key={`${key}-h-${hIdx}`} className="px-2.5 py-1.5 font-semibold border-b border-slate-200 dark:border-slate-700">
                    {renderInline(head, `${key}-h-${hIdx}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-700">
              {block.rows.map((row, rIdx) => (
                <tr key={`${key}-r-${rIdx}`} className="bg-white dark:bg-slate-900/50">
                  {row.map((cell, cIdx) => (
                    <td key={`${key}-c-${rIdx}-${cIdx}`} className="px-2.5 py-1.5 align-top">
                      {renderInline(cell, `${key}-c-${rIdx}-${cIdx}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    case 'hr':
      return <hr key={key} className="my-3 border-slate-200 dark:border-slate-700" />;
    default:
      return null;
  }
}

export const SafeMarkdown: React.FC<SafeMarkdownProps> = ({ content, className = '' }) => {
  const blocks = parseMarkdownBlocks(content);
  return <div className={`text-sm break-words ${className}`}>{blocks.map(renderBlock)}</div>;
};
