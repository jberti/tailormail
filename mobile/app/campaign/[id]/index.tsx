import { useQuery } from "@tanstack/react-query";
import { Link, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ScrollView, Text } from "react-native";
import { api, call } from "../../../src/api";
import { useOnline } from "../../../src/online";
import { Button, Card, ErrorText, Field, Loading, Muted, Title, colors, useAction } from "../../../src/ui";

export default function CampaignDetail() {
  const { id = "" } = useLocalSearchParams<{ id: string }>();
  const online = useOnline();
  const campaign = useQuery({
    queryKey: ["campaign", id],
    queryFn: () => call(api.GET("/api/v1/campaigns/{campaign_id}", { params: { path: { campaign_id: id } } })),
  });
  const recipients = useQuery({
    queryKey: ["recipients", "pick"],
    queryFn: () => call(api.GET("/api/v1/recipients", { params: { query: { limit: 100 } } })),
  });
  const [recipientId, setRecipientId] = useState("");
  const [to, setTo] = useState("");
  const [preview, setPreview] = useState<{ subject: string; text: string } | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const { error, busy, run } = useAction();

  if (campaign.isPending && !campaign.data) return <Loading />;
  const c = campaign.data;

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <ErrorText error={campaign.error} />
      {c && (
        <Card>
          <Title>{c.name}</Title>
          <Muted>{c.services_profile ? c.services_profile.slice(0, 200) : "No services profile yet"}</Muted>
          <Link href={{ pathname: "/campaign/[id]/content", params: { id } }} style={{ marginTop: 10, color: colors.brand, fontWeight: "600" }}>
            Edit weekly content
          </Link>
        </Card>
      )}
      <Card>
        <Title>Preview and test</Title>
        <Muted>Choose a recipient. The agent writes the email with this week's content. Nothing is saved.</Muted>
        {(recipients.data?.items ?? []).slice(0, 30).map((r) => (
          <Button
            key={r.id}
            label={`${recipientId === r.id ? "✓ " : ""}${r.name || r.email}`}
            onPress={() => setRecipientId(r.id)}
          />
        ))}
        <Button
          label={busy ? "Generating…" : "Generate preview"}
          variant="primary"
          disabled={!online || !recipientId || busy}
          onPress={() =>
            void run(async () => {
              setSentTo(null);
              setPreview(
                await call(
                  api.POST("/api/v1/campaigns/{campaign_id}/preview", {
                    params: { path: { campaign_id: id } },
                    body: { recipient_id: recipientId },
                  }),
                ),
              );
            })
          }
        />
        <ErrorText error={error} />
        {preview && (
          <>
            <Text style={{ fontWeight: "700", marginTop: 12 }}>{preview.subject}</Text>
            <Text style={{ marginVertical: 8 }}>{preview.text}</Text>
            <Field label="Send a test to" value={to} onChangeText={setTo} autoCapitalize="none" keyboardType="email-address" />
            <Button
              label="Send test email"
              disabled={!online || !to || busy}
              onPress={() =>
                void run(async () => {
                  const sent = await call(
                    api.POST("/api/v1/campaigns/{campaign_id}/send-test", {
                      params: { path: { campaign_id: id } },
                      body: { recipient_id: recipientId, to_address: to },
                    }),
                  );
                  setSentTo(sent.sent_to);
                })
              }
            />
            {sentTo && <Text style={{ color: colors.ok }}>Test sent to {sentTo} only.</Text>}
          </>
        )}
      </Card>
    </ScrollView>
  );
}
