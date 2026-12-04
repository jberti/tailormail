module.exports = {
  preset: "jest-expo",
  moduleNameMapper: {
    "^@tailormail/api-client$": "<rootDir>/../packages/api-client/src/index.ts",
  },
  transformIgnorePatterns: [
    "node_modules/(?!((jest-)?react-native|@react-native(-community)?|expo(nent)?|@expo(nent)?/.*|@expo-google-fonts/.*|react-navigation|@react-navigation/.*|@sentry/react-native|native-base|react-native-svg|openapi-fetch))",
  ],
  setupFilesAfterEnv: ["<rootDir>/jest.setup.ts"],
  modulePaths: ["<rootDir>/node_modules", "<rootDir>/../packages/api-client/node_modules"],
};
