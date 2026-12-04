import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import NetInfo from "@react-native-community/netinfo";
import { router, useLocalSearchParams } from "expo-router";
import { ReactElement } from "react";
import { api } from "../src/api";
import { OfflineBanner } from "../src/online";
import Campaigns from "../app/(tabs)/campaigns";
import MessageReview from "../app/message/[id]";

jest.mock("../src/api", () => ({
  ...jest.requireActual("../src/api"),
  api: { GET: jest.fn(), POST: jest.fn(), PATCH: jest.fn(), PUT: jest.fn(), DELETE: jest.fn() },
}));

const mocked = api as unknown as Record<"GET" | "POST" | "PATCH", jest.Mock>;
const ok = (data: unknown) => Promise.resolve({ data, error: undefined });

async function renderWithClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return await render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const draft = {
  id: "m1", run_id: "run-1", recipient_email: "ana@example.com", status: "draft", subject: "Oportunidade FCL", attempts: 0,
  error: null, sent_at: null, generated_at: null, agent_body_html: "<p>Corpo</p>", body_html: "<p>Full</p>", body_text: "Corpo do e-mail",
};

beforeEach(() => {
  jest.clearAllMocks();
  (NetInfo as unknown as { fetch: jest.Mock }).fetch?.mockResolvedValue?.({ isConnected: true, isInternetReachable: true });
});

async function setNetwork(connected: boolean) {
  const listeners = (NetInfo.addEventListener as jest.Mock).mock.calls.map((c) => c[0] as (s: unknown) => void);
  await act(async () => listeners.forEach((l) => l({ isConnected: connected, isInternetReachable: connected })));
}

describe("draft approval", () => {
  beforeEach(() => {
    (useLocalSearchParams as jest.Mock).mockReturnValue({ id: "m1" });
    mocked.GET.mockImplementation(() => ok(draft));
    mocked.POST.mockImplementation(() => ok({ ...draft, status: "approved" }));
    mocked.PATCH.mockImplementation(() => ok(draft));
  });

  it("approves the draft and goes back", async () => {
    await renderWithClient(<MessageReview />);
    await fireEvent.press(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() =>
      expect(mocked.POST).toHaveBeenCalledWith("/api/v1/messages/{message_id}/approve", { params: { path: { message_id: "m1" } } }),
    );
    await waitFor(() => expect(router.back).toHaveBeenCalled());
  });

  it("saves edits before rejecting", async () => {
    await renderWithClient(<MessageReview />);
    await fireEvent.changeText(await screen.findByLabelText("Subject"), "Novo assunto");
    await fireEvent.press(screen.getByRole("button", { name: "Reject" }));
    await waitFor(() => expect(mocked.PATCH).toHaveBeenCalled());
    expect(mocked.PATCH.mock.calls[0]![1].body.subject).toBe("Novo assunto");
    await waitFor(() =>
      expect(mocked.POST).toHaveBeenCalledWith("/api/v1/messages/{message_id}/reject", { params: { path: { message_id: "m1" } } }),
    );
  });

  it("does not offer decisions for a message that is no longer a draft", async () => {
    mocked.GET.mockImplementation(() => ok({ ...draft, status: "sent" }));
    await renderWithClient(<MessageReview />);
    expect(await screen.findByText(/only drafts can be changed/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
  });
});

describe("offline state", () => {
  const campaign = {
    id: "c1", name: "Weekly", weekday: 0, send_time: "09:00:00", timezone: "UTC", status: "active", approval_mode: "review_first",
  };

  it("shows a banner while offline and hides it when the connection returns", async () => {
    await render(<OfflineBanner />);
    expect(screen.queryByRole("alert")).toBeNull();
    await setNetwork(false);
    expect(await screen.findByText(/You are offline/)).toBeTruthy();
    await setNetwork(true);
    await waitFor(() => expect(screen.queryByText(/You are offline/)).toBeNull());
  });

  it("keeps showing loaded data but disables actions while offline", async () => {
    mocked.GET.mockImplementation(() => ok([campaign]));
    await renderWithClient(<Campaigns />);
    const pause = await screen.findByRole("button", { name: "Pause" });
    expect(pause.props.accessibilityState.disabled).toBe(false);
    await setNetwork(false);
    await waitFor(() => expect(screen.getByRole("button", { name: "Pause" }).props.accessibilityState.disabled).toBe(true));
    expect(screen.getByText("Weekly")).toBeTruthy(); // the last loaded data is still there
    await fireEvent.press(screen.getByRole("button", { name: "Pause" }));
    expect(mocked.POST).not.toHaveBeenCalled(); // nothing is queued for later
    await setNetwork(true);
    await waitFor(() => expect(screen.getByRole("button", { name: "Pause" }).props.accessibilityState.disabled).toBe(false));
  });
});
