import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import { LanguageSelect, useI18n, type Key } from "./i18n";
import { Audit } from "./pages/Audit";
import { Campaigns } from "./pages/Campaigns";
import { ChangePassword } from "./pages/ChangePassword";
import { Content } from "./pages/Content";
import { Dashboard } from "./pages/Dashboard";
import { Login } from "./pages/Login";
import { Recipients } from "./pages/Recipients";
import { RunDetail } from "./pages/RunDetail";
import { Runs } from "./pages/Runs";
import { Segments } from "./pages/Segments";
import { SettingsPage } from "./pages/Settings";
import { Templates } from "./pages/Templates";
import { Users } from "./pages/Users";

export const NAV: { to: string; label: Key; admin: boolean }[] = [
  { to: "/", label: "nav.dashboard", admin: false },
  { to: "/recipients", label: "nav.recipients", admin: false },
  { to: "/segments", label: "nav.segments", admin: false },
  { to: "/templates", label: "nav.templates", admin: false },
  { to: "/campaigns", label: "nav.campaigns", admin: false },
  { to: "/content", label: "nav.content", admin: false },
  { to: "/runs", label: "nav.runs", admin: false },
  { to: "/settings", label: "nav.settings", admin: true },
  { to: "/users", label: "nav.users", admin: true },
  { to: "/audit", label: "nav.audit", admin: true },
];

export function App() {
  const { user, loading, isAdmin, signOut } = useAuth();
  const { t } = useI18n();
  if (loading) return <p className="muted" style={{ padding: 24 }}>{t("common.loading")}</p>;
  if (!user) return <Login />;
  if (user.must_change_password) return <ChangePassword forced />;

  return (
    <div className="shell">
      <nav className="side" aria-label={t("nav.main")}>
        <h2>TailorMail</h2>
        {NAV.filter((item) => isAdmin || !item.admin).map((item) => (
          <NavLink key={item.to} to={item.to} end={item.to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
            {t(item.label)}
          </NavLink>
        ))}
        <NavLink to="/account">{t("nav.account")}</NavLink>
        <div className="who">
          <LanguageSelect dark />
          {user.email} ({t(user.role === "admin" ? "role.admin" : "role.operator")})
          <div>
            <button className="btn ghost" style={{ color: "#d0d5dd", padding: 0 }} onClick={() => void signOut()}>
              {t("nav.signOut")}
            </button>
          </div>
        </div>
      </nav>
      <main>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/recipients" element={<Recipients />} />
          <Route path="/segments" element={<Segments />} />
          <Route path="/templates" element={<Templates />} />
          <Route path="/campaigns" element={<Campaigns />} />
          <Route path="/content" element={<Content />} />
          <Route path="/runs" element={<Runs />} />
          <Route path="/runs/:runId" element={<RunDetail />} />
          <Route path="/account" element={<ChangePassword />} />
          {isAdmin && <Route path="/settings" element={<SettingsPage />} />}
          {isAdmin && <Route path="/users" element={<Users />} />}
          {isAdmin && <Route path="/audit" element={<Audit />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
