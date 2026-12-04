import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, call } from "../api";
import { useI18n } from "../i18n";
import { Badge, ErrorBox, Page, fmt, week } from "../ui";

export function Dashboard() {
  const { t } = useI18n();
  const runs = useQuery({
    queryKey: ["runs", "recent"],
    queryFn: () => call(api.GET("/api/v1/runs", { params: { query: { limit: 10 } } })),
  });
  const notes = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => call(api.GET("/api/v1/notifications", { params: { query: { unread: true, limit: 10 } } })),
  });

  return (
    <Page title={t("nav.dashboard")}>
      <ErrorBox error={runs.error ?? notes.error} />
      <div className="card">
        <h2>{t("dashboard.attention")}</h2>
        {notes.data?.length ? (
          <ul>
            {notes.data.map((n) => (
              <li key={n.id}>
                {n.run_id ? <Link to={`/runs/${n.run_id}`}>{n.message}</Link> : n.message}{" "}
                <span className="muted">{fmt(n.created_at)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">{t("dashboard.nothing")}</p>
        )}
      </div>
      <h2>{t("dashboard.recentRuns")}</h2>
      <table>
        <thead>
          <tr>
            <th>{t("col.campaign")}</th>
            <th>{t("col.week")}</th>
            <th>{t("col.status")}</th>
            <th>{t("col.sent")}</th>
            <th>{t("col.failed")}</th>
          </tr>
        </thead>
        <tbody>
          {runs.data?.map((r) => (
            <tr key={r.id}>
              <td>
                <Link to={`/runs/${r.id}`}>{r.campaign_name ?? t("common.deleted")}</Link>
              </td>
              <td>{week(r.iso_year, r.iso_week)}</td>
              <td>
                <Badge value={r.status} />
              </td>
              <td>{String((r.totals as Record<string, number>).sent ?? 0)}</td>
              <td>{String((r.totals as Record<string, number>).failed ?? 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Page>
  );
}
