import { useState, type FormEvent } from "react";
import { api, call, tokenStore } from "../api";
import { useAuth } from "../auth";
import { LanguageSelect, useI18n } from "../i18n";
import { Button, ErrorBox, Field, Page, useAction } from "../ui";

export function ChangePassword({ forced = false }: { forced?: boolean }) {
  const { reload, signOut } = useAuth();
  const { t } = useI18n();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const { error, busy, run } = useAction();

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(async () => {
      const result = await call(
        api.POST("/api/v1/auth/change-password", { body: { current_password: current, new_password: next } }),
      );
      await tokenStore.set({ access: result.access_token, refresh: result.refresh_token });
      setDone(true);
      setCurrent("");
      setNext("");
      await reload();
    });
  }

  const form = (
    <form className={forced ? "card login" : "card"} onSubmit={submit} style={forced ? undefined : { maxWidth: 420 }}>
      {forced && (
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <LanguageSelect />
        </div>
      )}
      {forced && <p className="notice">{t("password.forced")}</p>}
      <Field label={t("password.current")}>
        <input type="password" value={current} onChange={(e) => setCurrent(e.target.value)} required />
      </Field>
      <Field label={t("password.new")} hint={t("password.newHint")}>
        <input type="password" value={next} onChange={(e) => setNext(e.target.value)} minLength={10} required />
      </Field>
      <ErrorBox error={error} />
      {done && <p className="notice">{t("password.changed")}</p>}
      <Button variant="primary" type="submit" disabled={busy}>
        {t("password.submit")}
      </Button>
      {forced && (
        <Button type="button" variant="ghost" onClick={() => void signOut()}>
          {t("nav.signOut")}
        </Button>
      )}
    </form>
  );
  if (forced) return form;
  return (
    <Page title={t("nav.account")}>
      <div className="card" style={{ maxWidth: 420 }}>
        <strong>{t("lang.label")}</strong> <LanguageSelect />
      </div>
      {form}
    </Page>
  );
}
