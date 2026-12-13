import type { ReactNode } from "react";

export function EmptyState({ title, children, action, level = 2, compact = false }: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  level?: 2 | 3;
  compact?: boolean;
}): JSX.Element {
  const Heading = level === 3 ? "h3" : "h2";
  return <div className={compact ? "empty-state empty-state--compact" : "empty-state"}>
    <Heading className="empty-state-title">{title}</Heading>
    {children != null && children !== false && <div className="empty-state-body">{children}</div>}
    {action != null && action !== false && <div className="empty-state-action">{action}</div>}
  </div>;
}
