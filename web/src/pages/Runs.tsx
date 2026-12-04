import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, call } from "../api";
import { useI18n, type Key } from "../i18n";
import { Badge, ErrorBox, Page, fmt, week } from "../ui";

export function Runs() {
  const { t } = useI18n();
  const [status, setStatus] = useState("");
  const list = useQuery({
    queryKey: ["runs", status],
    queryFn: () => call(api.GET("/api/v1/runs", { params: { query: { status: status || undefined, limit: 100 } } })),
  });

  return (
    <Page
      title={t("nav.runs")}
      actions={
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label={t("filter.status")}>
          <option value="">{t("filter.allStatuses")}</option>
          {["awaiting_approval", "sending", "completed", "failed", "skipped", "missed"].map((s) => (
            <option key={s} value={s}>
              {t(`status.${s}` as Key)}
            </option>
          ))}
        </select>
      }
    >
      <ErrorBox error={list.error} />
      <table>
        <thead>
          <tr>
            <th>{t("col.campaign")}</th>
            <th>{t("col.week")}</th>
            <th>{t("col.scheduled")}</th>
            <th>{t("col.status")}</th>
            <th>{t("col.sent")}</th>
            <th>{t("col.failed")}</th>
            <th>{t("col.note")}</th>
          </tr>
        </thead>
        <tbody>
          {list.data?.map((r) => {
            const totals = r.totals as Record<string, number>;
            return (
              <tr key={r.id}>
                <td>
                  <Link to={`/runs/${r.id}`}>{r.campaign_name ?? t("common.deleted")}</Link>
                </td>
                <td>{week(r.iso_year, r.iso_week)}</td>
                <td>{fmt(r.scheduled_for)}</td>
                <td>
                  <Badge value={r.status} />
                </td>
                <td>{totals.sent ?? 0}</td>
                <td>{(totals.failed ?? 0) + (totals.bounced ?? 0)}</td>
                <td className="muted">{r.error}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </Page>
  );
}
