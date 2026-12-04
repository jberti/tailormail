import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  api: { GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() },
  authFetch: vi.fn(),
  auth: { user: null as unknown, isAdmin: false },
}));

vi.mock("./api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./api")>()),
  api: mocks.api,
  authFetch: mocks.authFetch,
}));

vi.mock("./auth", () => ({
  useAuth: () => ({
    user: mocks.auth.user,
    isAdmin: mocks.auth.isAdmin,
    loading: false,
    signOut: vi.fn(),
    reload: vi.fn(),
    signIn: vi.fn(),
  }),
  AuthProvider: ({ children }: { children: unknown }) => children,
}));

import { App } from "./App";
import { setLanguage } from "./i18n";
import { Recipients } from "./pages/Recipients";
import { RunDetail } from "./pages/RunDetail";

function renderWith(ui: React.ReactElement, path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

const ok = (data: unknown) => Promise.resolve({ data, error: undefined });

beforeEach(() => {
  localStorage.clear();
  setLanguage("en");
  vi.clearAllMocks();
  mocks.api.GET.mockImplementation(() => ok([]));
});

describe("role-aware navigation", () => {
  const nav = () => within(screen.getByRole("navigation", { name: "Main" }));

  it("hides admin pages from operators", () => {
    mocks.auth.user = { id: "1", email: "op@example.com", role: "operator", must_change_password: false };
    mocks.auth.isAdmin = false;
    renderWith(<App />);
    expect(nav().getByText("Campaigns")).toBeInTheDocument();
    for (const label of ["Settings", "Users", "Audit log"]) expect(nav().queryByText(label)).not.toBeInTheDocument();
  });

  it("shows admin pages to admins", () => {
    mocks.auth.user = { id: "2", email: "admin@example.com", role: "admin", must_change_password: false };
    mocks.auth.isAdmin = true;
    renderWith(<App />);
    for (const label of ["Settings", "Users", "Audit log"]) expect(nav().getByText(label)).toBeInTheDocument();
  });

  it("does not render an admin page for an operator who types the address", () => {
    mocks.auth.user = { id: "1", email: "op@example.com", role: "operator", must_change_password: false };
    mocks.auth.isAdmin = false;
    renderWith(<App />, "/users");
    expect(screen.queryByRole("heading", { name: "Users" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
  });

  it("switches the whole interface to Portuguese from the sidebar", async () => {
    mocks.auth.user = { id: "2", email: "admin@example.com", role: "admin", must_change_password: false };
    mocks.auth.isAdmin = true;
    renderWith(<App />);
    await userEvent.setup().selectOptions(screen.getByLabelText("Language"), "pt-BR");
    const menu = within(screen.getByRole("navigation", { name: "Principal" }));
    for (const label of ["Painel", "Destinatários", "Campanhas", "Conteúdo semanal", "Configurações", "Auditoria", "Sair"]) {
      expect(menu.getByText(label)).toBeInTheDocument();
    }
    expect(screen.getByRole("heading", { name: "Painel" })).toBeInTheDocument();
    expect(menu.getByText(/administrador/)).toBeInTheDocument();
  });

  it("forces a password change before anything else", () => {
    mocks.auth.user = { id: "3", email: "new@example.com", role: "admin", must_change_password: true };
    renderWith(<App />);
    expect(screen.getByText(/must choose a new password/i)).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
  });
});

describe("run review screen", () => {
  const run = {
    id: "run-1", campaign_id: "c1", campaign_name: "Weekly", iso_year: 2026, iso_week: 50, status: "awaiting_approval",
    trigger: "schedule", scheduled_for: "2026-12-07T09:00:00Z", error: null, agent_calls: 2,
    totals: { sent: 0, failed: 0, bounced: 0, skipped: 0, rejected: 0, total: 2 },
  };
  const summary = (id: string, email: string) => ({
    id, run_id: "run-1", recipient_email: email, status: "draft", subject: `Hello ${email}`, attempts: 0, error: null,
    sent_at: null, generated_at: "2026-12-07T09:01:00Z",
  });
  const detail = { ...summary("m1", "ana@example.com"), agent_body_html: "<p>Body</p>", body_html: "<p>Full</p>", body_text: "Body" };

  function setup() {
    mocks.api.GET.mockImplementation((path: string) => {
      if (path === "/api/v1/runs/{run_id}") return ok(run);
      if (path === "/api/v1/runs/{run_id}/messages") return ok([summary("m1", "ana@example.com"), summary("m2", "bob@example.com")]);
      if (path === "/api/v1/messages/{message_id}") return ok(detail);
      return ok([]);
    });
    mocks.api.POST.mockImplementation(() => ok({ ...detail, status: "approved" }));
    return renderWith(
      <Routes>
        <Route path="/runs/:runId" element={<RunDetail />} />
      </Routes>,
      "/runs/run-1",
    );
  }

  it("shows the totals and the drafts waiting for a decision", async () => {
    setup();
    expect(await screen.findByText(/2 draft\(s\) need a decision/)).toBeInTheDocument();
    expect(screen.getByText("ana@example.com")).toBeInTheDocument();
    expect(screen.getByText("bob@example.com")).toBeInTheDocument();
  });

  it("approves a draft from the review dialog", async () => {
    setup();
    const user = userEvent.setup();
    await user.click((await screen.findAllByRole("button", { name: "Review" }))[0]!);
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("button", { name: "Approve" }));
    await waitFor(() =>
      expect(mocks.api.POST).toHaveBeenCalledWith("/api/v1/messages/{message_id}/approve", {
        params: { path: { message_id: "m1" } },
      }),
    );
  });

  it("rejects a draft from the review dialog", async () => {
    setup();
    const user = userEvent.setup();
    await user.click((await screen.findAllByRole("button", { name: "Review" }))[0]!);
    const dialog = await screen.findByRole("dialog");
    await user.click(await within(dialog).findByRole("button", { name: "Reject" }));
    await waitFor(() =>
      expect(mocks.api.POST).toHaveBeenCalledWith("/api/v1/messages/{message_id}/reject", {
        params: { path: { message_id: "m1" } },
      }),
    );
  });

  it("approves all drafts", async () => {
    setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Approve all drafts" }));
    await waitFor(() =>
      expect(mocks.api.POST).toHaveBeenCalledWith("/api/v1/runs/{run_id}/approve-all", { params: { path: { run_id: "run-1" } } }),
    );
  });
});

describe("CSV import report", () => {
  it("shows created, updated and rejected rows with reasons", async () => {
    mocks.api.GET.mockImplementation(() => ok({ items: [], total: 0 }));
    mocks.authFetch.mockResolvedValue(
      new Response(
        JSON.stringify({
          created: 2,
          updated: 1,
          rejected: [
            { row: 3, reason: "Invalid email address" },
            { row: 4, reason: "Duplicate email in file" },
          ],
        }),
        { status: 200 },
      ),
    );
    renderWith(<Recipients />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Import CSV" }));
    const file = new File(["email\na@example.com\n"], "recipients.csv", { type: "text/csv" });
    await user.upload(screen.getByLabelText("CSV file"), file);
    await user.click(screen.getByRole("button", { name: "Import" }));
    const report = await screen.findByRole("status");
    expect(report).toHaveTextContent("2 created, 1 updated, 2 rejected");
    expect(within(report).getByText("Invalid email address")).toBeInTheDocument();
    expect(within(report).getByText("Duplicate email in file")).toBeInTheDocument();
  });

  it("shows the server error when the file is refused", async () => {
    mocks.api.GET.mockImplementation(() => ok({ items: [], total: 0 }));
    mocks.authFetch.mockResolvedValue(
      new Response(JSON.stringify({ error: { code: 400, message: "The CSV must have an 'email' column" } }), { status: 400 }),
    );
    renderWith(<Recipients />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Import CSV" }));
    await user.upload(screen.getByLabelText("CSV file"), new File(["name\nAna\n"], "bad.csv", { type: "text/csv" }));
    await user.click(screen.getByRole("button", { name: "Import" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("must have an 'email' column");
  });
});
