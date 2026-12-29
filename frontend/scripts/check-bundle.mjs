// ==========================================
// CORESTORE SUPPORT v0.7
// No secret in the browser bundle (AT-27, SEC-05)
// ==========================================
//
// Everything in dist/ is sent to every visitor's
// browser. This reads the built files and fails if
// any of them holds something that must stay on
// the server:
//
//   * a secret key in a known format (Supabase
//     secret, OpenAI, Resend, webhook, private key),
//     or a Supabase key that grants the service role;
//   * the value of any secret in backend/.env, when
//     that file is present;
//   * a VITE_ setting other than the four the
//     frontend is meant to read. Vite copies every
//     VITE_ setting into the bundle.
//
// Run after a build:   npm run check:bundle
// Another folder:      node scripts/check-bundle.mjs <folder>

import fs from "node:fs";
import path from "node:path";

import { fileURLToPath } from "node:url";

const root = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

const target = path.resolve(process.argv[2] ?? path.join(root, "dist"));

const TEXT_FILES = /\.(js|mjs|css|html|json|map|txt|svg)$/i;

const ALLOWED_SETTINGS = [
  "VITE_API_URL",
  "VITE_SUPABASE_URL",
  "VITE_SUPABASE_PUBLISHABLE_KEY",
  // "on" offers the development-token sign-in away
  // from localhost. Not a secret; leave it unset in
  // a public deployment.
  "VITE_DEV_TOKEN_SIGNIN",
];

const SECRET_FORMATS = [
  ["a Supabase secret key", /\bsb_secret_[A-Za-z0-9_-]{8,}/],
  ["an OpenAI key", /\bsk-[A-Za-z0-9_-]{20,}/],
  ["a Resend key", /\bre_[A-Za-z0-9]{20,}/],
  ["a webhook signing secret", /\bwhsec_[A-Za-z0-9+/=]{16,}/],
  ["a private key", /-----BEGIN [A-Z ]*PRIVATE KEY-----/],
];

// Settings in backend/.env whose values must never
// reach a browser.
const SERVER_ONLY = /SECRET|TOKEN|API_KEY|PASSWORD/;

const problems = [];

function listFiles(folder) {

  return fs.readdirSync(folder, { withFileTypes: true }).flatMap(
    (entry) => {

      const full = path.join(folder, entry.name);

      return entry.isDirectory() ? listFiles(full) : [full];

    }
  );

}

// A signed Supabase key says which role it grants.
function grantsServiceRole(token) {

  try {

    const payload = JSON.parse(
      Buffer.from(token.split(".")[1], "base64url").toString("utf8")
    );

    return payload.role === "service_role";

  } catch {

    return false;

  }

}

function serverSecrets() {

  const file = path.join(root, "..", "backend", ".env");

  if (!fs.existsSync(file)) return [];

  return fs
    .readFileSync(file, "utf8")
    .split(/\r?\n/)
    .map((line) => line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/))
    .filter(Boolean)
    .map(([, name, raw]) => [
      name,
      raw.trim().replace(/^(['"])(.*)\1$/, "$2"),
    ])
    .filter(
      ([name, value]) =>
        SERVER_ONLY.test(name) &&
        !name.includes("PUBLISHABLE") &&
        value.length >= 12
    );

}

if (!fs.existsSync(target)) {

  console.error(`Nothing to check: ${target} does not exist. Build first.`);

  process.exit(2);

}

const secrets = serverSecrets();

const files = listFiles(target).filter((file) => TEXT_FILES.test(file));

for (const file of files) {

  const text = fs.readFileSync(file, "utf8");

  const name = path.relative(target, file);

  for (const [what, pattern] of SECRET_FORMATS) {

    if (pattern.test(text)) {
      problems.push(`${name}: holds what looks like ${what}.`);
    }

  }

  for (const token of text.match(
    /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g
  ) ?? []) {

    if (grantsServiceRole(token)) {

      problems.push(
        `${name}: holds a Supabase key that grants the service role.`
      );

    }

  }

  // Names only: a value is never printed.
  for (const [setting, value] of secrets) {

    if (text.includes(value)) {

      problems.push(
        `${name}: holds the value of ${setting} from backend/.env.`
      );

    }

  }

}

// Settings the frontend's own code reads.
const sourceFolder = path.join(root, "src");

if (fs.existsSync(sourceFolder)) {

  for (const file of listFiles(sourceFolder)) {

    const text = fs.readFileSync(file, "utf8");

    for (const [, setting] of text.matchAll(
      /import\.meta\.env\.(VITE_[A-Z0-9_]+)/g
    )) {

      if (!ALLOWED_SETTINGS.includes(setting)) {

        problems.push(
          `${path.relative(root, file)}: reads ${setting}, which ` +
          "is not on the list of settings a browser may see."
        );

      }

    }

  }

}

// Settings present when the bundle is built.
for (const setting of Object.keys(process.env)) {

  if (setting.startsWith("VITE_") && !ALLOWED_SETTINGS.includes(setting)) {

    problems.push(
      `${setting} is set. Vite copies every VITE_ setting into the ` +
      "bundle: rename it or remove it."
    );

  }

}

if (problems.length) {

  console.error("The browser bundle is not safe to publish:");

  for (const problem of [...new Set(problems)]) {
    console.error(`  - ${problem}`);
  }

  process.exit(1);

}

console.log(
  `Checked ${files.length} built files` +
  (secrets.length
    ? ` against ${secrets.length} server-only settings`
    : "") +
  ": no secrets found."
);
