import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LanguageSelect, detectLanguage, setLanguage, translate, useI18n } from "./i18n";
import { Badge, fmt } from "./ui";

afterEach(() => {
  act(() => setLanguage("en"));
  localStorage.clear(); // after setLanguage, which saves the choice
  vi.restoreAllMocks();
});

function Sample() {
  const { t } = useI18n();
  return (
    <div>
      <h1>{t("nav.campaigns")}</h1>
      <Badge value="awaiting_approval" />
      <Badge value="some_new_state" />
      <LanguageSelect />
    </div>
  );
}

describe("translate", () => {
  it("fills placeholders and keeps unknown ones", () => {
    expect(translate("en", "import.summary", { created: 2, updated: 1, rejected: 0 })).toBe(
      "2 created, 1 updated, 0 rejected",
    );
    expect(translate("pt-BR", "import.summary", { created: 2, updated: 1, rejected: 0 })).toBe(
      "2 criados, 1 atualizados, 0 rejeitados",
    );
    expect(translate("en", "preview.sent", {})).toBe("Test sent to {to} only.");
  });

  it("keeps template placeholders such as {{ agent.body }} untouched", () => {
    expect(translate("pt-BR", "templates.frameHint")).toContain("{{ agent.body }}");
  });
});

describe("language detection", () => {
  it("uses Portuguese for a Portuguese browser and English otherwise", () => {
    vi.spyOn(navigator, "language", "get").mockReturnValue("pt-BR");
    expect(detectLanguage()).toBe("pt-BR");
    vi.spyOn(navigator, "language", "get").mockReturnValue("pt-PT");
    expect(detectLanguage()).toBe("pt-BR");
    vi.spyOn(navigator, "language", "get").mockReturnValue("es-AR");
    expect(detectLanguage()).toBe("en");
  });

  it("prefers the saved choice over the browser language", () => {
    vi.spyOn(navigator, "language", "get").mockReturnValue("pt-BR");
    localStorage.setItem("tailormail.lang", "en");
    expect(detectLanguage()).toBe("en");
    localStorage.setItem("tailormail.lang", "fr");  // invalid saved value is ignored
    expect(detectLanguage()).toBe("pt-BR");
  });
});

describe("switching the language", () => {
  it("re-renders the screen, translates statuses and remembers the choice", async () => {
    render(<Sample />);
    expect(screen.getByRole("heading")).toHaveTextContent("Campaigns");
    expect(screen.getByText("awaiting approval")).toBeInTheDocument();
    expect(screen.getByText("some new state")).toBeInTheDocument(); // unknown values fall back to readable text

    await userEvent.setup().selectOptions(screen.getByLabelText("Language"), "pt-BR");

    expect(screen.getByRole("heading")).toHaveTextContent("Campanhas");
    expect(screen.getByText("aguardando aprovação")).toBeInTheDocument();
    expect(screen.getByLabelText("Idioma")).toHaveValue("pt-BR");
    expect(localStorage.getItem("tailormail.lang")).toBe("pt-BR");
    expect(document.documentElement.lang).toBe("pt-BR");
  });

  it("formats dates for the selected language", () => {
    const iso = "2026-12-07T15:30:00Z";
    act(() => setLanguage("pt-BR"));
    expect(fmt(iso)).toBe(new Date(iso).toLocaleString("pt-BR"));
    act(() => setLanguage("en"));
    expect(fmt(iso)).toBe(new Date(iso).toLocaleString("en-US"));
  });

  it("offers both languages by their own names", () => {
    render(<LanguageSelect />);
    const options = within(screen.getByLabelText("Language")).getAllByRole("option").map((o) => o.textContent);
    expect(options).toEqual(["Português (Brasil)", "English"]);
  });
});
