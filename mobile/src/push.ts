import Constants from "expo-constants";
import * as Device from "expo-device";
import * as Notifications from "expo-notifications";
import { router } from "expo-router";
import * as SecureStore from "expo-secure-store";
import { useEffect } from "react";
import { Platform } from "react-native";
import { PUSH_KEY, api } from "./api";

Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
});

/** Asks for permission, registers the Expo push token with the API and remembers it for sign-out. */
export async function registerForPush(): Promise<string | null> {
  if (!Device.isDevice) return null; // simulators cannot receive push notifications
  if (Platform.OS === "android") {
    await Notifications.setNotificationChannelAsync("default", { name: "TailorMail", importance: Notifications.AndroidImportance.DEFAULT });
  }
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== "granted") status = (await Notifications.requestPermissionsAsync()).status;
  if (status !== "granted") return null;
  const projectId = (Constants.expoConfig?.extra?.eas as { projectId?: string } | undefined)?.projectId;
  const { data: token } = await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined);
  const result = await api.POST("/api/v1/devices", { body: { expo_push_token: token, platform: Platform.OS } });
  if (result.error !== undefined) return null;
  await SecureStore.setItemAsync(PUSH_KEY, token);
  return token;
}

/** Where a tapped notification leads: the run it is about. */
export function routeForNotification(data: Record<string, unknown> | undefined): string | null {
  const runId = data?.run_id;
  return typeof runId === "string" && runId ? `/run/${runId}` : null;
}

export function usePushNavigation(enabled: boolean) {
  const last = Notifications.useLastNotificationResponse();
  useEffect(() => {
    if (!enabled || !last) return;
    const target = routeForNotification(last.notification.request.content.data as Record<string, unknown> | undefined);
    if (target) router.push(target as never);
  }, [enabled, last]);
}
