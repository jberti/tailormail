import NetInfo from "@react-native-community/netinfo";
import { onlineManager } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Text, View } from "react-native";
import { colors } from "./ui";

/** Connects React Query to the device's network state, so lists refresh when the connection returns. */
export function setupOnlineManager() {
  onlineManager.setEventListener((setOnline) =>
    NetInfo.addEventListener((state) => setOnline(state.isConnected !== false && state.isInternetReachable !== false)),
  );
}

export function useOnline(): boolean {
  const [online, setOnline] = useState(true);
  useEffect(
    () => NetInfo.addEventListener((s) => setOnline(s.isConnected !== false && s.isInternetReachable !== false)),
    [],
  );
  return online;
}

/** Shown while offline. Lists keep showing the last loaded data; actions that change anything are disabled. */
export function OfflineBanner() {
  const online = useOnline();
  if (online) return null;
  return (
    <View accessibilityRole="alert" style={{ backgroundColor: colors.warnBg, padding: 8 }}>
      <Text style={{ color: colors.warn, textAlign: "center" }}>
        You are offline. Showing the last loaded data; actions are disabled until the connection returns.
      </Text>
    </View>
  );
}
