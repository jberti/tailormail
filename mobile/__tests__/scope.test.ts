import { readdirSync, readFileSync, statSync } from "fs";
import { join } from "path";

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (name === "node_modules" || name === "__tests__") return [];
    return statSync(full).isDirectory() ? sources(full) : /\.(ts|tsx)$/.test(name) ? [full] : [];
  });
}

describe("web-only functions stay out of the app (R10.6, R10.7)", () => {
  const root = join(__dirname, "..");
  const files = [...sources(join(root, "app")), ...sources(join(root, "src"))];
  const forbidden = [
    "/api/v1/recipients/import",
    "/api/v1/users",
    "/api/v1/settings",
    "/api/v1/audit",
    "agent-credentials",
    "smtp_password",
  ];

  it.each(forbidden)("no source calls %s", (needle) => {
    const offenders = files.filter((f) => readFileSync(f, "utf8").includes(needle));
    expect(offenders).toEqual([]);
  });

  it("scans real files", () => {
    expect(files.length).toBeGreaterThan(10);
  });
});
