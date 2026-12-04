import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { View } from "react-native";
import { ChangePasswordForm } from "../src/ChangePassword";
import { AuthProvider, useAuth } from "../src/auth";
import { OfflineBanner, setupOnlineManager } from "../src/online";
import { registerForPush, usePushNavigation } from "../src/push";
import { SignIn } from "../src/SignIn";
import { Loading } from "../src/ui";

setupOnlineManager();

function Gate() {
  const { user, loading } = useAuth();
  usePushNavigation(Boolean(user));

  useEffect(() => {
    if (user && !user.must_change_password) void registerForPush().catch(() => undefined);
  }, [user]);

  if (loading) return <Loading />;
  if (!user) return <SignIn />;
  if (user.must_change_password) return <ChangePasswordForm forced />;
  return (
    <View style={{ flex: 1 }}>
      <OfflineBanner />
      <Stack>
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen name="campaign/[id]/index" options={{ title: "Campaign" }} />
        <Stack.Screen name="campaign/[id]/content" options={{ title: "Weekly content" }} />
        <Stack.Screen name="run/[id]" options={{ title: "Run" }} />
        <Stack.Screen name="message/[id]" options={{ title: "Review email" }} />
        <Stack.Screen name="recipient/[id]" options={{ title: "Recipient" }} />
      </Stack>
    </View>
  );
}

export default function RootLayout() {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 15_000 } } }),
  );
  return (
    <QueryClientProvider client={client}>
      <AuthProvider>
        <StatusBar style="auto" />
        <Gate />
      </AuthProvider>
    </QueryClientProvider>
  );
}
