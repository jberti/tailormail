import { useQuery } from "@tanstack/react-query";
import { Link } from "expo-router";
import { useState } from "react";
import { FlatList, Text, View } from "react-native";
import { api, call } from "../../src/api";
import { Badge, Card, ErrorText, Field, Loading, Muted, colors } from "../../src/ui";

export default function Recipients() {
  const [q, setQ] = useState("");
  const list = useQuery({
    queryKey: ["recipients", q],
    queryFn: () => call(api.GET("/api/v1/recipients", { params: { query: { q: q || undefined, limit: 100 } } })),
    placeholderData: (previous) => previous,
  });
  return (
    <View style={{ flex: 1, backgroundColor: colors.bg }}>
      <View style={{ padding: 12, paddingBottom: 0 }}>
        <Field label="Search" value={q} onChangeText={setQ} autoCapitalize="none" placeholder="Name or email" />
        <ErrorText error={list.error} />
      </View>
      {list.isPending && !list.data ? (
        <Loading />
      ) : (
        <FlatList
          contentContainerStyle={{ padding: 12, paddingTop: 0 }}
          data={list.data?.items ?? []}
          keyExtractor={(r) => r.id}
          ListEmptyComponent={<Muted>No recipients found.</Muted>}
          renderItem={({ item: r }) => (
            <Card>
              <Link href={{ pathname: "/recipient/[id]", params: { id: r.id } }} style={{ fontWeight: "600", fontSize: 16 }}>
                {r.name || r.email}
              </Link>
              <Text>{r.email}</Text>
              <View style={{ flexDirection: "row", gap: 8 }}>
                <Muted>{r.type}</Muted>
                <Badge value={r.status} />
              </View>
            </Card>
          )}
        />
      )}
    </View>
  );
}
