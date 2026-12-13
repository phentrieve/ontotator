import { useState } from 'react';
import type { AnnotationSnapshot, AnnotationVersion } from '../api/client';
import { chipText, quoteOf, sortByLabel } from '../editor/modifiers';
import { AxisValue, Button } from '../ui';

const FIRST = 20;

/** Terms whose labels the layer needs: each finding's term and its modifiers' terms. */
export const layerTerms = (annotations: readonly AnnotationSnapshot[]): { layer_id: string; term_id: string }[] =>
  annotations.flatMap(({ annotation }) => [annotation.term_id, ...(annotation.modifiers ?? []).map(modifier => modifier.term_id)]
    .map(term_id => ({ layer_id: annotation.layer_id, term_id })));

function firstEvidence(snapshot: AnnotationSnapshot, evidence: AnnotationVersion['evidence'], index: number, text: string): {
  evidenceId: string; quote: string | null;
} | null {
  const pool = [...snapshot.evidence, ...evidence];
  let fallback: { evidenceId: string; quote: string | null } | null = null;
  for (const [refIndex, ref] of (snapshot.annotation.evidence_refs ?? []).entries()) {
    const ev = pool.find(value => value.mention.evidence_id === ref.evidence_id && value.version === ref.version);
    if (!ev) continue;
    const item = { evidenceId: `${index}:${refIndex}`, quote: text && ev.mention.segments.length ? quoteOf(text, ev.mention.segments) : null };
    if (ev.mention.segments.length) return item;
    if (!fallback) fallback = item;
  }
  return fallback;
}

/**
 * Read-only findings of the shown layer with the fixed axis colours (spec §4), each with its quoted evidence,
 * modifiers (the editor's chip text), note and "No text span" (R-4); key it by layer to reset "more".
 */
export function LayerFindings({ label, annotations, evidence = [], labelFor, text, selectedEvidenceId, onSelect }: {
  label: string; annotations: readonly AnnotationSnapshot[];
  evidence?: AnnotationVersion['evidence'];
  labelFor: (layerId: string | undefined, termId: string) => string | null;
  /** The shown text: the quotes of findings and linked modifiers. */
  text: string;
  selectedEvidenceId?: string | null;
  onSelect?: (evidenceId: string) => void;
}): JSX.Element {
  const [all, setAll] = useState(false);
  const shown = all ? annotations : annotations.slice(0, FIRST);
  return <section className="layer-findings density-compact" aria-label="Findings" tabIndex={0}>
    <h2>{label}</h2>
    {annotations.length === 0 ? <p>No findings.</p> : <ul>
      {shown.map((snapshot, index) => {
        const { annotation, version } = snapshot;
        const term = labelFor(annotation.layer_id, annotation.term_id);
        const termText = term ? `${term} (${annotation.term_id})` : annotation.term_id;
        const modifierLabel = (id: string) => labelFor(annotation.layer_id, id) ?? id;
        // Issue 525: a modifier names its term ID, as the editor's rows do ("Severe · HP:0012828").
        const modifierName = (id: string) => { const label = labelFor(annotation.layer_id, id); return label ? `${label} · ${id}` : id; };
        const modifiers = sortByLabel(annotation.modifiers ?? [], id => ({ label: modifierLabel(id), role: 'modifier', exclusiveClass: null }));
        const match = firstEvidence(snapshot, evidence, index, text);
        const selected = !!match && !!selectedEvidenceId && selectedEvidenceId.startsWith(`${index}:`);
        return <li key={JSON.stringify([annotation.annotation_id, version])} className={selected ? 'layer-finding--selected' : undefined}>
          {match && onSelect
            ? <button type="button" className="layer-finding-trigger" aria-pressed={selected} onClick={() => onSelect(match.evidenceId)}>
              <span className="layer-finding-term">{termText}</span>
              {match.quote && <span className="layer-finding-quote">{`“${match.quote}”`}</span>}
            </button>
            : <>
              <span className="layer-finding-term">{termText}</span>
              {match?.quote && <span className="layer-finding-quote">{`“${match.quote}”`}</span>}
            </>}
          {Object.entries(annotation.axes_values ?? {}).map(([axis, value]) => value != null && <AxisValue key={axis} value={value} />)}
          {modifiers.length > 0 && <span className="layer-finding-line">{`Modifiers: ${modifiers.map(modifier =>
            chipText(modifierName(modifier.term_id), modifier.segments?.length ? quoteOf(text, modifier.segments) : null, 'modifier')).join(', ')}`}</span>}
          {!annotation.evidence_refs?.length && <span className="layer-finding-line">No text span</span>}
          {annotation.note && <span className="layer-finding-line">{`Note: ${annotation.note}`}</span>}
        </li>;
      })}
    </ul>}
    {!all && annotations.length > FIRST && <Button variant="quiet" size="sm" onClick={() => setAll(true)}>{annotations.length - FIRST} more…</Button>}
  </section>;
}
