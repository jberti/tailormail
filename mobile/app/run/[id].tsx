import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useLocalSearchParams } from "expo-router";
import { FlatList, Text } from "react-native";
import { api, call } from "../../src/api";
import { useOnline } from "../../src/online";
import { Badge, Button, Card, ErrorText, Loading, Muted, colors, useAction } from "../../src/ui";

const ACTIVE = new Set(["scheduled", "generating", "sending", "awaiting_approval"]);

export default function RunScreen() {
  const { id = "" } = useLocalSearchParams<{ id: string }>();
  const online = useOnline();
  const qc = useQueryClient();
  const { error, busy, run } = useAction();
  const params = { path: { run_id: id } };
  const runQuery = useQuery({
    queryKey: ["run", id],
    queryFn: () => call(api.GET("/api/v1/runs/{run_id}", { params })),
    refetchInterval: (q) => (q.state.data && ACTIVE.has(q.state.data.status) ? 15000 : false),
  });
  const messages = useQuery({
    queryKey: ["run", id, "messages"],
    queryFn: () => call(api.GET("/api/v1/runs/{run_id}/messages", { params: { path: { run_id: id }, query: { limit: 200 } } })),
  });

  if (runQuery.isPending && !runQuery.data) return <Loading />;
  const r = runQuery.data;
  const totals = (r?.totals ?? {}) as Record<string, number>;
  const refresh = async () => {
    await qc.invalidateQueries({ queryKey: ["run", id] });
    await qc.invalidateQueries({ queryKey: ["runs"] });
  };

  return (
    <FlatList
      style={{ backgroundColor: colors.bg }}
      contentContainerStyle={{ padding: 12 }}
      data={messages.data ?? []}
      keyExtractor={(m) => m.id}
      ListHeaderComponent={
        <>
          <ErrorText error={runQuery.error ?? messages.error ?? error} />
          {r && (
            <Card>
              <Text style={{ fontSize: 18, fontWeight: "700" }}>
                {r.campaign_name} · {r.iso_year}-W{String(r.iso_week).padStart(2, "0")}
              </Text>
              <Badge value={r.status} />
              <Text>
                Sent {totals.sent ?? 0} · failed {totals.failed ?? 0} · bounced {totals.bounced ?? 0} · skipped {totals.skipped ?? 0} · rejected{" "}
                {totals.rejected ?? 0}
              </Text>
              {r.error ? <Text style={{ color: colors.warn }}>{r.error}</Text> : null}
              <Button
                label="Approve all drafts"
                variant="primary"
                disabled={!online || busy || r.status !== "awaiting_approval"}
                onPress={() =>
                  void run(async () => {
                    await call(api.POST("/api/v1/runs/{run_id}/approve-all", { params }));
                    await refresh();
                    await messages.refetch();
                  })
                }
              />
              <Button
                label="Retry failed"
                disabled={!online || busy || !((totals.failed ?? 0) > 0 || ["failed", "skipped", "missed"].includes(r.status))}
                onPress={() =>
                  void run(async () => {
                    await call(api.POST("/api/v1/runs/{run_id}/retry-failed", { params }));
                    await refresh();
                    await messages.refetch();
                  })
                }
              />
            </Card>
          )}
        </>
      }
      ListEmptyComponent={<Muted>No messages.</Muted>}
      renderItem={({ item: m }) => (
        <Card>
          {m.subject ? (
            <Link href={{ pathname: "/message/[id]", params: { id: m.id } }} style={{ fontWeight: "600" }}>
              {m.recipient_email}
            </Link>
          ) : (
            <Text style={{ fontWeight: "600" }}>{m.recipient_email}</Text>
          )}
          <Badge value={m.status} />
          {m.subject ? <Muted>{m.subject}</Muted> : null}
          {m.error ? <Text style={{ color: colors.warn }}>{m.error}</Text> : null}
        </Card>
      )}
    />
  );
}
