/**
 * Pairing by hand (issue 595): Next pair proposes the next unpaired sentence of each text, n:m, 1:0 and 0:1 are
 * contiguous selections, pairs stay in order, Unpair gives the sentences back with Undo, and a manual pair is a
 * segment pair with origin "manual" that Align again keeps.
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../src/api/client";
import { alignTexts, pairsFit, pairState, toggledPair, type SegmentPair } from "../src/translation/alignment";
import { currentSelection, extendSide, pairLabel, pairReason, pairSelection, proposal, toggleUnit, unpair, unpairedGaps, type Selection } from "../src/translation/manualPairing";
import { TranslationReviewScreen } from "../src/translation/TranslationReviewScreen";
import { reviewWorkspace } from "./translationFixtures";

const SOURCE = "The patient was admitted with headaches. She reported nausea and sensitivity to light. Blood pressure was 142/88 mmHg. We diagnosed a migraine.";
const TRANSLATION = "Die Patientin wurde mit Kopfschmerzen aufgenommen. Sie berichtete über Übelkeit. Zudem bestand eine Lichtempfindlichkeit. Der Blutdruck betrug 142/88 mmHg. Wir stellten die Diagnose einer Migräne.";
const options = { sourceLang: "en", targetLang: "de" };
/** Eight source sentences for two translated ones: too different to align, but each text has sentence ends. */
const LONG_SOURCE = `${SOURCE} The pulse was regular. An MRI was normal. She was sent home. A follow-up is planned.`;
const texts = (pairs: readonly SegmentPair[]) => pairs.map(pair => [SOURCE.slice(pair.source.start, pair.source.end), TRANSLATION.slice(pair.translation.start, pair.translation.end)]);
const gapsOf = (pairs: readonly SegmentPair[]) => unpairedGaps(pairs, SOURCE, TRANSLATION, options);
const pairNext = (pairs: SegmentPair[], selection: Selection | null = null) => {
  const gaps = gapsOf(pairs);
  const next = pairSelection(pairs, gaps, currentSelection(selection, gaps), SOURCE, TRANSLATION);
  expect(next).not.toBeNull();
  return next!;
};

afterEach(() => { cleanup(); window.localStorage.clear(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("pairing by hand", () => {
  it("proposes the first unpaired sentence of each text, so 1:1 pairs follow in reading order", () => {
    const gaps = gapsOf([]);
    expect(gaps).toHaveLength(1);
    expect(gaps[0].units.source).toHaveLength(4);
    expect(gaps[0].units.translation).toHaveLength(5);
    expect(proposal(gaps)).toEqual({ gap: 0, source: [0], translation: [0] });
    const one = pairNext([]);
    expect(texts(one)).toEqual([["The patient was admitted with headaches.", "Die Patientin wurde mit Kopfschmerzen aufgenommen."]]);
    expect(one[0].origin).toBe("manual");
    expect(one[0].checked).toBeUndefined();
    expect(currentSelection(null, gapsOf(one))).toEqual({ gap: 1, source: [0], translation: [0] });
  });

  it("S and T add the following sentence (1:2), and the button names what it does", () => {
    let pairs = pairNext([]);
    const gaps = gapsOf(pairs);
    const selection = extendSide(null, gaps, "translation");
    expect(selection).toEqual({ gap: 1, source: [0], translation: [0, 1] });
    expect(pairLabel(selection)).toBe("Pair 1:2");
    pairs = pairNext(pairs, selection);
    expect(texts(pairs)[1]).toEqual(["She reported nausea and sensitivity to light.", "Sie berichtete über Übelkeit. Zudem bestand eine Lichtempfindlichkeit."]);
    expect(pairsFit(pairs, SOURCE, TRANSLATION)).toBe(true);
    // At the end of the gap, S adds nothing more.
    let end = currentSelection(null, gapsOf(pairs));
    for (let i = 0; i < 5; i++) end = extendSide(end, gapsOf(pairs), "source");
    expect(end?.source).toEqual([0, 1]);
  });

  it("taps keep the selection contiguous; with one side empty it is 1:0 or 0:1", () => {
    const gaps = gapsOf([]);
    let selection = proposal(gaps)!;
    selection = toggleUnit(selection, gaps, "translation", 0, 1);
    expect(selection.translation).toEqual([0, 1]);
    selection = toggleUnit(selection, gaps, "translation", 0, 0);
    expect(selection.translation).toEqual([1]);
    selection = toggleUnit(selection, gaps, "translation", 0, 3);
    expect(selection.translation).toEqual([3]);
    selection = toggleUnit(selection, gaps, "translation", 0, 3);
    expect(selection.translation).toEqual([]);
    expect(pairLabel(selection)).toBe("Not in the translation");
    expect(pairLabel({ gap: 0, source: [], translation: [2] })).toBe("Not in the source");
    expect(pairReason({ gap: 0, source: [], translation: [] })).toBe("Select a sentence of either text first.");
    // A source sentence without a translation: the empty translation passage stands at the start of the gap.
    const pairs = pairNext([], selection);
    expect(pairs[0].translation).toEqual({ start: 0, end: 0 });
    expect(texts(pairs)[0]).toEqual(["The patient was admitted with headaches.", ""]);
    expect(currentSelection(null, gapsOf(pairs))).toEqual({ gap: 1, source: [0], translation: [0] });
  });

  it("a pair made between others keeps the order, and a tap in another gap moves the selection there", () => {
    let pairs = pairNext([]);
    pairs = pairNext(pairs, extendSide(null, gapsOf(pairs), "translation"));
    pairs = pairNext(pairs);
    pairs = pairNext(pairs);
    expect(gapsOf(pairs)).toEqual([]);
    // Unpair the second pair: its sentences are selected in the gap it leaves.
    const result = unpair(pairs, 1, SOURCE, TRANSLATION, options);
    expect(result.pairs).toHaveLength(3);
    expect(result.selection).toEqual({ gap: 1, source: [0], translation: [0, 1] });
    const gaps = gapsOf(result.pairs);
    expect(gaps.map(gap => gap.index)).toEqual([1]);
    const repaired = pairNext(result.pairs, toggleUnit(result.selection, gaps, "translation", 1, 1));
    expect(texts(repaired)[1]).toEqual(["She reported nausea and sensitivity to light.", "Sie berichtete über Übelkeit."]);
    expect(pairsFit(repaired, SOURCE, TRANSLATION)).toBe(true);
    expect(currentSelection(null, gapsOf(repaired))).toEqual({ gap: 2, source: [], translation: [0] });
    expect(pairLabel(currentSelection(null, gapsOf(repaired)))).toBe("Not in the source");
  });

  it("Unpair drops the check; Align again keeps manual pairs and fills only the gaps", () => {
    let pairs = pairNext([]);
    pairs = toggledPair(pairs, TRANSLATION, 0);
    expect(pairState(TRANSLATION, pairs[0])).toBe("checked");
    const fresh = alignTexts(SOURCE, TRANSLATION, options, pairs.filter(pair => pair.origin === "manual"));
    expect(fresh[0]).toEqual(pairs[0]);
    expect(pairsFit(fresh, SOURCE, TRANSLATION)).toBe(true);
    expect(gapsOf(fresh)).toEqual([]);
    const { pairs: after } = unpair(pairs, 0, SOURCE, TRANSLATION, options);
    expect(after).toEqual([]);
  });
});

describe("Next pair in the review", () => {
  function setup() {
    const base = reviewWorkspace();
    const translation = "Die Patientin wurde mit Kopfschmerzen aufgenommen und berichtete über Übelkeit und Lichtempfindlichkeit. Der Blutdruck war 142/88 mmHg und es ist eine Migräne.";
    const workspace = reviewWorkspace({ text: translation, draft: { ...base.draft, text: translation }, source: { ...base.source, text: LONG_SOURCE }, segment_pairs: null });
    vi.spyOn(api, "listSourceObligations").mockResolvedValue([]);
    vi.spyOn(api, "listMyTasks").mockResolvedValue([]);
    vi.stubGlobal("matchMedia", vi.fn((query: string) => ({ matches: /min-width/.test(query), media: query, onchange: null,
      addListener: vi.fn(), removeListener: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn(), dispatchEvent: () => true })));
    vi.spyOn(api, "openTranslationReview").mockResolvedValue(workspace);
    vi.spyOn(api, "saveTranslationReviewDraft").mockResolvedValue({ revision: 7 });
    const savePairs = vi.spyOn(api, "saveSegmentPairs").mockImplementation(async (_id, value) => value);
    window.localStorage.setItem("ontotator.translationReview.segmentPairs.v1:alice", "1");
    render(<TranslationReviewScreen assignmentId={17} username="alice" onNavigate={vi.fn()} routeLeaveRef={{ current: null }} leaveGuardRef={{ current: null }} />);
    return { savePairs };
  }
  const settle = () => act(async () => { await new Promise(resolve => setTimeout(resolve, 700)); });

  it("texts the aligner cannot pair offer Pair by hand; Enter, S and T pair, Unpair gives back with Undo, and all of it is saved as manual pairs", async () => {
    const { savePairs } = setup();
    const button = await screen.findByRole("button", { name: "Pair by hand" });
    expect(document.querySelector(".translation-pairs-fallback")?.textContent).toContain("These texts cannot be shown as pairs");
    fireEvent.click(button);
    const composer = screen.getByRole("region", { name: "Next pair" });
    expect(screen.queryByRole("table", { name: "Segment pairs" })).toBeNull();
    const source = within(composer).getByRole("group", { name: "Source (en), not paired" });
    expect(within(source).getAllByRole("button")).toHaveLength(8);
    expect(within(source).getAllByRole("button")[0].getAttribute("aria-pressed")).toBe("true");
    // Next pair has the focus the button had. Pair 1:1, then S adds the next source sentence: twice four to one.
    expect(document.activeElement?.textContent).toContain("Pair 1:1");
    for (let pair = 0; pair < 2; pair++) {
      for (let i = 0; i < 3; i++) fireEvent.keyDown(screen.getByRole("region", { name: "Next pair" }), { key: "s" });
      expect(within(screen.getByRole("region", { name: "Next pair" })).getByRole("button", { name: /Pair 4:1/ })).toBeTruthy();
      fireEvent.keyDown(screen.getByRole("region", { name: "Next pair" }), { key: "Enter" });
    }
    const table = await screen.findByRole("table", { name: "Segment pairs" });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(table.querySelector(".segment-manual")?.getAttribute("title")).toBe("Paired, merged or split by hand");
    expect(screen.queryByRole("region", { name: "Next pair" })).toBeNull();
    await settle();
    const saved = savePairs.mock.calls.at(-1)![1];
    expect(saved.pairs).toEqual([expect.objectContaining({ origin: "manual", source: { start: 0, end: SOURCE.length }, checked: null }), expect.objectContaining({ origin: "manual" })]);
    // Check it, then unpair it: the check goes, the sentences come back selected; Undo restores both.
    fireEvent.click(within(table).getByRole("button", { name: "Pair 1: Not checked" }));
    fireEvent.click(within(table).getByRole("button", { name: "Pair 1: change the pairing" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /Unpair/ }));
    expect(screen.getByText(/Pair 1 unpaired/)).toBeTruthy();
    const back = screen.getByRole("region", { name: "Next pair" });
    expect(within(back).getByRole("button", { name: /Pair 4:1/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(await screen.findByRole("button", { name: "Pair 1: Checked" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Next pair" })).toBeNull();
    await settle();
    expect(savePairs.mock.calls.at(-1)![1].pairs).toEqual([expect.objectContaining({ origin: "manual", checked: expect.stringMatching(/^[0-9a-f]{8}$/) }), expect.objectContaining({ origin: "manual", checked: null })]);
    await waitFor(() => expect(document.querySelector(".translation-pairs-fallback")).toBeNull());
  });

  it.each([["an empty translation", "", "one of the texts is empty"], ["a translation without sentence ends", "Die Patientin hatte Kopfschmerzen und Übelkeit und eine Migräne", "no sentence ends"]])("%s has nothing to pair, so Pair by hand is not offered", async (_name, text, reason) => {
    const base = reviewWorkspace();
    vi.spyOn(api, "listSourceObligations").mockResolvedValue([]);
    vi.spyOn(api, "listMyTasks").mockResolvedValue([]);
    vi.stubGlobal("matchMedia", vi.fn((query: string) => ({ matches: /min-width/.test(query), media: query, onchange: null,
      addListener: vi.fn(), removeListener: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn(), dispatchEvent: () => true })));
    vi.spyOn(api, "openTranslationReview").mockResolvedValue(reviewWorkspace({ text, draft: { ...base.draft, text }, source: { ...base.source, text: SOURCE }, segment_pairs: null }));
    window.localStorage.setItem("ontotator.translationReview.segmentPairs.v1:alice", "1");
    render(<TranslationReviewScreen assignmentId={17} username="alice" onNavigate={vi.fn()} routeLeaveRef={{ current: null }} leaveGuardRef={{ current: null }} />);
    await waitFor(() => expect(document.querySelector(".translation-pairs-fallback")?.textContent).toContain(reason));
    expect(screen.queryByRole("button", { name: "Pair by hand" })).toBeNull();
  });
});
