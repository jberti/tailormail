import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { api, call } from "../api";
import { useI18n, type Key } from "../i18n";
import { Badge, Button, ErrorBox, Field, Modal, Page, fmt, useAction, week } from "../ui";

const ACTIVE = new Set(["scheduled", "generating", "sending", "awaiting_approval"]);

function DraftReview({ messageId, onClose, onChanged }: { messageId: string; onClose: () => void; onChanged: () => void }) {
  const { t } = useI18n();
  const path = { params: { path: { message_id: messageId } } };
  const message = useQuery({ queryKey: ["message", messageId], queryFn: () => call(api.GET("/api/v1/messages/{message_id}", path)) });
  const [subject, setSubject] = useState<string | null>(null);
  const [body, setBody] = useState<string | null>(null);
  const { error, busy, run } = useAction();
  const m = message.data;
  const currentSubject = subject ?? m?.subject ?? "";
  const currentBody = body ?? m?.agent_body_html ?? "";
  const dirty = (subject !== null && subject !== m?.subject) || (body !== null && body !== m?.agent_body_html);
  const editable = m?.status === "draft";

  async function save() {
    await call(
      api.PATCH("/api/v1/messages/{message_id}", {
        ...path,
        body: { subject: currentSubject, agent_body_html: currentBody || undefined },
      }),
    );
    setSubject(null);
    setBody(null);
    await message.refetch();
    onChanged();
  }

  async function decide(kind: "approve" | "reject") {
    if (dirty) await save();
    await call(
      kind === "approve"
        ? api.POST("/api/v1/messages/{message_id}/approve", path)
        : api.POST("/api/v1/messages/{message_id}/reject", path),
    );
    onChanged();
    onClose();
  }

  return (
    <Modal title={t("review.title", { email: m?.recipient_email ?? "" })} onClose={onClose}>
      <ErrorBox error={message.error ?? error} />
      {m && (
        <>
          <Field label={t("review.subject")}>
            <input value={currentSubject} onChange={(e) => setSubject(e.target.value)} disabled={!editable} />
          </Field>
          <Field label={t("review.body")}>
            <textarea value={currentBody} onChange={(e) => setBody(e.target.value)} disabled={!editable} />
          </Field>
          <strong>{t("review.final")}</strong>
          <iframe className="preview" title={t("review.final")} sandbox="" srcDoc={m.body_html ?? ""} />
          {m.error && <p className="error">{m.error}</p>}
          {editable ? (
            <div className="actions" style={{ marginTop: 12 }}>
              <Button disabled={!dirty || busy} onClick={() => void run(save)}>
                {t("review.saveChanges")}
              </Button>
              <Button variant="primary" disabled={busy} onClick={() => void run(() => decide("approve"))}>
                {t("review.approve")}
              </Button>
              <Button variant="danger" disabled={busy} onClick={() => void run(() => decide("reject"))}>
                {t("review.reject")}
              </Button>
            </div>
          ) : (
            <p className="muted">{t("review.notDraft", { status: t(`status.${m.status}` as Key) })}</p>
          )}
        </>
      )}
    </Modal>
  );
}

export function RunDetail() {
  const { t } = useI18n();
  const { runId = "" } = useParams();
  const qc = useQueryClient();
  const [filter, setFilter] = useState("");
  const [reviewing, setReviewing] = useState<string | null>(null);
  const { error, busy, run } = useAction();
  const params = { path: { run_id: runId } };

  const runQuery = useQuery({
    queryKey: ["run", runId],
    queryFn: () => call(api.GET("/api/v1/runs/{run_id}", { params })),
    refetchInterval: (q) => (q.state.data && ACTIVE.has(q.state.data.status) ? 10000 : false),
  });
  const messages = useQuery({
    queryKey: ["run", runId, "messages", filter],
    queryFn: () =>
      call(
        api.GET("/api/v1/runs/{run_id}/messages", {
          params: { path: { run_id: runId }, query: { status: filter || undefined, limit: 500 } },
        }),
      ),
    refetchInterval: () => (runQuery.data && ACTIVE.has(runQuery.data.status) ? 10000 : false),
  });

  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["run", runId] });
    void qc.invalidateQueries({ queryKey: ["runs"] });
  };
  const r = runQuery.data;
  const totals = (r?.totals ?? {}) as Record<string, number>;
  const drafts = messages.data?.filter((m) => m.status === "draft").length ?? 0;

  return (
    <Page
      title={r ? `${r.campaign_name ?? t("common.deleted")} · ${week(r.iso_year, r.iso_week)}` : t("run.title")}
      actions={
        r && (
          <>
            <Button
              disabled={busy || r.status !== "awaiting_approval"}
              variant="primary"
              onClick={() =>
                void run(async () => {
                  await call(api.POST("/api/v1/runs/{run_id}/approve-all", { params }));
                  refresh();
                  await messages.refetch();
                })
              }
            >
              {t("run.approveAll")}
            </Button>
            <Button
              disabled={busy || !((totals.failed ?? 0) > 0 || ["failed", "skipped", "missed"].includes(r.status))}
              onClick={() =>
                void run(async () => {
                  await call(api.POST("/api/v1/runs/{run_id}/retry-failed", { params }));
                  refresh();
                  await messages.refetch();
                })
              }
            >
              {t("run.retryFailed")}
            </Button>
          </>
        )
      }
    >
      <ErrorBox error={runQuery.error ?? messages.error ?? error} />
      {r && (
        <div className="card">
          <p>
            <Badge value={r.status} /> {t("run.scheduledFor", { when: fmt(r.scheduled_for), calls: r.agent_calls })}
          </p>
          {r.error && <p className="error">{r.error}</p>}
          <p>
            {t("run.totals", {
              sent: totals.sent ?? 0,
              failed: totals.failed ?? 0,
              bounced: totals.bounced ?? 0,
              skipped: totals.skipped ?? 0,
              rejected: totals.rejected ?? 0,
              total: totals.total ?? 0,
            })}
          </p>
          {r.status === "awaiting_approval" && <p className="notice">{t("run.draftsWaiting", { count: drafts })}</p>}
        </div>
      )}
      <div className="actions" style={{ marginBottom: 12 }}>
        <select value={filter} onChange={(e) => setFilter(e.target.value)} aria-label={t("filter.messageStatus")}>
          <option value="">{t("run.allMessages")}</option>
          {["draft", "approved", "sent", "failed", "bounced", "rejected", "skipped", "pending"].map((s) => (
            <option key={s} value={s}>
              {t(`status.${s}` as Key)}
            </option>
          ))}
        </select>
      </div>
      <table>
        <thead>
          <tr>
            <th>{t("preview.recipient")}</th>
            <th>{t("review.subject")}</th>
            <th>{t("col.status")}</th>
            <th>{t("run.attempts")}</th>
            <th>{t("col.reason")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {messages.data?.map((m) => (
            <tr key={m.id}>
              <td>{m.recipient_email}</td>
              <td>{m.subject}</td>
              <td>
                <Badge value={m.status} />
              </td>
              <td>{m.attempts}</td>
              <td className="muted">{m.error}</td>
              <td>{m.subject && <Button onClick={() => setReviewing(m.id)}>{m.status === "draft" ? t("run.review") : t("common.view")}</Button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {reviewing && <DraftReview messageId={reviewing} onClose={() => setReviewing(null)} onChanged={() => { refresh(); void messages.refetch(); }} />}
    </Page>
  );
}
