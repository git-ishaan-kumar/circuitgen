import {copyFile, mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {dirname, resolve} from 'node:path';

const websiteRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repositoryRoot = resolve(websiteRoot, '..');
const imageDirectory = resolve(websiteRoot, 'static', 'img');
const exampleDirectory = resolve(websiteRoot, 'static', 'examples');

await mkdir(imageDirectory, {recursive: true});
await mkdir(exampleDirectory, {recursive: true});

for (const name of [
  'led.json', 'rc_low_pass.json', 'bridge_rectifier.json', 'transistor_switch.json',
  'wheatstone.json', 'noninverting_opamp.json', 'ne555.json', 'controller.json',
]) {
  await copyFile(resolve(repositoryRoot, 'examples', name), resolve(exampleDirectory, name));
}

for (const name of [
  'icon-dark.svg',
  'icon.svg',
  'example-dark.svg',
  'example-light.svg',
]) {
  await copyFile(resolve(repositoryRoot, 'assets', name), resolve(imageDirectory, name));
}

await copyFile(resolve(repositoryRoot, 'assets', 'banner-light.png'),
                resolve(imageDirectory, 'banner-light.png'));

await copyFile(resolve(repositoryRoot, 'assets', 'icon-light.svg'),
                resolve(imageDirectory, 'favicon.svg'));
