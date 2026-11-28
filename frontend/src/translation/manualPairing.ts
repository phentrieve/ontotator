/**
 * Pairing by hand (issue 595, owner's decisions 1a, 2a, 3a, 4a): the reviewer pairs the sentences of the source and
 * the translation that no segment pair covers yet. A pair made here is a segment pair (see `alignment.ts`) with
 * `origin: "manual"`, so it is checked, edited, merged, split, stored and kept by Align again like any other.
 *
 * Pairs stay in order and do not overlap (`pairsFit`), so unpaired sentences lie in gaps between pairs. A selection
 * lies in one gap and is contiguous on each side; it may be empty on one side (1:0 or 0:1). Pure functions, no DOM.
 */
import { pairsFit, splitSegments, type AlignOptions, type SegmentPair, type Span } from "./alignment";

export type Side = "source" | "translation";
export const SIDES: readonly Side[] = ["source", "translation"];

/** A stretch of both texts that no pair covers: after pair `index - 1` and before pair `index`. */
export interface Gap {
  index: number;
  source: Span;
  translation: Span;
  /** The sentences in the gap, per side (clauses of one sentence joined; white space left out). */
  units: Record<Side, Span[]>;
}

/** The sentences the reviewer selected: positions in one gap's `units`, ascending and contiguous per side. */
export interface Selection {
  gap: number;
  source: number[];
  translation: number[];
}

const visible = /\S/u;

/** The sentences of a text between `from` and `to`: the segments of one sentence joined, white space trimmed. */
export function sentenceUnits(text: string, lang: string | undefined, from: number, to: number): Span[] {
  const units: Span[] = [];
  let sentence = -1;
  for (const segment of splitSegments(text, lang, from, to)) {
    const body = text.slice(segment.start, segment.end);
    if (!visible.test(body)) continue;
    const start = segment.start + (body.length - body.trimStart().length), end = segment.start + body.trimEnd().length;
    if (segment.sentence === sentence && units.length) units[units.length - 1] = { start: units[units.length - 1].start, end };
    else units.push({ start, end });
    sentence = segment.sentence;
  }
  return units;
}

/** The gaps with at least one unpaired sentence, in reading order. */
export function unpairedGaps(pairs: readonly SegmentPair[], source: string, target: string, options: AlignOptions = {}): Gap[] {
  const gaps: Gap[] = [];
  for (let index = 0; index <= pairs.length; index++) {
    const before = pairs[index - 1], after = pairs[index];
    const sourceSpan = { start: before?.source.end ?? 0, end: after?.source.start ?? source.length };
    const targetSpan = { start: before?.translation.end ?? 0, end: after?.translation.start ?? target.length };
    const units = (text: string, span: Span, lang?: string) => visible.test(text.slice(span.start, span.end)) ? sentenceUnits(text, lang, span.start, span.end) : [];
    const gap = { index, source: sourceSpan, translation: targetSpan,
      units: { source: units(source, sourceSpan, options.sourceLang), translation: units(target, targetSpan, options.targetLang) } };
    if (gap.units.source.length || gap.units.translation.length) gaps.push(gap);
  }
  return gaps;
}

const firstOf = (gap: Gap, side: Side) => gap.units[side].length ? [0] : [];

/** What Next pair starts with: the first unpaired sentence of each text, in the first gap. Null when all are paired. */
export function proposal(gaps: readonly Gap[]): Selection | null {
  const gap = gaps[0];
  return gap ? { gap: gap.index, source: firstOf(gap, "source"), translation: firstOf(gap, "translation") } : null;
}

/** The selection if it still fits the gaps (texts and pairs may have changed since), else the proposal. */
export function currentSelection(selection: Selection | null, gaps: readonly Gap[]): Selection | null {
  const gap = selection && gaps.find(candidate => candidate.index === selection.gap);
  if (!selection || !gap) return proposal(gaps);
  const fits = (side: Side) => selection[side].every((position, i) => position < gap.units[side].length && (i === 0 || position === selection[side][i - 1] + 1));
  return fits("source") && fits("translation") && selection.source.length + selection.translation.length > 0 ? selection : proposal(gaps);
}

/**
 * A click or tap on an unpaired sentence. Next to the selection it adds the sentence, at an edge it removes it,
 * anywhere else in the same gap that side starts again from it. In another gap the selection moves there: that
 * sentence, and the first unpaired sentence of the other text in that gap.
 */
export function toggleUnit(selection: Selection | null, gaps: readonly Gap[], side: Side, gapIndex: number, position: number): Selection {
  const gap = gaps.find(candidate => candidate.index === gapIndex);
  if (!selection || selection.gap !== gapIndex || !gap) {
    const other: Side = side === "source" ? "translation" : "source";
    const rest = gap ? firstOf(gap, other) : [];
    return side === "source" ? { gap: gapIndex, source: [position], translation: rest } : { gap: gapIndex, source: rest, translation: [position] };
  }
  const selected = selection[side];
  let next: number[];
  if (!selected.length) next = [position];
  else {
    const first = selected[0], last = selected[selected.length - 1];
    if (position === first - 1) next = [position, ...selected];
    else if (position === last + 1) next = [...selected, position];
    else if (position === first) next = selected.slice(1);
    else if (position === last) next = selected.slice(0, -1);
    else next = [position];
  }
  return { ...selection, [side]: next };
}

/** S or T: the next unpaired sentence of that text in the gap joins the selection (or the first one, if none is selected). */
export function extendSide(selection: Selection | null, gaps: readonly Gap[], side: Side): Selection | null {
  const current = currentSelection(selection, gaps);
  const gap = current && gaps.find(candidate => candidate.index === current.gap);
  if (!current || !gap) return current;
  const selected = current[side];
  const next = selected.length ? selected[selected.length - 1] + 1 : 0;
  return next < gap.units[side].length ? { ...current, [side]: [...selected, next] } : current;
}

/** The name of the Pair button: what it will do with the selection. */
export function pairLabel(selection: Selection | null): string {
  if (!selection) return "Pair";
  if (selection.source.length && !selection.translation.length) return "Not in the translation";
  if (!selection.source.length && selection.translation.length) return "Not in the source";
  return `Pair ${selection.source.length}:${selection.translation.length}`;
}

/** Why the selection cannot be paired; null when it can. */
export function pairReason(selection: Selection | null): string | null {
  return !selection || selection.source.length + selection.translation.length === 0 ? "Select a sentence of either text first." : null;
}

/**
 * The pairs with the selection paired, by hand and unchecked, in its place in the order. A side without sentences
 * (1:0 or 0:1) takes an empty passage at the start of the gap when the other side's selection starts the gap, else at
 * its end, so the sentences left unpaired stay on the side of the pair where they stand. Null when it cannot be paired.
 */
export function pairSelection(pairs: readonly SegmentPair[], gaps: readonly Gap[], selection: Selection | null, source: string, target: string): SegmentPair[] | null {
  const gap = selection && gaps.find(candidate => candidate.index === selection.gap);
  if (!selection || !gap || pairReason(selection)) return null;
  const span = (side: Side, other: Side): Span => {
    const selected = selection[side], units = gap.units[side];
    if (selected.length) return { start: units[selected[0]].start, end: units[selected[selected.length - 1]].end };
    const at = selection[other][0] === 0 ? gap[side].start : gap[side].end;
    return { start: at, end: at };
  };
  const pair: SegmentPair = { source: span("source", "translation"), translation: span("translation", "source"), origin: "manual" };
  const next = [...pairs.slice(0, gap.index), pair, ...pairs.slice(gap.index)];
  return pairsFit(next, source, target) ? next : null;
}

/**
 * Unpair: the pair is removed, with its check, and its sentences are selected in the gap it leaves, ready to be
 * paired again. Undo is the caller's (it keeps the pairs before).
 */
export function unpair(pairs: readonly SegmentPair[], index: number, source: string, target: string, options: AlignOptions = {}): { pairs: SegmentPair[]; selection: Selection | null } {
  const removed = pairs[index];
  if (!removed) return { pairs: [...pairs], selection: null };
  const next = [...pairs.slice(0, index), ...pairs.slice(index + 1)];
  const gaps = unpairedGaps(next, source, target, options);
  const gap = gaps.find(candidate => candidate.index === index);
  if (!gap) return { pairs: next, selection: proposal(gaps) };
  const within = (side: Side) => gap.units[side].flatMap((unit, i) => unit.start < removed[side].end && removed[side].start < unit.end ? [i] : []);
  return { pairs: next, selection: currentSelection({ gap: index, source: within("source"), translation: within("translation") }, gaps) };
}

/** How many sentences of each text are not paired yet. */
export function unpairedCount(gaps: readonly Gap[]): Record<Side, number> {
  return { source: gaps.reduce((sum, gap) => sum + gap.units.source.length, 0), translation: gaps.reduce((sum, gap) => sum + gap.units.translation.length, 0) };
}
