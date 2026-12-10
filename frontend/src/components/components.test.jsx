import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataTable } from "./DataTable";
import { Modal } from "./Modal";
import { ErrorBoundary } from "./ErrorBoundary";
import { Async, Badge, ProgressBar } from "./ui";
import { TextField } from "./Fields";
import { errorMessage, fieldErrors, formatPercent } from "../utils/format";
import { ApiError } from "../api/client";

const columns = [{ key: "name", header: "Name" }, { key: "reg", header: "Reg. no.", render: (r) => <strong>{r.reg}</strong> }];
const rows = [{ id: 1, name: "Ada", reg: "R-1" }, { id: 2, name: "Ben", reg: "R-2" }];

describe("DataTable", () => {
  it("renders a real table with column headers on wide screens", () => {
    render(<DataTable columns={columns} rows={rows} caption="Students" />);
    const table = screen.getByRole("table", { name: "Students" });
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Name", "Reg. no."]);
    expect(within(table).getAllByRole("row")).toHaveLength(3);
  });

  it("switches to labelled cards on a phone, with no horizontal table", () => {
    window.__setWide(false);
    render(<DataTable columns={columns} rows={rows} caption="Students" />);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0]).getByText("Reg. no.")).toBeInTheDocument();
    expect(within(items[0]).getByText("R-1")).toBeInTheDocument();
  });

  it("shows a loading skeleton, an empty state, and an error with retry", async () => {
    const { rerender } = render(<DataTable columns={columns} rows={[]} loading />);
    expect(screen.getByRole("status", { name: "Loading table" })).toBeInTheDocument();
    rerender(<DataTable columns={columns} rows={[]} emptyTitle="No students yet" emptyText="Add one." />);
    expect(screen.getByText("No students yet")).toBeInTheDocument();
    const retry = vi.fn();
    rerender(<DataTable columns={columns} rows={[]} error={new ApiError({ message: "Server down" })} onRetry={retry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Server down");
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalled();
  });

  it("keeps showing rows while a refresh is in flight and paginates", async () => {
    const onPage = vi.fn();
    render(<DataTable columns={columns} rows={rows} loading pagination={{ count: 60, page: 2, page_size: 25 }} onPage={onPage} />);
    expect(screen.getByText("Ada")).toBeInTheDocument();
    expect(screen.getByText("26–50 of 60")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(onPage).toHaveBeenCalledWith(3);
    await userEvent.click(screen.getByRole("button", { name: "Previous page" }));
    expect(onPage).toHaveBeenCalledWith(1);
  });

  it("renders row actions", async () => {
    const onEdit = vi.fn();
    render(<DataTable columns={columns} rows={rows} actions={(r) => <button type="button" onClick={() => onEdit(r.id)}>Edit {r.name}</button>} />);
    await userEvent.click(screen.getByRole("button", { name: "Edit Ben" }));
    expect(onEdit).toHaveBeenCalledWith(2);
  });
});

describe("Modal", () => {
  it("is an accessible dialog that closes on Escape and returns focus", async () => {
    function Host() {
      const [open, setOpen] = useState(false);
      return (<><button type="button" onClick={() => setOpen(true)}>Open</button>{open && <Modal title="Edit student" onClose={() => setOpen(false)}><input aria-label="Name" /></Modal>}</>);
    }
    render(<Host />);
    const opener = screen.getByRole("button", { name: "Open" });
    await userEvent.click(opener);
    const dialog = screen.getByRole("dialog", { name: "Edit student" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(screen.getByLabelText("Name")).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  it("keeps keyboard focus inside the dialog", async () => {
    render(<Modal title="Trap" onClose={() => {}}><input aria-label="A" /><input aria-label="B" /></Modal>);
    await userEvent.tab(); await userEvent.tab(); await userEvent.tab();
    expect(screen.getByRole("dialog").contains(document.activeElement)).toBe(true);
  });
});

describe("states and helpers", () => {
  it("Async shows loading, then content, and an error only when there is no data", () => {
    const retry = vi.fn();
    const { rerender } = render(<Async state={{ loading: true, data: null, error: null }}>{() => <p>content</p>}</Async>);
    expect(screen.getByRole("status")).toBeInTheDocument();
    rerender(<Async state={{ loading: false, data: [1], error: null }}>{(d) => <p>{d.length} item</p>}</Async>);
    expect(screen.getByText("1 item")).toBeInTheDocument();
    rerender(<Async state={{ loading: false, data: [1], error: new ApiError({ message: "stale refresh failed" }) }}>{() => <p>still here</p>}</Async>);
    expect(screen.getByText("still here")).toBeInTheDocument();
    rerender(<Async state={{ loading: false, data: null, error: new ApiError({ message: "nope" }), reload: retry }}>{() => <p>x</p>}</Async>);
    expect(screen.getByRole("alert")).toHaveTextContent("nope");
    rerender(<Async state={{ loading: false, data: [], error: null }} emptyTitle="Nothing">{() => <p>x</p>}</Async>);
    expect(screen.getByText("Nothing")).toBeInTheDocument();
  });

  it("ErrorBoundary contains a crashing page and offers recovery", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    let crash = true;
    const Bomb = () => { if (crash) throw new Error("boom"); return <p>recovered</p>; };
    render(<ErrorBoundary><Bomb /></ErrorBoundary>);
    expect(screen.getByText("Something went wrong on this page")).toBeInTheDocument();
    crash = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByText("recovered")).toBeInTheDocument();
  });

  it("form fields link labels, hints and errors for assistive technology", () => {
    render(<TextField label="Email" name="email" hint="Work address" error="Enter a valid email." />);
    const input = screen.getByLabelText("Email");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input.getAttribute("aria-describedby")).toBe(screen.getByRole("alert").id);
  });

  it("badges, progress and formatting", () => {
    render(<><Badge value="ABSENT" /><Badge value="PENDING_REVIEW" /><ProgressBar value={40} threshold={75} /></>);
    expect(screen.getByText("Absent")).toHaveClass("bad");
    expect(screen.getByText("Pending review")).toHaveClass("purple");
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "40");
    expect(formatPercent(null)).toBe("—");
    expect(formatPercent(66.666)).toBe("66.7%");
  });

  it("turns API errors into readable messages and field errors", () => {
    const err = new ApiError({ status: 400, message: "x", details: { email: ["Already used."], detail: "General problem." } });
    expect(errorMessage(err)).toContain("email: Already used.");
    expect(errorMessage(err)).toContain("General problem.");
    expect(fieldErrors(err)).toEqual({ email: "Already used." });
    expect(errorMessage(new ApiError({ message: "plain" }))).toBe("plain");
  });
});
