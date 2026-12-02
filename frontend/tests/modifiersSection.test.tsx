import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ModifiersSection, type ModifiersSectionProps } from "../src/editor/ModifiersSection";
import { SearchManager } from "../src/editor/searchState";
import type { TermInfo } from "../src/editor/modifiers";

const TEXT = "Wiederholt schwere Krampfanfälle, oft.";
const INFO: Record<string, TermInfo> = {
  "HP:0012828": { label: "Severe", role: "modifier", exclusiveClass: "severity" },
  "HP:0012825": { label: "Mild", role: "modifier", exclusiveClass: "severity" },
  "HP:0031796": { label: "Recurrent", role: "modifier", exclusiveClass: null },
  "HP:0040282": { label: "Frequent", role: "cohort", exclusiveClass: null },
};
const key = { project_key: "pkg", document_id: "doc", annotator_id: "a", mode: "independent" as const, scope_id: "s", target_set_id: "t" };
const SEVERE = { term_id: "HP:0012828", segments: [{ start: 11, end: 18 }] };

const renderSection = (props: Partial<ModifiersSectionProps> = {}, searchOntology = vi.fn().mockResolvedValue({ search_id: "s1", candidates: [] })) => {
  const all: ModifiersSectionProps = {
    finding: "Seizure", modifiers: [SEVERE], text: TEXT, termInfo: id => INFO[id],
    onAdd: vi.fn().mockResolvedValue(undefined), onLinkSpan: vi.fn(), onRemoveSpan: vi.fn(), onRemove: vi.fn(),
    searchProps: { searchManager: new SearchManager({ searchOntology } as any), annotationId: "a1", workspaceKey: key, layerId: "hpo", debounceMs: 0 },
    ...props,
  };
  render(<ModifiersSection {...all} />);
  return { ...all, searchOntology };
};
const chips = () => [...screen.getByRole("list", { name: "Modifiers of Seizure" }).querySelectorAll("li")];
const menuItems = async (name: string) => {
  fireEvent.click(screen.getByRole("button", { name: `Actions, ${name}` }));
  return (await screen.findAllByRole("menuitem")).map(item => item.textContent);
};

afterEach(cleanup);

describe("ModifiersSection", () => {
  it("has a Modifiers heading in its section and chips in label order", () => {
    renderSection({ modifiers: [SEVERE, { term_id: "HP:0031796" }, { term_id: "HP:0040282", segments: [{ start: 34, end: 37 }] }] });
    const section = document.querySelector("[data-modifiers-section]") as HTMLElement;
    expect(within(section).getByRole("heading", { level: 3, name: "Modifiers" })).toBeDefined();
    expect(chips().map(chip => chip.textContent)).toEqual(["Frequent · HP:0040282 “oft” · Cohort term", "Recurrent · HP:0031796" + "no text span · Link a text span", "Severe · HP:0012828 “schwere”"]);
    expect(chips()[0].querySelector(".mod-cohort")!.textContent).toBe("Cohort term");
  });

  it("an unlinked row offers Link a text span inline (mockup 01 A)", () => {
    const props = renderSection({ modifiers: [SEVERE, { term_id: "HP:0031796" }] });
    fireEvent.click(within(chips()[0]).getByRole("button", { name: "Link a text span" }));
    expect(props.onLinkSpan).toHaveBeenCalledWith("HP:0031796");
    expect(within(chips()[1]).queryByRole("button", { name: "Link a text span" })).toBeNull();
  });

  it("warns about two of one exclusive class", () => {
    renderSection({ modifiers: [SEVERE, { term_id: "HP:0012825" }] });
    expect(screen.getByText("Two severities").className).toContain("mod-warning");
  });

  it("offers span actions by state", async () => {
    renderSection({ modifiers: [SEVERE, { term_id: "HP:0031796" }] });
    expect(await menuItems("Severe")).toEqual(["Change text span…", "Remove text span", "Remove modifier"]);
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    expect(await menuItems("Recurrent")).toEqual(["Link a text span…", "Remove modifier"]);
  });

  it("menu actions call back with the term", async () => {
    const props = renderSection();
    await menuItems("Severe");
    fireEvent.click(screen.getByRole("menuitem", { name: "Remove modifier" }));
    expect(props.onRemove).toHaveBeenCalledWith("HP:0012828");
  });

  it("+ Add modifier… searches modifiers; Enter adds and returns focus with a status", async () => {
    const searchOntology = vi.fn().mockResolvedValue({ search_id: "s1", candidates: [
      { term_id: "HP:0031796", label: "Recurrent", rank: 1, role: "modifier" }] });
    const props = renderSection({}, searchOntology);
    fireEvent.click(screen.getByRole("button", { name: "+ Add modifier…" }));
    const input = screen.getByRole("combobox", { name: "Search modifier" }) as HTMLInputElement;
    expect(document.activeElement).toBe(input);
    expect(input.value).toBe("");
    expect(input.placeholder).toBe("Severity, onset, pattern…");
    fireEvent.change(input, { target: { value: "rec" } });
    await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(1));
    expect(searchOntology.mock.calls[0][0].within).toEqual(["HP:0012823", "HP:0040279"]);
    fireEvent.keyDown(input, { key: "Enter" });
    expect(props.onAdd).toHaveBeenCalledWith("HP:0031796", "Recurrent", "modifier");
    const status = await screen.findByText("Added Recurrent to Seizure. Link a text span?");
    expect(status.closest('[role="status"]')).not.toBeNull();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: "+ Add modifier…" })));
    fireEvent.click(screen.getByRole("button", { name: "Link a text span" }));
    expect(props.onLinkSpan).toHaveBeenCalledWith("HP:0031796");
  });

  it("without a link action the status only names the added modifier", async () => {
    const searchOntology = vi.fn().mockResolvedValue({ search_id: "s1", candidates: [
      { term_id: "HP:0031796", label: "Recurrent", rank: 1, role: "modifier" }] });
    renderSection({ onLinkSpan: undefined }, searchOntology);
    fireEvent.click(screen.getByRole("button", { name: "+ Add modifier…" }));
    const input = screen.getByRole("combobox", { name: "Search modifier" });
    fireEvent.change(input, { target: { value: "rec" } });
    await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(1));
    fireEvent.keyDown(input, { key: "Enter" });
    expect((await screen.findByText("Added Recurrent to Seizure.")).closest('[role="status"]')).not.toBeNull();
    expect(screen.queryByText(/Link a text span/)).toBeNull();
  });

  it("read-only shows the chips without actions", () => {
    renderSection({ readOnly: true });
    expect(chips().map(chip => chip.textContent)).toEqual(["Severe · HP:0012828 “schwere”"]);
    expect(screen.queryByRole("button", { name: /Actions/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "+ Add modifier…" })).toBeNull();
  });

  it("takes another chip wording (consolidation)", () => {
    renderSection({ readOnly: true, chipText: (label, quote) => quote ? `${label} “${quote}”` : label, codeSeparator: " " });
    expect(chips()[0].textContent).toBe("Severe HP:0012828 “schwere”");
  });

  it("names every modifier's term ID after its name, muted; a term without a label shows its ID once (issue 525)", () => {
    renderSection({ readOnly: true, modifiers: [SEVERE, { term_id: "HP:9999999" }] });
    const [unknown, severe] = chips();
    expect(severe.querySelector(".mod-row-label")!.textContent).toBe("Severe");
    expect(severe.querySelector(".mod-row-code")!.textContent).toBe(" · HP:0012828");
    expect(severe.querySelector(".mod-row-label")!.nextElementSibling!.className).toBe("mod-row-code");
    expect(unknown.querySelector(".mod-row-main")!.textContent).toBe("HP:9999999");
    expect(unknown.querySelector(".mod-row-code")).toBeNull();
  });

  it("marks a modifier without a text span also read-only, without the link (issue 693)", () => {
    renderSection({ readOnly: true, modifiers: [SEVERE, { term_id: "HP:9999999" }] });
    const [unknown, severe] = chips();
    expect(unknown.querySelector(".mod-row-nospan")!.textContent).toBe("no text span");
    expect(severe.querySelector(".mod-row-nospan")).toBeNull();
    expect(screen.queryByRole("button", { name: "Link a text span" })).toBeNull();
  });

  it("a modifier inside the finding's span: the row hint and the menu item open the exclusion (issue 535)", async () => {
    const onExcludeFromSpan = vi.fn();
    renderSection({ modifiers: [SEVERE, { term_id: "HP:0031796" }], canExcludeFromSpan: id => id === "HP:0012828", onExcludeFromSpan });
    const [recurrent, severe] = chips();
    expect(severe.querySelector("[data-in-span]")!.textContent).toBe("In span · Exclude");
    expect(recurrent.querySelector("[data-in-span]")).toBeNull();
    fireEvent.click(within(severe).getByRole("button", { name: "Exclude Severe from the span of Seizure" }));
    expect(onExcludeFromSpan).toHaveBeenCalledWith("HP:0012828");
    expect(await menuItems("Severe")).toEqual(["Change text span…", "Remove text span", "Exclude from finding's span", "Remove modifier"]);
    fireEvent.click(screen.getByRole("menuitem", { name: "Exclude from finding's span" }));
    expect(onExcludeFromSpan).toHaveBeenCalledTimes(2);
    expect(await menuItems("Recurrent")).toEqual(["Link a text span…", "Remove modifier"]);
  });

  it("no hint or menu item when the cut is not allowed, the box is open for it, or the section is read-only (issue 535)", async () => {
    renderSection({ canExcludeFromSpan: () => false, onExcludeFromSpan: vi.fn() });
    expect(document.querySelector("[data-in-span]")).toBeNull();
    expect(await menuItems("Severe")).not.toContain("Exclude from finding's span");
    cleanup();
    renderSection({ canExcludeFromSpan: () => true, onExcludeFromSpan: vi.fn(), exclusionTermId: "HP:0012828" });
    expect(document.querySelector("[data-in-span]")).toBeNull();
    expect(await menuItems("Severe")).toContain("Exclude from finding's span");
    cleanup();
    renderSection({ readOnly: true, canExcludeFromSpan: () => true, onExcludeFromSpan: vi.fn() });
    expect(document.querySelector("[data-in-span]")).toBeNull();
  });
});
