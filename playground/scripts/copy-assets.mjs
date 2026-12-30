import { access, cp, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const playground = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repository = path.resolve(playground, "..");
const publicDir = path.join(playground, "public");
const logoLight = path.join(repository, "assets", "icon-light.svg");
const logoDark = path.join(repository, "assets", "icon-dark.svg");
const ogImage = path.join(repository, "assets", "og-image.png");
const exampleNames = [
  "led",
  "voltage_divider",
  "rc_low_pass",
  "bridge_rectifier",
  "transistor_switch",
  "wheatstone",
  "noninverting_opamp",
  "ne555",
  "controller",
  "erc_issues",
];

const requiredSources = [
  ...exampleNames.flatMap((name) => [
    path.join(repository, "examples", `${name}.json`),
    path.join(repository, "website", "static", "img", `${name}-light.svg`),
  ]),
  logoLight,
  logoDark,
  ogImage,
  path.join(repository, "website", "static", "img", "favicon.ico"),
];
await Promise.all(requiredSources.map((source) => access(source)));

await mkdir(path.join(publicDir, "examples"), { recursive: true });
await mkdir(path.join(publicDir, "schematics"), { recursive: true });
for (const name of exampleNames) {
  await cp(path.join(repository, "examples", `${name}.json`), path.join(publicDir, "examples", `${name}.json`));
  await cp(path.join(repository, "website", "static", "img", `${name}-light.svg`), path.join(publicDir, "schematics", `${name}.svg`));
}
await cp(logoLight, path.join(publicDir, "circuitgen-mark-light.svg"));
await cp(logoDark, path.join(publicDir, "circuitgen-mark-dark.svg"));
await cp(ogImage, path.join(publicDir, "og-image.png"));
await cp(path.join(repository, "website", "static", "img", "favicon.ico"), path.join(publicDir, "favicon.ico"));
