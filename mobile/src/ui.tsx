import { useState, type ReactNode } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, type TextInputProps } from "react-native";
import { errorText } from "./api";

export const colors = {
  bg: "#f6f7f9",
  card: "#ffffff",
  ink: "#1c2430",
  muted: "#667085",
  line: "#e4e7ec",
  brand: "#0b5fff",
  danger: "#c62828",
  ok: "#1b7f3b",
  warn: "#a15c00",
  warnBg: "#fff3e0",
};

export function Card({ children }: { children: ReactNode }) {
  return <View style={styles.card}>{children}</View>;
}

export function Title({ children }: { children: ReactNode }) {
  return <Text style={styles.title}>{children}</Text>;
}

export function Muted({ children }: { children: ReactNode }) {
  return <Text style={{ color: colors.muted }}>{children}</Text>;
}

export function Button({
  label,
  onPress,
  disabled,
  variant = "default",
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  variant?: "default" | "primary" | "danger";
}) {
  const bg = variant === "primary" ? colors.brand : "transparent";
  const border = variant === "danger" ? colors.danger : variant === "primary" ? colors.brand : colors.line;
  const color = variant === "primary" ? "#fff" : variant === "danger" ? colors.danger : colors.ink;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: Boolean(disabled) }}
      disabled={disabled}
      onPress={onPress}
      style={[styles.button, { backgroundColor: bg, borderColor: border, opacity: disabled ? 0.45 : 1 }]}
    >
      <Text style={{ color, fontWeight: "600" }}>{label}</Text>
    </Pressable>
  );
}

export function Field({ label, ...props }: { label: string } & TextInputProps) {
  return (
    <View style={{ marginBottom: 12 }}>
      <Text style={styles.label}>{label}</Text>
      <TextInput accessibilityLabel={label} placeholderTextColor={colors.muted} {...props} style={[styles.input, props.style]} />
    </View>
  );
}

export function Badge({ value }: { value: string }) {
  const bad = ["failed", "bounced", "rejected", "unsubscribed"].includes(value);
  const good = ["sent", "completed", "active", "approved"].includes(value);
  const color = bad ? colors.danger : good ? colors.ok : colors.warn;
  return <Text style={[styles.badge, { color, borderColor: color }]}>{value.replace(/_/g, " ")}</Text>;
}

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <Text accessibilityRole="alert" style={{ color: colors.danger, marginVertical: 8 }}>
      {errorText(error)}
    </Text>
  );
}

export function Loading() {
  return <ActivityIndicator style={{ margin: 24 }} />;
}

/** Runs an async action and keeps its error and busy state. */
export function useAction() {
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e);
      return undefined;
    } finally {
      setBusy(false);
    }
  }
  return { error, busy, run };
}

export const fmt = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString() : "");

const styles = StyleSheet.create({
  card: { backgroundColor: colors.card, borderColor: colors.line, borderWidth: 1, borderRadius: 10, padding: 14, marginBottom: 12 },
  title: { fontSize: 20, fontWeight: "700", color: colors.ink, marginBottom: 8 },
  label: { fontWeight: "600", fontSize: 13, color: colors.ink, marginBottom: 4 },
  input: { borderWidth: 1, borderColor: colors.line, borderRadius: 8, paddingHorizontal: 10, paddingVertical: 8, fontSize: 15, backgroundColor: "#fff", color: colors.ink },
  button: { borderWidth: 1, borderRadius: 8, paddingVertical: 10, paddingHorizontal: 14, alignItems: "center", marginVertical: 4 },
  badge: { fontSize: 12, borderWidth: 1, borderRadius: 99, paddingHorizontal: 8, paddingVertical: 2, alignSelf: "flex-start", textTransform: "capitalize", overflow: "hidden" },
});
