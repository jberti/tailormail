import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "expo-router";
import { FlatList, RefreshControl, Text, View } from "react-native";
import { api, call } from "../../src/api";
import { useOnline } from "../../src/online";
import { Badge, Button, Card, ErrorText, Loading, Muted, colors } from "../../src/ui";

export const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function Campaigns() {
  const online = useOnline();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["campaigns"], queryFn: () => call(api.GET("/api/v1/campaigns")) });
  const toggle = useMutation({
    mutationFn: (c: { id: string; status: string }) =>
      c.status === "active"
        ? call(api.POST("/api/v1/campaigns/{campaign_id}/pause", { params: { path: { campaign_id: c.id } } }))
        : call(api.POST("/api/v1/campaigns/{campaign_id}/resume", { params: { path: { campaign_id: c.id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["campaigns"] }),
  });

  if (list.isPending && !list.data) return <Loading />;
  return (
    <FlatList
      style={{ backgroundColor: colors.bg }}
      contentContainerStyle={{ padding: 12 }}
      data={list.data ?? []}
      keyExtractor={(c) => c.id}
      refreshControl={<RefreshControl refreshing={list.isRefetching} onRefresh={() => void list.refetch()} />}
      ListHeaderComponent={<ErrorText error={list.error ?? toggle.error} />}
      ListEmptyComponent={<Muted>No campaigns yet. Create them in the web app.</Muted>}
      renderItem={({ item: c }) => (
        <Card>
          <Link href={{ pathname: "/campaign/[id]", params: { id: c.id } }} style={{ fontSize: 17, fontWeight: "600" }}>
            {c.name}
          </Link>
          <Muted>
            {WEEKDAYS[c.weekday]} {c.send_time.slice(0, 5)} · {c.timezone}
          </Muted>
          <View style={{ flexDirection: "row", gap: 8, alignItems: "center", marginVertical: 6 }}>
            <Badge value={c.status} />
            <Text>{c.approval_mode === "auto_send" ? "Sends automatically" : "Drafts need approval"}</Text>
          </View>
          <Button
            label={c.status === "active" ? "Pause" : "Resume"}
            disabled={!online || toggle.isPending}
            onPress={() => toggle.mutate({ id: c.id, status: c.status })}
          />
        </Card>
      )}
    />
  );
}
