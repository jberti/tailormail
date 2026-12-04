import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, call } from "../api";
import { useI18n } from "../i18n";
import { Badge, Button, ErrorBox, Field, Page, useAction, week as weekLabel } from "../ui";

/** ISO 8601 year and week of a date. */
export function isoWeek(date: Date): { year: number; week: number } {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const day = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return { year: d.getUTCFullYear(), week: Math.ceil(((d.getTime() - yearStart.getTime()) / 86400000 + 1) / 7) };
}

const toLines = (values: Record<string, string>) =>
  Object.entries(values)
    .map(([k, v]) => `${k}=${v.replace(/\n/g, "\\n")}`)
    .join("\n");

function fromLines(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const at = line.indexOf("=");
    if (at > 0) out[line.slice(0, at).trim()] = line.slice(at + 1).replace(/\\n/g, "\n").trim();
  }
  return out;
}

export function Content() {
  const qc = useQueryClient();
  const { t } = useI18n();
  const now = isoWeek(new Date());
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => call(api.GET("/api/v1/campaigns")) });
  const [campaignId, setCampaignId] = useState("");
  const selected = campaignId || campaigns.data?.[0]?.id || "";
  const [year, setYear] = useState(now.year);
  const [week, setWeek] = useState(now.week);
  const [text, setText] = useState("");
  const [saved, setSaved] = useState(false);
  const { error, busy, run } = useAction();

  const weeks = useQuery({
    queryKey: ["content", selected],
    enabled: Boolean(selected),
    queryFn: () => call(api.GET("/api/v1/campaigns/{campaign_id}/content", { params: { path: { campaign_id: selected } } })),
  });
  const campaign = campaigns.data?.find((c) => c.id === selected);
  const existing = weeks.data?.find((w) => w.iso_year === year && w.iso_week === week);
  const isPast = year < now.year || (year === now.year && week < now.week);

  function load(y: number, w: number, values: Record<string, string>) {
    setYear(y);
    setWeek(w);
    setText(toLines(values));
    setSaved(false);
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      await call(
        api.PUT("/api/v1/campaigns/{campaign_id}/content/{iso_year}/{iso_week}", {
          params: { path: { campaign_id: selected, iso_year: year, iso_week: week } },
          body: { values: fromLines(text) },
        }),
      );
      await qc.invalidateQueries({ queryKey: ["content", selected] });
      setSaved(true);
    });
  }

  return (
    <Page title={t("nav.content")}>
      <ErrorBox error={campaigns.error ?? weeks.error} />
      <Field label={t("col.campaign")}>
        <select value={selected} onChange={(e) => setCampaignId(e.target.value)} style={{ maxWidth: 320 }}>
          {campaigns.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
      </Field>
      {campaign && (
        <p className="muted">
          {campaign.reuse_last_content
            ? t("content.reuseOn")
            : t("content.reuseOff")}
        </p>
      )}
      <div className="row">
        <div>
          <h2>{t("content.weeks")}</h2>
          <table>
            <thead>
              <tr>
                <th>{t("col.week")}</th>
                <th>{t("content.values")}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {weeks.data?.map((w) => (
                <tr key={`${w.iso_year}-${w.iso_week}`}>
                  <td>
                    {weekLabel(w.iso_year, w.iso_week)} {w.locked && <Badge value="frozen" />}
                  </td>
                  <td className="muted">{Object.keys(w.values).join(", ")}</td>
                  <td>
                    <Button onClick={() => load(w.iso_year, w.iso_week, w.values as Record<string, string>)}>
                      {w.locked ? t("common.view") : t("common.edit")}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <form className="card" onSubmit={submit}>
          <h2>{weekLabel(year, week)}</h2>
          <div className="row">
            <Field label={t("content.isoYear")}>
              <input type="number" value={year} onChange={(e) => setYear(Number(e.target.value))} />
            </Field>
            <Field label={t("content.isoWeek")}>
              <input type="number" min={1} max={53} value={week} onChange={(e) => setWeek(Number(e.target.value))} />
            </Field>
          </div>
          <Field label={t("content.content")} hint={t("content.contentHint")}>
            <textarea value={text} onChange={(e) => setText(e.target.value)} style={{ minHeight: 200 }} />
          </Field>
          {existing?.locked && <p className="notice">{t("content.frozen")}</p>}
          {isPast && <p className="notice">{t("content.past")}</p>}
          <ErrorBox error={error} />
          {saved && <p className="notice">{t("common.saved")}</p>}
          <Button variant="primary" type="submit" disabled={busy || !selected || Boolean(existing?.locked) || isPast}>
            {t("content.save")}
          </Button>
        </form>
      </div>
    </Page>
  );
}
