import { useEffect, useRef, type KeyboardEvent } from "react";
import { Button, Kbd, ReasonButton } from "../ui";
import type { SegmentPair } from "./alignment";
import { currentSelection, extendSide, pairLabel, pairReason, pairSelection, toggleUnit, unpairedCount, type Gap, type Selection, type Side } from "./manualPairing";
import "./translation.css";

export interface PairComposerProps {
  source: string;
  target: string;
  pairs: readonly SegmentPair[];
  /** The stretches no pair covers (`unpairedGaps`); the composer is shown only when there is one. */
  gaps: readonly Gap[];
  selection: Selection | null;
  sourceLang?: string;
  targetLang?: string;
  /** Why nothing can be paired now (Show changes is on, the review is busy); null when it can. */
  blocked?: string | null;
  /** Focus the Pair button when Next pair appears (after Pair by hand or Unpair, whose buttons are gone). */
  focusOnMount?: boolean;
  onSelect: (selection: Selection | null) => void;
  /** The pairs with the selection paired by hand. */
  onPair: (pairs: SegmentPair[]) => void;
}

/**
 * Next pair (issue 595): the sentences no pair covers, per text, with the next unpaired sentence of each text
 * already selected, so a 1:1 pair is one Enter. S and T (or the + buttons, or a tap) add the following sentence for
 * n:m; with nothing selected on one side the button reads Not in the translation or Not in the source.
 */
export function PairComposer(props: PairComposerProps): JSX.Element {
  const { source, target, pairs, gaps, sourceLang, targetLang, blocked = null } = props;
  const disabled = blocked !== null;
  const selection = currentSelection(props.selection, gaps);
  const reason = blocked ?? pairReason(selection);
  const pairButton = useRef<HTMLButtonElement | null>(null);
  const counts = unpairedCount(gaps);
  const root = useRef<HTMLElement | null>(null);
  const selected = selection ? `${selection.gap}:${selection.source.join(",")}:${selection.translation.join(",")}` : "";
  // The selected sentences stay in sight in their lists (only the lists scroll, not the page).
  useEffect(() => {
    for (const list of root.current?.querySelectorAll<HTMLElement>(".pair-composer-list") ?? []) {
      const unit = list.querySelector<HTMLElement>('.pair-unit[aria-pressed="true"]'), title = list.querySelector<HTMLElement>(".pair-composer-list-title");
      if (!unit) continue;
      const box = list.getBoundingClientRect(), at = unit.getBoundingClientRect(), top = box.top + (title?.offsetHeight ?? 0);
      if (at.top < top || at.bottom > box.bottom) list.scrollTop += at.top - top - 4;
    }
  }, [selected]);
  const commit = () => {
    if (reason) return;
    const next = pairSelection(pairs, gaps, selection, source, target);
    if (!next) return;
    props.onSelect(null);
    props.onPair(next);
    pairButton.current?.focus({ preventScroll: true });
  };
  useEffect(() => { if (props.focusOnMount) pairButton.current?.focus({ preventScroll: true }); }, []); // eslint-disable-line react-hooks/exhaustive-deps -- on mount only
  const canExtend = (side: Side) => !disabled && extendSide(selection, gaps, side) !== selection;
  const extend = (side: Side) => { if (!disabled) props.onSelect(extendSide(selection, gaps, side)); };
  const onKey = (event: KeyboardEvent<HTMLElement>) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement) return;
    if (event.key === "Enter") { event.preventDefault(); commit(); }
    else if (event.key === "s" || event.key === "S") { event.preventDefault(); extend("source"); }
    else if (event.key === "t" || event.key === "T") { event.preventDefault(); extend("translation"); }
  };
  const list = (side: Side) => {
    const text = side === "source" ? source : target, lang = side === "source" ? sourceLang : targetLang;
    const name = side === "source" ? `Source (${sourceLang ?? "?"})` : `Translation (${targetLang ?? "?"})`;
    const shown = gaps.filter(gap => gap.units[side].length);
    return <div className="pair-composer-list" role="group" aria-label={`${name}, not paired`}>
      <h4 className="pair-composer-list-title">{name} <span className="pair-composer-muted">{`· ${counts[side]} not paired`}</span></h4>
      {shown.length === 0 ? <p className="pair-composer-muted">Every sentence is paired.</p> : shown.map(gap => <div key={gap.index} className="pair-composer-gap">
        {gaps.length > 1 && <p className="pair-composer-where">{gap.index === 0 ? "Before pair 1" : gap.index === pairs.length ? `After pair ${gap.index}` : `Between pairs ${gap.index} and ${gap.index + 1}`}</p>}
        <ul>
          {gap.units[side].map((unit, position) => {
            const on = selection?.gap === gap.index && selection[side].includes(position);
            return <li key={unit.start}>
              <button type="button" className="pair-unit" aria-pressed={on} disabled={disabled} lang={lang}
                onClick={() => props.onSelect(toggleUnit(selection, gaps, side, gap.index, position))}>{text.slice(unit.start, unit.end)}</button>
            </li>;
          })}
        </ul>
      </div>)}
    </div>;
  };
  return <section ref={root} className="pair-composer" aria-labelledby="pair-composer-title" onKeyDown={onKey}>
    <h3 id="pair-composer-title" className="pair-composer-title">Next pair</h3>
    <p className="pair-composer-help">The next sentence of each text not paired yet is selected. Press <Kbd>Enter</Kbd> or <strong>Pair</strong> to pair them.
      Add the following sentence with <Kbd>S</Kbd> or <Kbd>T</Kbd>, or tap a sentence to add or remove it.</p>
    <div className="pair-composer-lists">{list("source")}{list("translation")}</div>
    <div className="pair-composer-bar">
      <span className="pair-composer-muted" role="status">{selection ? `${selection.source.length} source · ${selection.translation.length} translated selected` : "Nothing selected"}</span>
      <Button size="sm" disabled={!canExtend("source")} onClick={() => extend("source")}>+ Source sentence <Kbd>S</Kbd></Button>
      <Button size="sm" disabled={!canExtend("translation")} onClick={() => extend("translation")}>+ Translated sentence <Kbd>T</Kbd></Button>
      <ReasonButton ref={pairButton} size="sm" variant="primary" reason={reason} onClick={commit}>{pairLabel(selection)} <Kbd>Enter</Kbd></ReasonButton>
    </div>
  </section>;
}
