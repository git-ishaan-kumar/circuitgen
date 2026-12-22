import { access, cp, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const playground = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repository = path.resolve(playground, "..");
const publicDir = path.join(playground, "public");
const logo = path.join(repository, "assets", "icon.svg");
const exampleNames = [
  "led",
  "rc_low_pass",
  "bridge_rectifier",
  "transistor_switch",
  "wheatstone",
  "noninverting_opamp",
  "ne555",
  "controller",
];

const requiredSources = [
  ...exampleNames.flatMap((name) => [
    path.join(repository, "examples", `${name}.json`),
    path.join(repository, "website", "static", "img", `${name}-light.svg`),
  ]),
  logo,
  path.join(repository, "website", "static", "img", "favicon.ico"),
];
await Promise.all(requiredSources.map((source) => access(source)));

await mkdir(path.join(publicDir, "examples"), { recursive: true });
await mkdir(path.join(publicDir, "schematics"), { recursive: true });
for (const name of exampleNames) {
  await cp(path.join(repository, "examples", `${name}.json`), path.join(publicDir, "examples", `${name}.json`));
  await cp(path.join(repository, "website", "static", "img", `${name}-light.svg`), path.join(publicDir, "schematics", `${name}.svg`));
}
await cp(logo, path.join(publicDir, "circuitgen-mark.svg"));
await cp(path.join(repository, "website", "static", "img", "favicon.ico"), path.join(publicDir, "favicon.ico"));
