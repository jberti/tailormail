import { useQuery } from "@tanstack/react-query";
import { Link } from "expo-router";
import { FlatList, RefreshControl, Text } from "react-native";
import { api, call } from "../../src/api";
import { Badge, Card, ErrorText, Loading, Muted, colors, fmt } from "../../src/ui";

export default function Runs() {
  const list = useQuery({ queryKey: ["runs"], queryFn: () => call(api.GET("/api/v1/runs", { params: { query: { limit: 50 } } })) });
  if (list.isPending && !list.data) return <Loading />;
  return (
    <FlatList
      style={{ backgroundColor: colors.bg }}
      contentContainerStyle={{ padding: 12 }}
      data={list.data ?? []}
      keyExtractor={(r) => r.id}
      refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => void list.refetch()} />}
      ListHeaderComponent={<ErrorText error={list.error} />}
      ListEmptyComponent={<Muted>No runs yet.</Muted>}
      renderItem={({ item: r }) => {
        const totals = r.totals as Record<string, number>;
        return (
          <Card>
            <Link href={{ pathname: "/run/[id]", params: { id: r.id } }} style={{ fontSize: 16, fontWeight: "600" }}>
              {r.campaign_name ?? "(deleted)"} · {r.iso_year}-W{String(r.iso_week).padStart(2, "0")}
            </Link>
            <Badge value={r.status} />
            <Text>
              Sent {totals.sent ?? 0} · failed {(totals.failed ?? 0) + (totals.bounced ?? 0)} of {totals.total ?? 0}
            </Text>
            <Muted>{fmt(r.scheduled_for)}</Muted>
            {r.error ? <Text style={{ color: colors.warn }}>{r.error}</Text> : null}
          </Card>
        );
      }}
    />
  );
}
