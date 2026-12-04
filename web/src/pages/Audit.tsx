import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, call } from "../api";
import { useI18n } from "../i18n";
import { Button, ErrorBox, Page, fmt } from "../ui";

const PAGE = 50;

export function Audit() {
  const { t } = useI18n();
  const [offset, setOffset] = useState(0);
  const list = useQuery({
    queryKey: ["audit", offset],
    queryFn: () => call(api.GET("/api/v1/audit", { params: { query: { limit: PAGE, offset } } })),
  });

  return (
    <Page
      title={t("nav.audit")}
      actions={
        <>
          <Button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
            {t("audit.newer")}
          </Button>
          <Button disabled={(list.data?.length ?? 0) < PAGE} onClick={() => setOffset(offset + PAGE)}>
            {t("audit.older")}
          </Button>
        </>
      }
    >
      <ErrorBox error={list.error} />
      <table>
        <thead>
          <tr>
            <th>{t("audit.when")}</th>
            <th>{t("audit.action")}</th>
            <th>{t("audit.entity")}</th>
            <th>{t("audit.details")}</th>
          </tr>
        </thead>
        <tbody>
          {list.data?.map((a) => (
            <tr key={a.id}>
              <td>{fmt(a.at)}</td>
              <td>{a.action}</td>
              <td>
                {a.entity_type} <span className="muted">{a.entity_id?.slice(0, 8)}</span>
              </td>
              <td className="muted">{JSON.stringify(a.details)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Page>
  );
}
