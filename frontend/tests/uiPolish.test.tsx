import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TextInput } from "../src/ui/TextInput";
import { NotFound } from "../src/app/NotFound";
import { wholeWordWindow } from "../src/spans/wholeWordWindow";

afterEach(() => { cleanup(); });

describe("UI polish (issues 748, 749, 750)", () => {
  it("toggles password visibility with an accessible Show/Hide button", () => {
    render(<TextInput id="pw" label="Password" type="password" value="secret-passphrase" onChange={() => {}} />);
    const input = screen.getByLabelText("Password") as HTMLInputElement;
    expect(input.type).toBe("password");
    const toggle = screen.getByRole("button", { name: "Show typed value" });
    expect(toggle.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(toggle);
    expect(input.type).toBe("text");
    expect(screen.getByRole("button", { name: "Hide typed value" }).getAttribute("aria-pressed")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Hide typed value" }));
    expect(input.type).toBe("password");
  });

  it("renders NotFound heading with the serif page-title class", () => {
    render(<NotFound onNavigate={vi.fn()} />);
    const heading = screen.getByRole("heading", { level: 1, name: "This page does not exist." });
    expect(heading.classList.contains("not-found-title")).toBe(true);
  });

  it("expands snippet windows to whole word boundaries", () => {
    const chars = Array.from("The patient presented with generalized hypotonia yesterday.");
    // Slice starting mid-word in "patient" and ending mid-word in "yesterday"
    const [start, end] = wholeWordWindow(chars, 6, chars.length - 4);
    expect(chars.slice(start, end).join("")).toBe("patient presented with generalized hypotonia yesterday.");
  });
});
