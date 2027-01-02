import { access, cp, mkdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const playground = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repository = path.resolve(playground, "..");
const publicDir = path.join(playground, "public");
const logoLight = path.join(repository, "assets", "icon-light.svg");
const logoDark = path.join(repository, "assets", "icon-dark.svg");
const ogImage = path.join(repository, "assets", "og-image.png");
const desktopExamples = path.join(repository, "src", "circuitgen", "desktop", "examples");
const catalog = JSON.parse(await readFile(path.join(desktopExamples, "catalog.json"), "utf8"));
const exampleNames = catalog.map(({ id }) => id);

if (process.argv.includes("--desktop-only")) {
  for (const name of exampleNames) {
    await cp(path.join(repository, "examples", `${name}.json`), path.join(desktopExamples, `${name}.json`));
    await cp(path.join(repository, "website", "static", "img", `${name}-light.svg`),
      path.join(desktopExamples, `${name}.svg`));
  }
  process.exit(0);
}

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
