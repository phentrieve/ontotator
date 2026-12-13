import { StrictMode, useState } from "react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CodeOnceDialog, handoverText, validityText, type CodeOnceDialogProps } from "../src/admin/CodeOnceDialog";
import { formatTime } from "../src/app/submissionLabels";

const props = { open: true, kind: "setup" as const, code: "single-use-code-123", expires_at: "2026-10-16T12:30:00Z" };
const acknowledgement = "I have handed over or stored the code";
// The Dialog also renders a header "Close" icon button; these tests target the footer button.
const footerClose = () => within(screen.getByRole("dialog").querySelector(".modal-actions") as HTMLElement).getByRole("button", { name: "Close" });
const headerClose = () => screen.getByRole("dialog").querySelector<HTMLButtonElement>("[data-dialog-close]")!;
const deferred = () => {
  let resolve!: () => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<void>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
};

function clipboard(writeText: ReturnType<typeof vi.fn> | undefined) {
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: writeText ? { writeText } : undefined });
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); clipboard(undefined); });

describe("one-time code dialog", () => {
  it.each(["setup", "reset"] as const)("shows the %s code, exact warning and local expiry", kind => {
    render(<CodeOnceDialog {...props} kind={kind} username="frank" onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog", { name: kind === "setup" ? "Setup code for frank" : "Reset code for frank" });
    expect(within(dialog).getByText(props.code)).toBeDefined();
    expect(within(dialog).getByText("This code is shown only once. Hand it over in person or by a secure channel.")).toBeDefined();
    expect(dialog.querySelector("time")?.dateTime).toBe(props.expires_at);
    expect(dialog.querySelector("time")?.textContent).toBe(formatTime(props.expires_at));
  });

  it("gates Close, Escape and the backdrop until acknowledged", async () => {
    const close = vi.fn();
    const user = userEvent.setup();
    render(<CodeOnceDialog {...props} onClose={close} />);
    const button = footerClose() as HTMLButtonElement;
    expect(button.getAttribute("aria-disabled")).toBe("true");
    await user.click(button);
    await user.click(headerClose());
    await user.keyboard("{Escape}");
    fireEvent.click(screen.getByRole("dialog").parentElement!);
    expect(close).not.toHaveBeenCalled();
    await user.click(screen.getByRole("checkbox", { name: acknowledgement }));
    expect(button.getAttribute("aria-disabled")).toBeNull();
    await user.keyboard("{Escape}");
    expect(close).toHaveBeenCalledOnce();
    await user.click(button);
    expect(close).toHaveBeenCalledTimes(2);
    fireEvent.click(screen.getByRole("dialog").parentElement!);
    expect(close).toHaveBeenCalledTimes(3);
  });

  it("removes permission to dismiss if the acknowledgement is unchecked again", async () => {
    const close = vi.fn();
    const user = userEvent.setup();
    render(<CodeOnceDialog {...props} onClose={close} />);
    const checkbox = screen.getByRole("checkbox", { name: acknowledgement });
    await user.click(checkbox);
    await user.click(checkbox);
    await user.keyboard("{Escape}");
    expect(close).not.toHaveBeenCalled();
    expect(footerClose().getAttribute("aria-disabled")).toBe("true");
  });

  it("sends the exact code to the clipboard and confirms only after resolution", async () => {
    const pending = deferred();
    const writeText = vi.fn().mockReturnValue(pending.promise);
    clipboard(writeText);
    render(<CodeOnceDialog {...props} onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(writeText).toHaveBeenCalledWith(props.code);
    const button = screen.getByRole("button", { name: "Copy" }) as HTMLButtonElement;
    expect(button.getAttribute("aria-disabled")).toBe("true");
    expect(button.getAttribute("aria-busy")).toBe("true");
    expect(screen.queryByRole("button", { name: "Copied" })).toBeNull();
    await act(async () => { pending.resolve(); });
    expect(screen.getByRole("button", { name: "Copied" })).toBeDefined();
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    expect(footerClose().getAttribute("aria-disabled")).toBe("true");
  });

  it("keeps the code with a useful message when clipboard copying fails, and permits retry", async () => {
    const writeText = vi.fn().mockRejectedValueOnce(new Error("permission denied")).mockResolvedValueOnce(undefined);
    clipboard(writeText);
    render(<CodeOnceDialog {...props} onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect((await screen.findByRole("alert")).textContent).toContain("copy the code manually");
    expect(screen.getByText(props.code)).toBeDefined();
    expect(screen.queryByRole("button", { name: "Copied" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await screen.findByRole("button", { name: "Copied" });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps the code when the clipboard API is unavailable", async () => {
    clipboard(undefined);
    render(<CodeOnceDialog {...props} onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect((await screen.findByRole("alert")).textContent).toContain("copy the code manually");
    expect(screen.getByText(props.code)).toBeDefined();
  });

  it("resets acknowledgement and pending clipboard state for a new code and ignores an old copy result", async () => {
    const pending = deferred();
    clipboard(vi.fn().mockReturnValue(pending.promise));
    const close = vi.fn();
    const view = render(<CodeOnceDialog {...props} onClose={close} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    view.rerender(<CodeOnceDialog {...props} kind="reset" code="replacement-code" onClose={close} />);
    expect(screen.queryByText(props.code)).toBeNull();
    expect(screen.getByText("replacement-code")).toBeDefined();
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    expect(footerClose().getAttribute("aria-disabled")).toBe("true");
    await act(async () => { pending.resolve(); });
    expect(screen.getByRole("button", { name: "Copy" }).getAttribute("aria-busy")).not.toBe("true");
    expect(screen.queryByRole("button", { name: "Copied" })).toBeNull();
  });

  it("clears copied/error and acknowledgement state when the same code is reopened", async () => {
    clipboard(vi.fn().mockResolvedValue(undefined));
    const close = vi.fn();
    const view = render(<CodeOnceDialog {...props} onClose={close} />);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await screen.findByRole("button", { name: "Copied" });
    view.rerender(<CodeOnceDialog {...props} open={false} onClose={close} />);
    expect(screen.queryByText(props.code)).toBeNull();
    view.rerender(<CodeOnceDialog {...props} onClose={close} />);
    expect((screen.getByRole("checkbox") as HTMLInputElement).checked).toBe(false);
    expect(screen.getByRole("button", { name: "Copy" })).toBeDefined();
    clipboard(vi.fn().mockRejectedValue(new Error("no clipboard")));
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await screen.findByRole("alert");
    view.rerender(<CodeOnceDialog {...props} open={false} onClose={close} />);
    view.rerender(<CodeOnceDialog {...props} onClose={close} />);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps focus and the tab trap through acknowledgement changes, then restores the opener on close", async () => {
    function Example() {
      const [open, setOpen] = useState(false);
      return <><button onClick={() => setOpen(true)}>Issue code</button><CodeOnceDialog {...props} open={open} onClose={() => setOpen(false)} /></>;
    }
    const user = userEvent.setup();
    render(<StrictMode><Example /></StrictMode>);
    const opener = screen.getByRole("button", { name: "Issue code" });
    await user.click(opener);
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Copy" }));
    await user.tab();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Copy hand-over text" }));
    await user.tab(); // the hand-over text disclosure
    await user.tab();
    const checkbox = screen.getByRole("checkbox");
    expect(document.activeElement).toBe(checkbox);
    await user.keyboard(" ");
    expect(document.activeElement).toBe(checkbox);
    await user.tab();
    expect(document.activeElement).toBe(footerClose());
    // The trap wraps to the header close button, which is first in tab order.
    await user.tab();
    expect(document.activeElement).toBe(headerClose());
    await user.tab();
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Copy" }));
    await user.tab({ shift: true });
    expect(document.activeElement).toBe(headerClose());
    await user.tab({ shift: true });
    expect(document.activeElement).toBe(footerClose());
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByText(props.code)).toBeNull();
    expect(document.activeElement).toBe(opener);
  });

  it("copies a hand-over text with the login address, steps, username, code and expiry", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    clipboard(writeText);
    render(<CodeOnceDialog {...props} username="carol" onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy hand-over text" }));
    await screen.findByRole("button", { name: "Hand-over text copied" });
    const text = writeText.mock.calls[0][0] as string;
    expect(text).toContain(window.location.origin);
    expect(text).toContain('Choose "I have a setup or reset code"');
    expect(text).toContain("username carol");
    expect(text).toContain(`Code: ${props.code}`);
    expect(text).toContain(formatTime(props.expires_at));
    expect(screen.getByRole("button", { name: "Copy" })).toBeDefined();
  });

  it("states the real expiry of the server response instead of a fixed lifetime", () => {
    vi.spyOn(Date, "now").mockReturnValue(Date.parse("2026-11-16T13:05:00Z"));
    const expires = "2026-11-23T13:05:00Z";
    const view = render(<CodeOnceDialog {...props} expires_at={expires} onClose={vi.fn()} />);
    const line = screen.getByRole("dialog").querySelector("time")!.parentElement!;
    expect(line.textContent).toBe(`This code works once and expires in 7 days, on ${formatTime(expires)} (local time).`);
    expect(screen.getByRole("dialog").textContent).not.toContain("24 hours");
    view.unmount();
    render(<CodeOnceDialog {...props} kind="reset" expires_at="2026-11-16T15:05:00Z" onClose={vi.fn()} />);
    expect(screen.getByRole("dialog").querySelector("time")!.parentElement!.textContent).toContain("expires in 2 hours, on ");
  });

  it("words the remaining time in hours below two days and in days from then on", () => {
    const now = Date.parse("2026-11-16T12:00:00Z");
    const after = (hours: number) => validityText(new Date(now + hours * 3_600_000).toISOString(), now);
    expect([0.2, 1, 2, 24, 47].map(after)).toEqual(["1 hour", "1 hour", "2 hours", "24 hours", "47 hours"]);
    expect([48, 72, 168, 720].map(after)).toEqual(["2 days", "3 days", "7 days", "30 days"]);
    expect(handoverText({ ...props, expires_at: new Date(now + 168 * 3_600_000).toISOString() }, "https://x.example/", now)).toContain("valid for about 7 days, until");
  });

  it("states the lifetime in hours", () => {
    const now = Date.parse("2026-10-16T10:30:00Z");
    expect(handoverText({ ...props, kind: "reset" }, "https://x.example/", now)).toContain("valid for about 2 hours");
    expect(handoverText({ ...props, expires_at: "2026-10-16T11:30:00Z" }, "https://x.example/", now)).toContain("about 1 hour,");
  });

  it("removes the code on unmount and safely ignores pending clipboard completion", async () => {
    const pending = deferred();
    clipboard(vi.fn().mockReturnValue(pending.promise));
    const view = render(<CodeOnceDialog {...props} onClose={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    view.unmount();
    await act(async () => { pending.resolve(); });
    expect(screen.queryByText(props.code)).toBeNull();
  });
});

// Generated CodeResponse fields are accepted directly without a parallel DTO.
const compatibleProps: CodeOnceDialogProps = { ...props, onClose: () => {} };
void compatibleProps;
