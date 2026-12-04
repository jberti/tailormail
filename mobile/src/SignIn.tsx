import { useState } from "react";
import { KeyboardAvoidingView, Platform, View } from "react-native";
import { useAuth } from "./auth";
import { Button, Card, ErrorText, Field, Title, colors, useAction } from "./ui";

export function SignIn() {
  const { signIn } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { error, busy, run } = useAction();

  return (
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1, justifyContent: "center", padding: 20, backgroundColor: colors.bg }}>
      <Card>
        <Title>TailorMail</Title>
        <Field label="Email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
        <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" />
        <ErrorText error={error} />
        <View>
          <Button label={busy ? "Signing in…" : "Sign in"} variant="primary" disabled={busy || !email || !password} onPress={() => void run(() => signIn(email.trim(), password))} />
        </View>
      </Card>
    </KeyboardAvoidingView>
  );
}
