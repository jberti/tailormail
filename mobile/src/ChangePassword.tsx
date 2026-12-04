import { useState } from "react";
import { Text, View } from "react-native";
import { api, call, tokenStore } from "./api";
import { useAuth } from "./auth";
import { Button, Card, ErrorText, Field, Title, colors, useAction } from "./ui";

export function ChangePasswordForm({ forced = false }: { forced?: boolean }) {
  const { signOut } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const { error, busy, run } = useAction();

  async function submit() {
    const result = await call(api.POST("/api/v1/auth/change-password", { body: { current_password: current, new_password: next } }));
    await tokenStore.set({ access: result.access_token, refresh: result.refresh_token });
    setCurrent("");
    setNext("");
    setDone(true);
    if (forced) await signOut(); // sign in again with the new password
  }

  return (
    <View style={forced ? { flex: 1, justifyContent: "center", padding: 20, backgroundColor: colors.bg } : undefined}>
      <Card>
        <Title>{forced ? "Choose a new password" : "Change password"}</Title>
        {forced && <Text style={{ marginBottom: 8 }}>You must choose a new password before continuing.</Text>}
        <Field label="Current password" value={current} onChangeText={setCurrent} secureTextEntry />
        <Field label="New password (at least 10 characters)" value={next} onChangeText={setNext} secureTextEntry />
        <ErrorText error={error} />
        {done && !forced && <Text style={{ color: colors.ok }}>Password changed.</Text>}
        <Button label="Change password" variant="primary" disabled={busy || next.length < 10 || !current} onPress={() => void run(submit)} />
        {forced && <Button label="Sign out" onPress={() => void signOut()} />}
      </Card>
    </View>
  );
}
