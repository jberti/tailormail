import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { api, call } from "../api";
import { useI18n } from "../i18n";
import { Button, ErrorBox, Field, Page, fmt, useAction } from "../ui";

type Form = {
  smtp_host: string;
  smtp_port: number;
  smtp_username: string;
  smtp_security: "starttls" | "tls" | "none";
  from_name: string;
  from_address: string;
  send_rate_per_minute: number;
  agent_rate_per_minute: number;
  max_agent_calls_per_run: number;
};

function SmtpSettings() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => call(api.GET("/api/v1/settings")) });
  const [form, setForm] = useState<Form | null>(null);
  const [saved, setSaved] = useState(false);
  const { error, busy, run } = useAction();

  useEffect(() => {
    if (settings.data) {
      const { smtp_password_configured: _ignored, ...rest } = settings.data;
      setForm(rest as Form);
    }
  }, [settings.data]);

  if (!form) return <ErrorBox error={settings.error} />;
  const set = <K extends keyof Form>(key: K, value: Form[K]) => {
    setSaved(false);
    setForm({ ...form, [key]: value });
  };

  const current = form;
  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      await call(api.PUT("/api/v1/settings", { body: current }));
      await qc.invalidateQueries({ queryKey: ["settings"] });
      setSaved(true);
    });
  }

  return (
    <form className="card" onSubmit={submit}>
      <h2>{t("settings.smtp")}</h2>
      <div className="row">
        <Field label={t("settings.host")}>
          <input value={form.smtp_host} onChange={(e) => set("smtp_host", e.target.value)} />
        </Field>
        <Field label={t("settings.port")}>
          <input type="number" value={form.smtp_port} onChange={(e) => set("smtp_port", Number(e.target.value))} />
        </Field>
      </div>
      <div className="row">
        <Field label={t("settings.username")}>
          <input value={form.smtp_username} onChange={(e) => set("smtp_username", e.target.value)} />
        </Field>
        <Field label={t("settings.security")}>
          <select value={form.smtp_security} onChange={(e) => set("smtp_security", e.target.value as Form["smtp_security"])}>
            <option value="starttls">STARTTLS</option>
            <option value="tls">{t("settings.tlsImplicit")}</option>
            <option value="none">{t("settings.noTls")}</option>
          </select>
        </Field>
      </div>
      <p className="muted">
        {t("settings.passwordNote")}{" "}
        {settings.data?.smtp_password_configured ? t("settings.passwordSet") : t("settings.passwordNotSet")}
      </p>
      <div className="row">
        <Field label={t("settings.fromName")}>
          <input value={form.from_name} onChange={(e) => set("from_name", e.target.value)} />
        </Field>
        <Field label={t("settings.fromAddress")}>
          <input type="email" value={form.from_address} onChange={(e) => set("from_address", e.target.value)} />
        </Field>
      </div>
      <h2>{t("settings.limits")}</h2>
      <div className="row">
        <Field label={t("settings.emailsPerMinute")}>
          <input type="number" min={1} value={form.send_rate_per_minute} onChange={(e) => set("send_rate_per_minute", Number(e.target.value))} />
        </Field>
        <Field label={t("settings.agentPerMinute")}>
          <input type="number" min={1} value={form.agent_rate_per_minute} onChange={(e) => set("agent_rate_per_minute", Number(e.target.value))} />
        </Field>
      </div>
      <Field label={t("settings.maxCalls")} hint={t("settings.maxCallsHint")}>
        <input type="number" min={1} value={form.max_agent_calls_per_run} onChange={(e) => set("max_agent_calls_per_run", Number(e.target.value))} />
      </Field>
      <ErrorBox error={error} />
      {saved && <p className="notice">{t("settings.saved")}</p>}
      <Button variant="primary" type="submit" disabled={busy}>
        {t("settings.save")}
      </Button>
    </form>
  );
}

function AgentCredentials() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const creds = useQuery({ queryKey: ["agent-credentials"], queryFn: () => call(api.GET("/api/v1/settings/agent-credentials")) });
  const [chosen, setProvider] = useState<string | null>(null);
  const [token, setToken] = useState("");
  const [saved, setSaved] = useState(false);
  const { error, busy, run } = useAction();

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      await call(api.PUT("/api/v1/settings/agent-credentials", { body: { provider: selectedProvider, token } }));
      setToken("");
      setSaved(true);
      await qc.invalidateQueries({ queryKey: ["agent-credentials"] });
    });
  }

  const c = creds.data;
  const selectedProvider = chosen ?? c?.provider ?? "anthropic";
  return (
    <form className="card" onSubmit={submit}>
      <h2>{t("settings.agentToken")}</h2>
      <ErrorBox error={creds.error} />
      {c?.configured ? (
        <p>
          {t("settings.configured", { provider: c.provider ?? "", masked: c.masked ?? "", verified: fmt(c.verified_at) })}
        </p>
      ) : (
        <p className="notice">{t("settings.noToken")}</p>
      )}
      <div className="row">
        <Field label={t("settings.provider")}>
          <select value={selectedProvider} onChange={(e) => setProvider(e.target.value)}>
            {(c?.providers ?? ["anthropic"]).map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </Field>
        <Field label={c?.configured ? t("settings.replaceToken") : t("settings.token")}>
          <input type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} required />
        </Field>
      </div>
      <ErrorBox error={error} />
      {saved && <p className="notice">{t("settings.tokenSaved")}</p>}
      <Button variant="primary" type="submit" disabled={busy || token.length < 8}>
        {busy ? t("settings.verifying") : t("settings.verifySave")}
      </Button>
    </form>
  );
}

export function SettingsPage() {
  const { t } = useI18n();
  return (
    <Page title={t("nav.settings")}>
      <AgentCredentials />
      <SmtpSettings />
    </Page>
  );
}
