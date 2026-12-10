const fs = require("fs");
const path = require("path");

const distDir = path.join(__dirname, "..", "node_modules", "d3-format", "dist");
const filePath = path.join(distDir, "d3-format.js");
const outPath = path.join(distDir, "d3-format.mjs");

// Only patch if d3-format is installed without its ESM entry file.
if (fs.existsSync(outPath) || !fs.existsSync(filePath)) {
  process.exit(0);
}

const code = fs.readFileSync(filePath, "utf8");
const marker = "'use strict';";
const startIdx = code.indexOf(marker);
const endIdx = code.indexOf("exports.FormatSpecifier");
if (startIdx === -1 || endIdx === -1) {
  process.exit(0);
}

let body = code.substring(startIdx + marker.length, endIdx);
body = body.replace(/exports\.format\s*=\s*void 0;/, "");
body = body.replace(/exports\.formatPrefix\s*=\s*void 0;/, "");
body = body.replace(/exports\.format\s*=\s*locale\.format;/, "");
body = body.replace(/exports\.formatPrefix\s*=\s*locale\.formatPrefix;/, "");

const esm = `// Generated ESM shim for d3-format
${body}

function format(...args) { return locale.format(...args); }
function formatPrefix(...args) { return locale.formatPrefix(...args); }

export {
  FormatSpecifier,
  defaultLocale as formatDefaultLocale,
  formatLocale,
  formatSpecifier,
  precisionFixed,
  precisionPrefix,
  precisionRound,
  format,
  formatPrefix
};
`;

fs.writeFileSync(outPath, esm, "utf8");
console.log("Generated missing ESM shim:", outPath);
