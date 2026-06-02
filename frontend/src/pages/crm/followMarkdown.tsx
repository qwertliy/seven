import type { ReactNode } from "react";

export function renderFollowMarkdown(markdown?: string | null): ReactNode {
  const text = markdown?.trim();
  if (!text) return "-";
  return text.split(/\r?\n/).map((line, index) => {
    const current = line.trim();
    if (!current) {
      return <div key={index} className="crm-follow-markdown-space" />;
    }
    const heading = current.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      const level = heading[1].length;
      return (
        <div
          key={index}
          className={`crm-follow-markdown-heading crm-follow-markdown-heading-${level}`}
        >
          {heading[2]}
        </div>
      );
    }
    if (/^[-*]\s+/.test(current)) {
      return (
        <div key={index} className="crm-follow-markdown-list">
          <span className="crm-follow-markdown-bullet">•</span>
          <span>{current.replace(/^[-*]\s+/, "")}</span>
        </div>
      );
    }
    return (
      <p key={index} className="crm-follow-markdown-paragraph">
        {current}
      </p>
    );
  });
}
