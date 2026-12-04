import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, call } from "../api";
import { useAuth } from "../auth";
import { useI18n, type Key } from "../i18n";
import { Badge, Button, ErrorBox, Field, Modal, Page, useAction } from "../ui";

type Campaign = {
  id: string;
  name: string;
  template_id: string;
  segment_id: string;
  weekday: number;
  send_time: string;
  timezone: string;
  status: string;
  reuse_last_content: boolean;
  approval_mode: string;
  agent_role_name: string;
  agent_instructions: string;
  agent_tone: string;
  agent_language: string;
  agent_max_body_chars: number;
  services_profile: string;
  cta_text: string;
  cta_url: string | null;
};

export const WEEKDAYS: Key[] = ["day.0", "day.1", "day.2", "day.3", "day.4", "day.5", "day.6"];

function CampaignForm({ initial, onClose }: { initial: Campaign | null; onClose: () => void }) {
  const { isAdmin } = useAuth();
  const { t, lang } = useI18n();
  const qc = useQueryClient();
  const templates = useQuery({ queryKey: ["templates"], queryFn: () => call(api.GET("/api/v1/templates")) });
  const segments = useQuery({ queryKey: ["segments"], queryFn: () => call(api.GET("/api/v1/segments")) });
  const [f, setF] = useState({
    name: initial?.name ?? "",
    template_id: initial?.template_id ?? "",
    segment_id: initial?.segment_id ?? "",
    weekday: initial?.weekday ?? 0,
    send_time: (initial?.send_time ?? "09:00").slice(0, 5),
    timezone: initial?.timezone ?? "America/Sao_Paulo",
    reuse_last_content: initial?.reuse_last_content ?? false,
    approval_mode: (initial?.approval_mode ?? "review_first") as "review_first" | "auto_send",
    agent_role_name: initial?.agent_role_name ?? t("campaigns.defaultRole"),
    agent_instructions: initial?.agent_instructions ?? "",
    agent_tone: initial?.agent_tone ?? t("campaigns.defaultTone"),
    agent_language: initial?.agent_language ?? (lang === "pt-BR" ? "Brazilian Portuguese" : "English"),
    agent_max_body_chars: initial?.agent_max_body_chars ?? 1500,
    services_profile: initial?.services_profile ?? "",
    cta_text: initial?.cta_text ?? "",
    cta_url: initial?.cta_url ?? "",
  });
  const { error, busy, run } = useAction();
  const set = <K extends keyof typeof f>(key: K, value: (typeof f)[K]) => setF((prev) => ({ ...prev, [key]: value }));

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      const { approval_mode, cta_url, ...rest } = f;
      const body = { ...rest, cta_url: cta_url || null, ...(isAdmin ? { approval_mode } : {}) };
      if (initial) {
        await call(api.PATCH("/api/v1/campaigns/{campaign_id}", { params: { path: { campaign_id: initial.id } }, body }));
      } else {
        await call(api.POST("/api/v1/campaigns", { body }));
      }
      await qc.invalidateQueries({ queryKey: ["campaigns"] });
      onClose();
    });
  }

  return (
    <Modal title={initial ? t("campaigns.edit") : t("campaigns.new")} onClose={onClose}>
      <form onSubmit={submit}>
        <Field label={t("col.name")}>
          <input value={f.name} onChange={(e) => set("name", e.target.value)} required />
        </Field>
        <div className="row">
          <Field label={t("campaigns.template")}>
            <select value={f.template_id} onChange={(e) => set("template_id", e.target.value)} required>
              <option value="">{t("common.choose")}</option>
              {templates.data?.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t("campaigns.segment")}>
            <select value={f.segment_id} onChange={(e) => set("segment_id", e.target.value)} required>
              <option value="">{t("common.choose")}</option>
              {segments.data?.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="row">
          <Field label={t("campaigns.weekday")}>
            <select value={f.weekday} onChange={(e) => set("weekday", Number(e.target.value))}>
              {WEEKDAYS.map((d, i) => (
                <option key={d} value={i}>
                  {t(d)}
                </option>
              ))}
            </select>
          </Field>
          <Field label={t("campaigns.time")}>
            <input type="time" value={f.send_time} onChange={(e) => set("send_time", e.target.value)} required />
          </Field>
        </div>
        <Field label={t("campaigns.timezone")} hint={t("campaigns.timezoneHint")}>
          <input value={f.timezone} onChange={(e) => set("timezone", e.target.value)} required />
        </Field>
        <label>
          <input
            type="checkbox"
            checked={f.reuse_last_content}
            onChange={(e) => set("reuse_last_content", e.target.checked)}
            style={{ width: "auto" }}
          />{" "}
          {t("campaigns.reuse")}
        </label>
        <h3>{t("campaigns.agent")}</h3>
        <div className="row">
          <Field label={t("campaigns.roleName")}>
            <input value={f.agent_role_name} onChange={(e) => set("agent_role_name", e.target.value)} required />
          </Field>
          <Field label={t("campaigns.language")} hint={t("campaigns.languageHint")}>
            <input value={f.agent_language} onChange={(e) => set("agent_language", e.target.value)} required />
          </Field>
        </div>
        <div className="row">
          <Field label={t("campaigns.tone")}>
            <input value={f.agent_tone} onChange={(e) => set("agent_tone", e.target.value)} required />
          </Field>
          <Field label={t("campaigns.maxLength")}>
            <input
              type="number"
              min={200}
              max={10000}
              value={f.agent_max_body_chars}
              onChange={(e) => set("agent_max_body_chars", Number(e.target.value))}
            />
          </Field>
        </div>
        <Field label={t("campaigns.instructions")} hint={t("campaigns.instructionsHint")}>
          <textarea value={f.agent_instructions} onChange={(e) => set("agent_instructions", e.target.value)} />
        </Field>
        <Field label={t("campaigns.services")} hint={t("campaigns.servicesHint")}>
          <textarea value={f.services_profile} onChange={(e) => set("services_profile", e.target.value)} />
        </Field>
        <div className="row">
          <Field label={t("campaigns.ctaText")}>
            <input value={f.cta_text} onChange={(e) => set("cta_text", e.target.value)} placeholder={t("campaigns.ctaPlaceholder")} />
          </Field>
          <Field label={t("campaigns.ctaLink")} hint={t("campaigns.ctaLinkHint")}>
            <input value={f.cta_url} onChange={(e) => set("cta_url", e.target.value)} />
          </Field>
        </div>
        {isAdmin ? (
          <Field label={t("campaigns.approval")}>
            <select value={f.approval_mode} onChange={(e) => set("approval_mode", e.target.value as typeof f.approval_mode)}>
              <option value="review_first">{t("campaigns.reviewFirst")}</option>
              <option value="auto_send">{t("campaigns.autoSend")}</option>
            </select>
          </Field>
        ) : (
          <p className="muted">
            {t("campaigns.approvalReadOnly", {
              mode: f.approval_mode === "auto_send" ? t("campaigns.autoSend") : t("campaigns.reviewFirst"),
            })}
          </p>
        )}
        <ErrorBox error={error} />
        <Button variant="primary" type="submit" disabled={busy}>
          {t("common.save")}
        </Button>
      </form>
    </Modal>
  );
}

function PreviewDialog({ campaign, onClose }: { campaign: Campaign; onClose: () => void }) {
  const { t } = useI18n();
  const recipients = useQuery({
    queryKey: ["recipients", "pick"],
    queryFn: () => call(api.GET("/api/v1/recipients", { params: { query: { limit: 200 } } })),
  });
  const [recipientId, setRecipientId] = useState("");
  const [to, setTo] = useState("");
  const [result, setResult] = useState<{ subject: string; html: string } | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const { error, busy, run } = useAction();

  return (
    <Modal title={t("preview.title", { name: campaign.name })} onClose={onClose}>
      <p className="muted">{t("preview.help")}</p>
      <Field label={t("preview.recipient")}>
        <select value={recipientId} onChange={(e) => setRecipientId(e.target.value)}>
          <option value="">{t("common.choose")}</option>
          {recipients.data?.items.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name || r.email} ({r.email})
            </option>
          ))}
        </select>
      </Field>
      <Button
        variant="primary"
        disabled={!recipientId || busy}
        onClick={() =>
          void run(async () => {
            setSentTo(null);
            setResult(
              await call(
                api.POST("/api/v1/campaigns/{campaign_id}/preview", {
                  params: { path: { campaign_id: campaign.id } },
                  body: { recipient_id: recipientId },
                }),
              ),
            );
          })
        }
      >
        {busy ? t("preview.generating") : t("preview.generate")}
      </Button>
      <ErrorBox error={error} />
      {result && (
        <>
          <h3>{result.subject}</h3>
          <iframe className="preview" title={t("preview.emailPreview")} sandbox="" srcDoc={result.html} />
          <h3>{t("preview.sendTest")}</h3>
          <div className="row">
            <input type="email" placeholder={t("preview.toPlaceholder")} value={to} onChange={(e) => setTo(e.target.value)} />
            <Button
              disabled={!to || busy}
              onClick={() =>
                void run(async () => {
                  const sent = await call(
                    api.POST("/api/v1/campaigns/{campaign_id}/send-test", {
                      params: { path: { campaign_id: campaign.id } },
                      body: { recipient_id: recipientId, to_address: to },
                    }),
                  );
                  setSentTo(sent.sent_to);
                })
              }
            >
              {t("preview.sendTestButton")}
            </Button>
          </div>
          {sentTo && <p className="notice">{t("preview.sent", { to: sentTo })}</p>}
        </>
      )}
    </Modal>
  );
}

export function Campaigns() {
  const { isAdmin } = useAuth();
  const { t } = useI18n();
  const qc = useQueryClient();
  const [editing, setEditing] = useState<Campaign | null | "new">(null);
  const [previewing, setPreviewing] = useState<Campaign | null>(null);
  const list = useQuery({ queryKey: ["campaigns"], queryFn: () => call(api.GET("/api/v1/campaigns")) });
  const toggle = useMutation({
    mutationFn: (c: { id: string; status: string }) =>
      c.status === "active"
        ? call(api.POST("/api/v1/campaigns/{campaign_id}/pause", { params: { path: { campaign_id: c.id } } }))
        : call(api.POST("/api/v1/campaigns/{campaign_id}/resume", { params: { path: { campaign_id: c.id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["campaigns"] }),
  });
  const remove = useMutation({
    mutationFn: (id: string) => call(api.DELETE("/api/v1/campaigns/{campaign_id}", { params: { path: { campaign_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["campaigns"] }),
  });

  return (
    <Page title={t("nav.campaigns")} actions={<Button variant="primary" onClick={() => setEditing("new")}>{t("campaigns.new")}</Button>}>
      <ErrorBox error={list.error ?? toggle.error ?? remove.error} />
      <table>
        <thead>
          <tr>
            <th>{t("col.name")}</th>
            <th>{t("campaigns.schedule")}</th>
            <th>{t("campaigns.approvalShort")}</th>
            <th>{t("col.status")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {list.data?.map((c) => (
            <tr key={c.id}>
              <td>{c.name}</td>
              <td>
                {t(WEEKDAYS[c.weekday] ?? "day.0")} {c.send_time.slice(0, 5)} <span className="muted">{c.timezone}</span>
              </td>
              <td>{c.approval_mode === "auto_send" ? t("campaigns.automatic") : t("campaigns.reviewShort")}</td>
              <td>
                <Badge value={c.status} />
              </td>
              <td className="actions">
                <Button onClick={() => setPreviewing(c as Campaign)}>{t("campaigns.preview")}</Button>
                <Button onClick={() => toggle.mutate({ id: c.id, status: c.status })}>
                  {c.status === "active" ? t("campaigns.pause") : t("campaigns.resume")}
                </Button>
                <Button onClick={() => setEditing(c as Campaign)}>{t("common.edit")}</Button>
                {isAdmin && (
                  <Button
                    variant="danger"
                    onClick={() => {
                      if (window.confirm(t("campaigns.confirmDelete", { name: c.name }))) remove.mutate(c.id);
                    }}
                  >
                    {t("common.delete")}
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && <CampaignForm initial={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {previewing && <PreviewDialog campaign={previewing} onClose={() => setPreviewing(null)} />}
    </Page>
  );
}
