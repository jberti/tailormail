import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { router } from "expo-router";
import { FlatList, Pressable, Text } from "react-native";
import { api, call } from "../../src/api";
import { useOnline } from "../../src/online";
import { Button, Card, ErrorText, Loading, Muted, colors, fmt } from "../../src/ui";

export default function Alerts() {
  const online = useOnline();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["notifications"], queryFn: () => call(api.GET("/api/v1/notifications", { params: { query: { limit: 50 } } })) });
  const readAll = useMutation({
    mutationFn: () => call(api.POST("/api/v1/notifications/read-all")),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });
  const readOne = useMutation({
    mutationFn: (id: string) => call(api.POST("/api/v1/notifications/{notification_id}/read", { params: { path: { notification_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  });

  if (list.isPending && !list.data) return <Loading />;
  return (
    <FlatList
      style={{ backgroundColor: colors.bg }}
      contentContainerStyle={{ padding: 12 }}
      data={list.data ?? []}
      keyExtractor={(n) => n.id}
      ListHeaderComponent={
        <>
          <ErrorText error={list.error ?? readAll.error ?? readOne.error} />
          <Button label="Mark all as read" disabled={!online || readAll.isPending} onPress={() => readAll.mutate()} />
        </>
      }
      ListEmptyComponent={<Muted>No alerts.</Muted>}
      renderItem={({ item: n }) => (
        <Pressable
          accessibilityRole="button"
          onPress={() => {
            if (!n.read_at && online) readOne.mutate(n.id);
            if (n.run_id) router.push({ pathname: "/run/[id]", params: { id: n.run_id } });
          }}
        >
          <Card>
            <Text style={{ fontWeight: n.read_at ? "400" : "700" }}>{n.message}</Text>
            <Muted>{fmt(n.created_at)}</Muted>
          </Card>
        </Pressable>
      )}
    />
  );
}
