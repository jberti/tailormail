import { useState, type FormEvent } from "react";
import { useAuth } from "../auth";
import { LanguageSelect, useI18n } from "../i18n";
import { Button, ErrorBox, Field, useAction } from "../ui";

export function Login() {
  const { signIn } = useAuth();
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { error, busy, run } = useAction();

  function submit(e: FormEvent) {
    e.preventDefault();
    void run(() => signIn(email, password));
  }

  return (
    <form className="card login" onSubmit={submit}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h1>TailorMail</h1>
        <LanguageSelect />
      </div>
      <Field label={t("login.email")}>
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
      </Field>
      <Field label={t("login.password")}>
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
      </Field>
      <ErrorBox error={error} />
      <Button variant="primary" type="submit" disabled={busy}>
        {t("login.submit")}
      </Button>
    </form>
  );
}
