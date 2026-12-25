import React, { Fragment } from 'react';

const BULLET = /^\s*(?:[-*•]|\d+[.)])\s+/;

function renderInline(text: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`\n]+`)/g).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={i} className="font-semibold text-[var(--ag-text-primary)]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={i} className="italic text-[var(--ag-text-secondary)]">
          {part.slice(1, -1)}
        </em>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={i}
          className="rounded px-1.5 py-0.5 font-mono text-[0.88em] border"
          style={{
            backgroundColor: 'var(--ag-bg-control-subtle)',
            borderColor: 'var(--ag-border-subtle)',
            color: 'var(--ag-text-primary)',
          }}
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

/** Minimal markdown for model answers: paragraphs, bullet/numbered lists, **bold**, *italic* and `code`. */
export function RichText({ text, className = '' }: { text: string; className?: string }) {
  const blocks = text.trim().split(/\n{2,}/);
  return (
    <div className={`space-y-3 ${className}`}>
      {blocks.map((block, bi) => {
        const lines = block.split('\n').filter((l) => l.trim());
        if (lines.length > 0 && lines.every((l) => BULLET.test(l))) {
          const ordered = /^\s*\d/.test(lines[0]);
          const List = ordered ? 'ol' : 'ul';
          return (
            <List key={bi} className={`space-y-1.5 pl-5 ${ordered ? 'list-decimal' : 'list-disc'} marker:text-[var(--ag-text-muted)]`}>
              {lines.map((l, li) => (
                <li key={li}>{renderInline(l.replace(BULLET, ''))}</li>
              ))}
            </List>
          );
        }
        return (
          <p key={bi}>
            {lines.map((l, li) => (
              <Fragment key={li}>
                {li > 0 && <br />}
                {renderInline(l)}
              </Fragment>
            ))}
          </p>
        );
      })}
    </div>
  );
}
