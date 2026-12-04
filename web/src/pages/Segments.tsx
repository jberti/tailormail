import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, call } from "../api";
import { useAuth } from "../auth";
import { useI18n } from "../i18n";
import { Button, ErrorBox, Field, Modal, Page, useAction } from "../ui";

type Segment = { id: string; name: string; filter: { type?: string | null; fields?: Record<string, string> } };

function SegmentForm({ initial, onClose }: { initial: Segment | null; onClose: () => void }) {
  const qc = useQueryClient();
  const { t } = useI18n();
  const [name, setName] = useState(initial?.name ?? "");
  const [type, setType] = useState(initial?.filter.type ?? "");
  const [fields, setFields] = useState(
    Object.entries(initial?.filter.fields ?? {})
      .map(([k, v]) => `${k}=${v}`)
      .join("\n"),
  );
  const { error, busy, run } = useAction();

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      const parsed: Record<string, string> = {};
      for (const line of fields.split("\n")) {
        const at = line.indexOf("=");
        if (at > 0) parsed[line.slice(0, at).trim()] = line.slice(at + 1).trim();
      }
      const body = { name, filter: { type: (type || null) as "client" | "prospect" | null, fields: parsed } };
      if (initial) {
        await call(api.PATCH("/api/v1/segments/{segment_id}", { params: { path: { segment_id: initial.id } }, body }));
      } else {
        await call(api.POST("/api/v1/segments", { body }));
      }
      await qc.invalidateQueries({ queryKey: ["segments"] });
      onClose();
    });
  }

  return (
    <Modal title={initial ? t("segments.edit") : t("segments.new")} onClose={onClose}>
      <form onSubmit={submit}>
        <Field label={t("col.name")}>
          <input value={name} onChange={(e) => setName(e.target.value)} required />
        </Field>
        <Field label={t("segments.recipientType")}>
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">{t("segments.both")}</option>
            <option value="client">{t("segments.clientsOnly")}</option>
            <option value="prospect">{t("segments.prospectsOnly")}</option>
          </select>
        </Field>
        <Field label={t("segments.fieldFilters")} hint={t("segments.fieldFiltersHint")}>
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

function Count({ id }: { id: string }) {
  const q = useQuery({
    queryKey: ["segments", id, "count"],
    queryFn: () => call(api.GET("/api/v1/segments/{segment_id}/count", { params: { path: { segment_id: id } } })),
  });
  return <>{q.data ? q.data.count : "…"}</>;
}

export function Segments() {
  const { isAdmin } = useAuth();
  const { t } = useI18n();
  const qc = useQueryClient();
  const [editing, setEditing] = useState<Segment | null | "new">(null);
  const list = useQuery({ queryKey: ["segments"], queryFn: () => call(api.GET("/api/v1/segments")) });
  const remove = useMutation({
    mutationFn: (id: string) => call(api.DELETE("/api/v1/segments/{segment_id}", { params: { path: { segment_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["segments"] }),
  });

  return (
    <Page title={t("nav.segments")} actions={<Button variant="primary" onClick={() => setEditing("new")}>{t("segments.new")}</Button>}>
      <ErrorBox error={list.error ?? remove.error} />
      <table>
        <thead>
          <tr>
            <th>{t("col.name")}</th>
            <th>{t("col.filter")}</th>
            <th>{t("segments.activeRecipients")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {list.data?.map((s) => (
            <tr key={s.id}>
              <td>{s.name}</td>
              <td className="muted">{JSON.stringify(s.filter)}</td>
              <td>
                <Count id={s.id} />
              </td>
              <td>
                <Button onClick={() => setEditing(s as Segment)}>{t("common.edit")}</Button>{" "}
                {isAdmin && (
                  <Button
                    variant="danger"
                    onClick={() => {
                      if (window.confirm(t("segments.confirmDelete", { name: s.name }))) remove.mutate(s.id);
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
      {editing && <SegmentForm initial={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </Page>
  );
}
