import { useQuery, useQueryClient } from "@tanstack/react-query";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ScrollView, Text } from "react-native";
import { api, call } from "../../src/api";
import { useOnline } from "../../src/online";
import { Badge, Button, Card, ErrorText, Field, Loading, Muted, colors, useAction } from "../../src/ui";

export default function MessageReview() {
  const { id = "" } = useLocalSearchParams<{ id: string }>();
  const online = useOnline();
  const qc = useQueryClient();
  const path = { params: { path: { message_id: id } } };
  const message = useQuery({ queryKey: ["message", id], queryFn: () => call(api.GET("/api/v1/messages/{message_id}", path)) });
  const [subject, setSubject] = useState<string | null>(null);
  const [body, setBody] = useState<string | null>(null);
  const { error, busy, run } = useAction();

  if (message.isPending && !message.data) return <Loading />;
  const m = message.data;
  if (!m) return <ErrorText error={message.error} />;
  const editable = m.status === "draft";
  const currentSubject = subject ?? m.subject ?? "";
  const currentBody = body ?? m.agent_body_html ?? "";
  const dirty = (subject !== null && subject !== m.subject) || (body !== null && body !== m.agent_body_html);

  async function save() {
    await call(api.PATCH("/api/v1/messages/{message_id}", { ...path, body: { subject: currentSubject, agent_body_html: currentBody || undefined } }));
    setSubject(null);
    setBody(null);
    await message.refetch();
  }

  async function decide(kind: "approve" | "reject") {
    if (dirty) await save();
    await call(
      kind === "approve" ? api.POST("/api/v1/messages/{message_id}/approve", path) : api.POST("/api/v1/messages/{message_id}/reject", path),
    );
    await qc.invalidateQueries({ queryKey: ["run", m!.run_id] });
    await qc.invalidateQueries({ queryKey: ["runs"] });
    router.back();
  }

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <Card>
        <Text style={{ fontWeight: "700", fontSize: 16 }}>{m.recipient_email}</Text>
        <Badge value={m.status} />
        <Field label="Subject" value={currentSubject} onChangeText={setSubject} editable={editable} />
        <Field
          label="Body (HTML: p, br, ul, ol, li, strong, em, h3, a)"
          value={currentBody}
          onChangeText={setBody}
          editable={editable}
          multiline
          style={{ minHeight: 160, textAlignVertical: "top" }}
        />
        <Text style={{ fontWeight: "600" }}>As the recipient will read it</Text>
        <Text style={{ marginVertical: 8 }}>{m.body_text}</Text>
        {m.error ? <Text style={{ color: colors.warn }}>{m.error}</Text> : null}
        <ErrorText error={message.error ?? error} />
        {editable ? (
          <>
            <Button label="Save changes" disabled={!online || busy || !dirty} onPress={() => void run(save)} />
            <Button label="Approve" variant="primary" disabled={!online || busy} onPress={() => void run(() => decide("approve"))} />
            <Button label="Reject" variant="danger" disabled={!online || busy} onPress={() => void run(() => decide("reject"))} />
          </>
        ) : (
          <Muted>This message is {m.status}; only drafts can be changed.</Muted>
        )}
      </Card>
    </ScrollView>
  );
}
