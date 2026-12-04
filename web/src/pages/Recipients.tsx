import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, apiBase, authFetch, call } from "../api";
import { useI18n } from "../i18n";
import { Badge, Button, ErrorBox, Field, Modal, Page, useAction } from "../ui";

type Recipient = {
  id: string;
  email: string;
  name: string;
  type: string;
  fields: Record<string, string>;
  status: string;
};

type ImportResult = { created: number; updated: number; rejected: { row: number; reason: string }[] };

const toLines = (fields: Record<string, string>) =>
  Object.entries(fields)
    .map(([k, v]) => `${k}=${v}`)
    .join("\n");

function fromLines(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const at = line.indexOf("=");
    if (at > 0) out[line.slice(0, at).trim()] = line.slice(at + 1).trim();
  }
  return out;
}

function RecipientForm({ initial, onClose }: { initial: Recipient | null; onClose: () => void }) {
  const qc = useQueryClient();
  const { t } = useI18n();
  const [email, setEmail] = useState(initial?.email ?? "");
  const [name, setName] = useState(initial?.name ?? "");
  const [type, setType] = useState<"client" | "prospect">((initial?.type as "client" | "prospect") ?? "prospect");
  const [fields, setFields] = useState(toLines(initial?.fields ?? {}));
  const { error, busy, run } = useAction();

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      const body = { email, name, type, fields: fromLines(fields) };
      if (initial) {
        await call(api.PATCH("/api/v1/recipients/{recipient_id}", { params: { path: { recipient_id: initial.id } }, body }));
      } else {
        await call(api.POST("/api/v1/recipients", { body }));
      }
      await qc.invalidateQueries({ queryKey: ["recipients"] });
      onClose();
    });
  }

  return (
    <Modal title={initial ? t("recipients.edit") : t("recipients.new")} onClose={onClose}>
      <form onSubmit={submit}>
        <Field label={t("col.email")}>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </Field>
        <div className="row">
          <Field label={t("col.name")}>
            <input value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label={t("col.type")}>
            <select value={type} onChange={(e) => setType(e.target.value as "client" | "prospect")}>
              <option value="client">{t("type.client")}</option>
              <option value="prospect">{t("type.prospect")}</option>
            </select>
          </Field>
        </div>
        <Field label={t("recipients.fields")} hint={t("recipients.fieldsHint")}>
          <textarea value={fields} onChange={(e) => setFields(e.target.value)} />
        </Field>
        <ErrorBox error={error} />
        <Button variant="primary" type="submit" disabled={busy}>
          {t("common.save")}
        </Button>
      </form>
    </Modal>
  );
}

function ImportDialog({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const { t } = useI18n();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const { error, busy, run } = useAction();

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    void run(async () => {
      const form = new FormData();
      form.append("file", file);
      const response = await authFetch(`${apiBase}/api/v1/recipients/import`, { method: "POST", body: form });
      const body = await response.json();
      if (!response.ok) throw new Error(body?.error?.message ?? t("import.failed"));
      setResult(body as ImportResult);
      await qc.invalidateQueries({ queryKey: ["recipients"] });
    });
  }

  return (
    <Modal title={t("import.title")} onClose={onClose}>
      <p className="muted">{t("import.help")}</p>
      <form onSubmit={submit}>
        <Field label={t("import.file")}>
          <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </Field>
        <ErrorBox error={error} />
        <Button variant="primary" type="submit" disabled={!file || busy}>
          {t("import.submit")}
        </Button>
      </form>
      {result && (
        <div className="card" role="status" style={{ marginTop: 16 }}>
          <strong>
            {t("import.summary", {
              created: result.created,
              updated: result.updated,
              rejected: result.rejected.length,
            })}
          </strong>
          {result.rejected.length > 0 && (
            <table>
              <thead>
                <tr>
                  <th>{t("import.row")}</th>
                  <th>{t("col.reason")}</th>
                </tr>
              </thead>
              <tbody>
                {result.rejected.map((r) => (
                  <tr key={r.row}>
                    <td>{r.row}</td>
                    <td>{r.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </Modal>
  );
}

export function Recipients() {
  const qc = useQueryClient();
  const { t } = useI18n();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [editing, setEditing] = useState<Recipient | null | "new">(null);
  const [importing, setImporting] = useState(false);

  const list = useQuery({
    queryKey: ["recipients", q, type, status],
    queryFn: () =>
      call(
        api.GET("/api/v1/recipients", {
          params: { query: { q: q || undefined, type: type || undefined, status: status || undefined, limit: 200 } },
        }),
      ),
  });
  const remove = useMutation({
    mutationFn: (id: string) => call(api.DELETE("/api/v1/recipients/{recipient_id}", { params: { path: { recipient_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["recipients"] }),
  });

  return (
    <Page
      title={t("nav.recipients")}
      actions={
        <>
          <Button onClick={() => setImporting(true)}>{t("recipients.import")}</Button>
          <Button variant="primary" onClick={() => setEditing("new")}>
            {t("recipients.new")}
          </Button>
        </>
      }
    >
      <div className="actions" style={{ marginBottom: 12 }}>
        <input placeholder={t("recipients.search")} value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 260 }} />
        <select value={type} onChange={(e) => setType(e.target.value)} style={{ maxWidth: 160 }} aria-label={t("filter.type")}>
          <option value="">{t("filter.allTypes")}</option>
          <option value="client">{t("type.clients")}</option>
          <option value="prospect">{t("type.prospects")}</option>
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ maxWidth: 180 }} aria-label={t("filter.status")}>
          <option value="">{t("filter.allStatuses")}</option>
          <option value="active">{t("status.active")}</option>
          <option value="unsubscribed">{t("status.unsubscribed")}</option>
          <option value="bounced">{t("status.bounced")}</option>
        </select>
      </div>
      <ErrorBox error={list.error ?? remove.error} />
      <table>
        <thead>
          <tr>
            <th>{t("col.email")}</th>
            <th>{t("col.name")}</th>
            <th>{t("col.type")}</th>
            <th>{t("col.status")}</th>
            <th>{t("col.fields")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {list.data?.items.map((r) => (
            <tr key={r.id}>
              <td>{r.email}</td>
              <td>{r.name}</td>
              <td>{t(r.type === "client" ? "type.client" : "type.prospect")}</td>
              <td>
                <Badge value={r.status} />
              </td>
              <td className="muted">{toLines(r.fields as Record<string, string>).replace(/\n/g, " · ")}</td>
              <td>
                <Button onClick={() => setEditing(r as Recipient)}>{t("common.edit")}</Button>{" "}
                <Button
                  variant="danger"
                  onClick={() => {
                    if (window.confirm(t("recipients.confirmDelete", { email: r.email }))) remove.mutate(r.id);
                  }}
                >
                  {t("common.delete")}
                </Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {list.data && <p className="muted">{t("recipients.count", { count: list.data.total })}</p>}
      {editing && <RecipientForm initial={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
      {importing && <ImportDialog onClose={() => setImporting(false)} />}
    </Page>
  );
}
