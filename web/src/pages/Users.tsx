import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, call } from "../api";
import { useAuth } from "../auth";
import { useI18n } from "../i18n";
import { Badge, Button, ErrorBox, Field, Modal, Page, fmt, useAction } from "../ui";

function NewUser({ onClose }: { onClose: () => void }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"admin" | "operator">("operator");
  const { error, busy, run } = useAction();

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      await call(api.POST("/api/v1/users", { body: { email, password, role } }));
      await qc.invalidateQueries({ queryKey: ["users"] });
      onClose();
    });
  }

  return (
    <Modal title={t("users.new")} onClose={onClose}>
      <form onSubmit={submit}>
        <Field label={t("col.email")}>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </Field>
        <Field label={t("users.tempPassword")} hint={t("users.tempPasswordHint")}>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={10} required />
        </Field>
        <Field label={t("users.role")}>
          <select value={role} onChange={(e) => setRole(e.target.value as "admin" | "operator")}>
            <option value="operator">{t("role.operator")}</option>
            <option value="admin">{t("role.admin")}</option>
          </select>
        </Field>
        <ErrorBox error={error} />
        <Button variant="primary" type="submit" disabled={busy}>
          {t("users.create")}
        </Button>
      </form>
    </Modal>
  );
}

export function Users() {
  const { user: me } = useAuth();
  const { t } = useI18n();
  const qc = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [temporary, setTemporary] = useState<{ email: string; password: string } | null>(null);
  const list = useQuery({ queryKey: ["users"], queryFn: () => call(api.GET("/api/v1/users")) });
  const update = useMutation({
    mutationFn: (v: { id: string; role?: "admin" | "operator"; is_active?: boolean }) =>
      call(api.PATCH("/api/v1/users/{user_id}", { params: { path: { user_id: v.id } }, body: { role: v.role, is_active: v.is_active } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
  const reset = useMutation({
    mutationFn: async (u: { id: string; email: string }) => {
      const result = await call(api.POST("/api/v1/users/{user_id}/reset-password", { params: { path: { user_id: u.id } } }));
      setTemporary({ email: u.email, password: result.temporary_password });
    },
  });

  return (
    <Page title={t("nav.users")} actions={<Button variant="primary" onClick={() => setCreating(true)}>{t("users.new")}</Button>}>
      <ErrorBox error={list.error ?? update.error ?? reset.error} />
      {temporary && (
        <p className="notice" role="status">
          {t("users.tempShown", { email: temporary.email })} <code>{temporary.password}</code>
        </p>
      )}
      <table>
        <thead>
          <tr>
            <th>{t("col.email")}</th>
            <th>{t("users.role")}</th>
            <th>{t("col.status")}</th>
            <th>{t("users.created")}</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {list.data?.map((u) => (
            <tr key={u.id}>
              <td>
                {u.email} {u.id === me?.id && <span className="muted">{t("users.you")}</span>}
              </td>
              <td>
                <select
                  value={u.role}
                  aria-label={t("users.roleOf", { email: u.email })}
                  onChange={(e) => update.mutate({ id: u.id, role: e.target.value as "admin" | "operator" })}
                >
                  <option value="operator">{t("role.operator")}</option>
                  <option value="admin">{t("role.admin")}</option>
                </select>
              </td>
              <td>
                <Badge value={u.is_active ? "active" : "inactive"} />
              </td>
              <td>{fmt(u.created_at)}</td>
              <td className="actions">
                <Button onClick={() => update.mutate({ id: u.id, is_active: !u.is_active })}>
                  {u.is_active ? t("users.deactivate") : t("users.reactivate")}
                </Button>
                <Button onClick={() => reset.mutate({ id: u.id, email: u.email })}>{t("users.resetPassword")}</Button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {creating && <NewUser onClose={() => setCreating(false)} />}
    </Page>
  );
}
