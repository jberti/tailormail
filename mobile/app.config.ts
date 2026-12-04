import type { ExpoConfig } from "expo/config";

// The API address is chosen per build profile (eas.json sets API_BASE_URL). It must be the public HTTPS
// address of the VPS, for example https://mail.example.com.
const apiBaseUrl = process.env.API_BASE_URL ?? "http://localhost:8000";

const config: ExpoConfig = {
  name: "TailorMail",
  slug: "tailormail",
  version: "0.1.0",
  scheme: "tailormail",
  orientation: "portrait",
  userInterfaceStyle: "automatic",
  ios: { bundleIdentifier: "com.tailormail.app", supportsTablet: false },
  android: { package: "com.tailormail.app" },
  plugins: [
    "expo-router",
    "expo-secure-store",
    ["expo-notifications", { color: "#0b5fff" }],
  ],
  experiments: { typedRoutes: false },
  extra: {
    apiBaseUrl,
    eas: { projectId: process.env.EAS_PROJECT_ID ?? "" },
  },
};

export default config;
