const { getDefaultConfig } = require("expo/metro-config");
const path = require("path");

const projectRoot = __dirname;
const apiClientRoot = path.resolve(projectRoot, "../packages/api-client");

const config = getDefaultConfig(projectRoot);
config.watchFolders = [apiClientRoot];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(apiClientRoot, "node_modules"),
];
config.resolver.extraNodeModules = { "@tailormail/api-client": apiClientRoot };

module.exports = config;
