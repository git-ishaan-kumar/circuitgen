import {copyFile, mkdir, readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {dirname, resolve} from 'node:path';

const websiteRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repositoryRoot = resolve(websiteRoot, '..');
const imageDirectory = resolve(websiteRoot, 'static', 'img');
const exampleDirectory = resolve(websiteRoot, 'static', 'examples');

await mkdir(imageDirectory, {recursive: true});
await mkdir(exampleDirectory, {recursive: true});

const catalog = JSON.parse(await readFile(
  resolve(repositoryRoot, 'src', 'circuitgen', 'desktop', 'examples', 'catalog.json'), 'utf8',
));
for (const {id, website} of catalog) {
  if (!website) continue;
  const name = id + '.json';
  await copyFile(resolve(repositoryRoot, 'examples', name), resolve(exampleDirectory, name));
}

for (const name of [
  'icon-dark.svg',
  'icon-light.svg',
  'example-dark.svg',
  'example-light.svg',
]) {
  await copyFile(resolve(repositoryRoot, 'assets', name), resolve(imageDirectory, name));
}

await copyFile(resolve(repositoryRoot, 'assets', 'icon-light.svg'),
                resolve(imageDirectory, 'favicon.svg'));
