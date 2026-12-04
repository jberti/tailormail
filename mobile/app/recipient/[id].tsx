import { useQuery, useQueryClient } from "@tanstack/react-query";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ScrollView, Text } from "react-native";
import { api, call } from "../../src/api";
import { useOnline } from "../../src/online";
import { Badge, Button, Card, ErrorText, Field, Loading, Muted, colors, useAction } from "../../src/ui";

const toLines = (fields: Record<string, string>) =>
  Object.entries(fields)
    .map(([k, v]) => `${k}=${v}`)
    .join("\n");

function fromLines(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const at = line.indexOf("=");
    if (at > 0) out[line.slice(0, at).trim()] = line.slice(at + 1).trim();
  }
  return out;
}

export default function RecipientScreen() {
  const { id = "" } = useLocalSearchParams<{ id: string }>();
  const online = useOnline();
  const qc = useQueryClient();
  const path = { params: { path: { recipient_id: id } } };
  const recipient = useQuery({ queryKey: ["recipient", id], queryFn: () => call(api.GET("/api/v1/recipients/{recipient_id}", path)) });
  const [name, setName] = useState<string | null>(null);
  const [type, setType] = useState<"client" | "prospect" | null>(null);
  const [fields, setFields] = useState<string | null>(null);
  const { error, busy, run } = useAction();

  if (recipient.isPending && !recipient.data) return <Loading />;
  const r = recipient.data;
  if (!r) return <ErrorText error={recipient.error} />;

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <Card>
        <Text style={{ fontWeight: "700", fontSize: 16 }}>{r.email}</Text>
        <Badge value={r.status} />
        {r.status !== "active" && <Muted>This person is excluded from every send. Status cannot be changed here.</Muted>}
        <Field label="Name" value={name ?? r.name} onChangeText={setName} />
        <Text style={{ fontWeight: "600", marginBottom: 4 }}>Type</Text>
        <Button label={`${(type ?? r.type) === "client" ? "✓ " : ""}Client`} onPress={() => setType("client")} />
        <Button label={`${(type ?? r.type) === "prospect" ? "✓ " : ""}Prospect`} onPress={() => setType("prospect")} />
        <Field
          label="Custom fields (name=value, one per line)"
          value={fields ?? toLines(r.fields as Record<string, string>)}
          onChangeText={setFields}
          multiline
          autoCapitalize="none"
          style={{ minHeight: 120, textAlignVertical: "top" }}
        />
        <ErrorText error={error} />
        <Button
          label="Save"
          variant="primary"
          disabled={!online || busy}
          onPress={() =>
            void run(async () => {
              await call(
                api.PATCH("/api/v1/recipients/{recipient_id}", {
                  ...path,
                  body: {
                    name: name ?? r.name,
                    type: type ?? (r.type as "client" | "prospect"),
                    fields: fields === null ? undefined : fromLines(fields),
                  },
                }),
              );
              await qc.invalidateQueries({ queryKey: ["recipients"] });
              router.back();
            })
          }
        />
      </Card>
    </ScrollView>
  );
}
