/** Summary before submitting the consolidation (X12, T10): the decisions and terms kept twice, then "Submit". When the
 *  server answers with advisory warnings (values by default, modifiers, #57), they are listed in the same dialog and only
 *  "Submit with N warnings" acknowledges them. A modifier term kept as a finding is named with its group and a way to
 *  jump there, already before the first Submit where the view knows it (issue 470); so is a modifier without a text span
 *  (issue 693). The button counts what the lines count. */
import { errorMessage } from "../admin/errors";
import { Button, Dialog, InlineMessage } from "../ui";
import { nextStepText } from "./consolidationText";
import type { ModifierFinding } from "./groupModel";
import type { AxisWarning } from "./useConsolidation";

export interface SummaryDialogProps {
  open: boolean;
  /** The consolidator leads the project and accepts the result themselves (issue 143). */
  lead?: boolean;
  /** A practice task (issue 266): nobody accepts the result. */
  practice?: boolean;
  summary: string;
  /** R-3: terms the result holds more than once ("More than one finding with the same term: Fatigue."). */
  duplicates?: string | null;
  busy: boolean;
  warning: AxisWarning | null;
  error: unknown;
  /** The findings whose term is a modifier term: before the first Submit those the view knows, then the server's. */
  modifierFindings?: readonly ModifierFinding[];
  /** The findings with a modifier without a text span, from the server's warning (issue 693). */
  unlinkedFindings?: readonly ModifierFinding[];
  /** "Open in full editor" is offered: the unlinked-modifier warning names it as the way to link a span. */
  fullEditor?: boolean;
  /** Closes the dialog and shows the group ("Go to group"). */
  onShowGroup?: (groupId: string) => void;
  /** `acknowledged`: the second click, after the warnings were shown. */
  onSubmit: (acknowledged: boolean) => void;
  onClose: () => void;
}

const findings = (count: number) => count === 1 ? "1 finding has" : `${count} findings have`;

export const asFindingLine = (count: number) => `${count === 1 ? "1 finding uses" : `${count} findings use`} a modifier term (such as Severe) as the finding itself.`;

/** "1 modifier has no text span." (issue 693): one entry per modifier, as the dialog names them. */
export const unlinkedLine = (count: number) => `${count === 1 ? "1 modifier has" : `${count} modifiers have`} no text span.`;

export interface WarningLine {
  kind: "values" | "as-finding" | "modifiers" | "unlinked";
  text: string;
  /** What the line counts (findings, or modifiers for "unlinked"); the button adds these up. */
  count: number;
}

/** The warning lines in plain words; "Some findings have values filled in by default." when the server counts none. */
export function warningLines(warning: AxisWarning): WarningLine[] {
  const unlinked = warning.unlinkedModifierIds?.length || (warning.unlinkedModifiers ?? 0);
  const lines: (WarningLine | null)[] = [
    warning.count > 0 || (!warning.modifiers && !warning.asFinding && !unlinked)
      ? { kind: "values", count: Math.max(1, warning.count), text: `${warning.count ? findings(warning.count) : "Some findings have"} values filled in by default, not chosen.` } : null,
    warning.asFinding > 0 ? { kind: "as-finding", count: warning.asFinding, text: asFindingLine(warning.asFinding) } : null,
    warning.modifiers > 0 ? { kind: "modifiers", count: warning.modifiers, text: `${findings(warning.modifiers)} a modifier warning: a cohort term, or two of one kind.` } : null,
    unlinked > 0 ? { kind: "unlinked", count: unlinked, text: unlinkedLine(unlinked) } : null,
  ];
  return lines.filter((line): line is WarningLine => line !== null);
}

/** "Submit with 3 warnings": every listed finding (or unlinked modifier) counts once, as in the lines (issue 693). */
export const warningCount = (lines: readonly WarningLine[]): number => lines.reduce((sum, line) => sum + line.count, 0);

export function SummaryDialog({ open, lead = false, practice = false, summary, duplicates, busy, warning, error, modifierFindings = [], unlinkedFindings = [], fullEditor = false, onShowGroup, onSubmit, onClose }: SummaryDialogProps): JSX.Element {
  const lines = warning ? warningLines(warning) : [];
  const count = warningCount(lines);
  // "1 finding uses a modifier term (such as Severe) as the finding itself: Neonatal onset “since birth” [Go to group]".
  const named = (line: string, list: readonly ModifierFinding[], after?: string) => !list.length ? line : <>
    {line.replace(/\.$/, ":")}
    <ul className="cons-warning-findings">{list.map((finding, index) => <li key={`${finding.groupId} ${finding.label} ${index}`}>
      {finding.label}{finding.groupId !== null && onShowGroup && <>{" "}
        <Button size="sm" aria-label={`Go to group, ${finding.label}`} aria-disabled={busy || undefined} onClick={() => { if (!busy) onShowGroup(finding.groupId!); }}>Go to group</Button></>}
    </li>)}</ul>
    {after && <p className="cons-warning-after">{after}</p>}
  </>;
  // The group editor links no spans: the full editor does (issue 693).
  const linkHint = fullEditor ? "To link a span, use Open in full editor." : undefined;
  const lineContent = (line: WarningLine) => line.kind === "as-finding" ? named(line.text, modifierFindings)
    : line.kind === "unlinked" ? named(line.text, unlinkedFindings, linkHint) : line.text;
  return <Dialog open={open} title="Submit consolidation?" onClose={busy ? undefined : onClose} footer={<>
    <Button onClick={() => { if (!busy) onClose(); }} aria-disabled={busy || undefined}>Back</Button>
    <Button variant="primary" loading={busy} onClick={() => onSubmit(!!warning)}>
      {warning ? `Submit with ${count} ${count === 1 ? "warning" : "warnings"}` : "Submit"}</Button>
  </>}>
    {!practice && <p>{nextStepText(lead)}</p>}
    <p className="cons-summary">{summary}</p>
    {duplicates && <InlineMessage tone="warning">{duplicates}</InlineMessage>}
    {!warning && modifierFindings.length > 0 && <InlineMessage tone="warning">{named(asFindingLine(modifierFindings.length), modifierFindings)}</InlineMessage>}
    {warning && <InlineMessage tone="warning" title="Check before you submit">
      <ul className="cons-warning-list">{lines.map(line => <li key={line.kind}>{lineContent(line)}</li>)}</ul>
    </InlineMessage>}
    {!!error && <InlineMessage tone="error">{errorMessage(error)}</InlineMessage>}
  </Dialog>;
}
