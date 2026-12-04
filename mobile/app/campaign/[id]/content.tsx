import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { ScrollView, Text } from "react-native";
import { api, call } from "../../../src/api";
import { useOnline } from "../../../src/online";
import { Badge, Button, Card, ErrorText, Field, Loading, Muted, colors, useAction } from "../../../src/ui";

export function isoWeek(date: Date): { year: number; week: number } {
  const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const day = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  return { year: d.getUTCFullYear(), week: Math.ceil(((d.getTime() - yearStart.getTime()) / 86400000 + 1) / 7) };
}

const toLines = (values: Record<string, string>) =>
  Object.entries(values)
    .map(([k, v]) => `${k}=${v.replace(/\n/g, "\\n")}`)
    .join("\n");

export function fromLines(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const at = line.indexOf("=");
    if (at > 0) out[line.slice(0, at).trim()] = line.slice(at + 1).replace(/\\n/g, "\n").trim();
  }
  return out;
}

export default function WeeklyContent() {
  const { id = "" } = useLocalSearchParams<{ id: string }>();
  const online = useOnline();
  const qc = useQueryClient();
  const now = isoWeek(new Date());
  const [year, setYear] = useState(String(now.year));
  const [week, setWeek] = useState(String(now.week));
  const [text, setText] = useState("");
  const [saved, setSaved] = useState(false);
  const { error, busy, run } = useAction();
  const weeks = useQuery({
    queryKey: ["content", id],
    queryFn: () => call(api.GET("/api/v1/campaigns/{campaign_id}/content", { params: { path: { campaign_id: id } } })),
  });

  if (weeks.isPending && !weeks.data) return <Loading />;
  const current = weeks.data?.find((w) => String(w.iso_year) === year && String(w.iso_week) === week);

  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <ErrorText error={weeks.error} />
      <Card>
        <Muted>Tap a week to load it.</Muted>
        {(weeks.data ?? []).map((w) => (
          <Button
            key={`${w.iso_year}-${w.iso_week}`}
            label={`${w.iso_year}-W${String(w.iso_week).padStart(2, "0")}${w.locked ? " (frozen)" : ""}`}
            onPress={() => {
              setYear(String(w.iso_year));
              setWeek(String(w.iso_week));
              setText(toLines(w.values as Record<string, string>));
              setSaved(false);
            }}
          />
        ))}
      </Card>
      <Card>
        <Field label="ISO year" value={year} onChangeText={setYear} keyboardType="number-pad" />
        <Field label="ISO week" value={week} onChangeText={setWeek} keyboardType="number-pad" />
        <Field
          label="Content (name=value, one per line)"
          value={text}
          onChangeText={(t) => {
            setText(t);
            setSaved(false);
          }}
          multiline
          style={{ minHeight: 140, textAlignVertical: "top" }}
        />
        {current?.locked && <Badge value="sent" />}
        {current?.locked && <Text>This week's run has started, so its content is frozen.</Text>}
        <ErrorText error={error} />
        {saved && <Text style={{ color: colors.ok }}>Saved.</Text>}
        <Button
          label="Save week"
          variant="primary"
          disabled={!online || busy || Boolean(current?.locked)}
          onPress={() =>
            void run(async () => {
              await call(
                api.PUT("/api/v1/campaigns/{campaign_id}/content/{iso_year}/{iso_week}", {
                  params: { path: { campaign_id: id, iso_year: Number(year), iso_week: Number(week) } },
                  body: { values: fromLines(text) },
                }),
              );
              await qc.invalidateQueries({ queryKey: ["content", id] });
              setSaved(true);
            })
          }
        />
      </Card>
    </ScrollView>
  );
}
