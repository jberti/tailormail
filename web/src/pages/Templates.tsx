import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState, type FormEvent } from "react";
import { api, call } from "../api";
import { useAuth } from "../auth";
import { useI18n, type Lang } from "../i18n";
import { Button, ErrorBox, Field, Modal, Page, useAction } from "../ui";

type Template = { id: string; name: string; subject_prefix: string | null; html_frame: string; version: number };

/** Starter frame in the selected language. It is ordinary template text, so it is saved as written. */
export function starterFrame(lang: Lang): string {
  const pt = lang === "pt-BR";
  return `<div style="font-family:Arial,sans-serif;max-width:600px;margin:auto">
  <h2>{{ content.headline | default: "${pt ? "Novidades do frete desta semana" : "This week in freight"}" }}</h2>
  <p>${pt ? "Olá" : "Hello"} {{ recipient.name | default: "${pt ? "cliente" : "there"}" }},</p>
  {{ agent.body }}
  <hr>
  <p style="font-size:12px;color:#666">
    ${pt ? "Você recebe este e-mail por ser cliente ou contato da Acme Logistics." : "You receive this email because you are a client or prospect of Acme Logistics."}
    <a href="{{ unsubscribe_url }}">${pt ? "Cancelar recebimento" : "Unsubscribe"}</a>
  </p>
</div>`;
}

/** A rough preview: placeholders are replaced with sample text. The real email is rendered by the server. */
export function samplePreview(frame: string, bodyPlaceholder: string): string {
  return frame
    .replace(/\{\{\s*agent\.body\s*\}\}/g, `<p><em>[${bodyPlaceholder}]</em></p>`)
    .replace(/\{\{\s*unsubscribe_url\s*\}\}/g, "#")
    .replace(/\{\{\s*([\w.]+)[^}]*\}\}/g, (_m, name: string) => `[${name}]`);
}

function TemplateForm({ initial, onClose }: { initial: Template | null; onClose: () => void }) {
  const qc = useQueryClient();
  const { t, lang } = useI18n();
  const [name, setName] = useState(initial?.name ?? "");
  const [prefix, setPrefix] = useState(initial?.subject_prefix ?? "");
  const [frame, setFrame] = useState(initial?.html_frame ?? starterFrame(lang));
  const [problems, setProblems] = useState<string[]>([]);
  const { error, busy, run } = useAction();
  const bodyPlaceholder = t("templates.bodyPlaceholder");
  const preview = useMemo(() => samplePreview(frame, bodyPlaceholder), [frame, bodyPlaceholder]);

  async function check() {
    const result = await call(api.POST("/api/v1/templates/validate", { body: { html_frame: frame } }));
    setProblems(result.errors);
    return result.valid;
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      const body = { name, subject_prefix: prefix || null, html_frame: frame };
      if (initial) {
        await call(api.PATCH("/api/v1/templates/{template_id}", { params: { path: { template_id: initial.id } }, body }));
      } else {
        await call(api.POST("/api/v1/templates", { body }));
      }
      await qc.invalidateQueries({ queryKey: ["templates"] });
      onClose();
    });
  }

  return (
    <Modal title={initial ? t("templates.edit") : t("templates.new")} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="row">
          <Field label={t("col.name")}>
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </Field>
          <Field label={t("templates.prefix")} hint={t("templates.prefixHint")}>
            <input value={prefix} onChange={(e) => setPrefix(e.target.value)} />
          </Field>
        </div>
        <Field label={t("templates.frame")} hint={t("templates.frameHint")}>
          <textarea value={frame} onChange={(e) => setFrame(e.target.value)} style={{ minHeight: 220 }} required />
        </Field>
        <strong>{t("templates.preview")}</strong>
        <iframe className="preview" title={t("templates.preview")} sandbox="" srcDoc={preview} />
        {problems.length > 0 && (
          <div className="error" role="alert">
            {problems.map((p) => (
              <div key={p}>{p}</div>
            ))}
          </div>
        )}
        <ErrorBox error={error} />
        <div className="actions" style={{ marginTop: 12 }}>
          <Button type="button" onClick={() => void run(check)}>
            {t("templates.check")}
          </Button>
          <Button variant="primary" type="submit" disabled={busy}>
            {t("common.save")}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export function Templates() {
  const { isAdmin } = useAuth();
  const { t } = useI18n();
  const qc = useQueryClient();
  const [editing, setEditing] = useState<Template | null | "new">(null);
  const list = useQuery({ queryKey: ["templates"], queryFn: () => call(api.GET("/api/v1/templates")) });
  const remove = useMutation({
    mutationFn: (id: string) => call(api.DELETE("/api/v1/templates/{template_id}", { params: { path: { template_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["templates"] }),
  });

  return (
    <Page title={t("nav.templates")} actions={<Button variant="primary" onClick={() => setEditing("new")}>{t("templates.new")}</Button>}>
      <ErrorBox error={list.error ?? remove.error} />
      <table>
        <thead>
          <tr>
            <th>{t("col.name")}</th>
            <th>{t("col.version")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {list.data?.map((tpl) => (
            <tr key={tpl.id}>
              <td>{tpl.name}</td>
              <td>{tpl.version}</td>
              <td>
                <Button onClick={() => setEditing(tpl as Template)}>{t("common.edit")}</Button>{" "}
                {isAdmin && (
                  <Button
                    variant="danger"
                    onClick={() => {
                      if (window.confirm(t("templates.confirmDelete", { name: tpl.name }))) remove.mutate(tpl.id);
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
      {editing && <TemplateForm initial={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </Page>
  );
}
