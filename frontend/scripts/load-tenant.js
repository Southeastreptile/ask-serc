// Copies one rescue's settings and images into the frontend before start, build and test.
// Pick the rescue with TENANT=<folder under tenants/> (default: serc).
const fs = require("fs");
const path = require("path");

const tenant = process.env.TENANT || "serc";
if (!/^[a-z0-9][a-z0-9-]*$/.test(tenant)) {
  throw new Error(`Invalid TENANT: ${tenant}`);
}

const source = path.resolve(__dirname, "../../tenants", tenant);
const config = JSON.parse(fs.readFileSync(path.join(source, "tenant.json"), "utf8"));
for (const key of ["app_title", "organization", "ambassador", "assistant", "ui", "theme"]) {
  if (!config[key]) throw new Error(`tenants/${tenant}/tenant.json is missing "${key}"`);
}

fs.writeFileSync(
  path.resolve(__dirname, "../src/tenant.generated.json"),
  JSON.stringify(config, null, 2) + "\n"
);

const images = path.resolve(__dirname, "../public/tenant");
fs.rmSync(images, { recursive: true, force: true });
fs.cpSync(path.join(source, "images"), images, { recursive: true });

console.log(`Using tenant "${tenant}" (${config.organization.name})`);
