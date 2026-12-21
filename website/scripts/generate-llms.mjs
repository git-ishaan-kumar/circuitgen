import {readFile, readdir, writeFile} from 'node:fs/promises';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const websiteRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const buildRoot = join(websiteRoot, 'build');
const docsRoot = join(websiteRoot, 'docs');
const blogRoot = join(websiteRoot, 'blog');
const apiSource = join(websiteRoot, 'src', 'pages', 'api.mdx');

const indexHtml = await readFile(join(buildRoot, 'index.html'), 'utf8');
const canonical = indexHtml.match(/<link[^>]+rel="canonical"[^>]+href="([^"]+)"/i)?.[1];
if (!canonical) {
  throw new Error('Cannot generate llms files: the built home page has no canonical URL.');
}
const siteRoot = new URL(canonical);
if (!siteRoot.pathname.endsWith('/')) siteRoot.pathname += '/';

function pageUrl(route) {
  return new URL(route, siteRoot).href;
}

function parseFrontmatter(source, filename) {
  source = source.replace(/^\uFEFF/, '');
  const match = source.match(/^---\s*\r?\n([\s\S]*?)\r?\n---\s*\r?\n?/);
  if (!match) throw new Error(`Missing front matter in ${filename}`);
  const field = (name) => {
    const value = match[1].match(new RegExp(`^${name}:\\s*(?:"([^"]*)"|'([^']*)'|(.*))$`, 'm'));
    return value?.[1] ?? value?.[2] ?? value?.[3]?.trim();
  };
  const title = field('title');
  const description = field('description');
  if (!title || !description) throw new Error(`Missing title or description in ${filename}`);
  return {title, description, slug: field('slug'), body: source.slice(match[0].length)};
}

function decodeEntities(text) {
  const named = {amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' '};
  return text.replace(/&(#x[\da-f]+|#\d+|[a-z]+);/gi, (entity, name) => {
    if (name[0] === '#') {
      const code = name[1].toLowerCase() === 'x'
        ? Number.parseInt(name.slice(2), 16)
        : Number.parseInt(name.slice(1), 10);
      return Number.isFinite(code) ? String.fromCodePoint(code) : entity;
    }
    return named[name.toLowerCase()] ?? entity;
  });
}

function cleanMdx(source, sourceUrl) {
  const codeBlocks = [];
  let text = source.replace(/```[^\r\n]*\r?\n[\s\S]*?```/g, (block) => {
    const marker = `\u0000CODE${codeBlocks.length}\u0000`;
    codeBlocks.push(block);
    return marker;
  });

  text = text
    .replace(/^import\s+.+;\s*$/gm, '')
    .replace(/<!--[\s\S]*?-->/g, '')
    .replace(/<div className="docs-reading-time">[\s\S]*?<\/div>/gi, '')
    .replace(/^#\s+.+\r?\n/gm, '')
    .replace(/<br\s*\/?\s*>/gi, ' / ')
    .replace(/<(?:td|th)\b[^>]*>/gi, '')
    .replace(/<\/(?:td|th)>/gi, ' | ')
    .replace(/<tr\b[^>]*>/gi, '\n| ')
    .replace(/<\/tr>/gi, '')
    .replace(/<\/?[A-Za-z][A-Za-z0-9_.:-]*\b[^>]*>/g, '')
    .replace(/\|[ \t]*\|/g, '|')
    .replace(/\]\((\/[^)]+)\)/g, (_match, path) => `](${new URL(path.slice(1), siteRoot).href})`)
    .replace(/\]\(([^:/#][^)]*\.mdx?(?:#[^)]*)?)\)/g, (_match, path) => {
      const target = new URL(path, sourceUrl);
      target.pathname = target.pathname.replace(/\.mdx?$/, '');
      return `](${target.href})`;
    });

  text = decodeEntities(text);
  codeBlocks.forEach((block, index) => {
    text = text.replace(`\u0000CODE${index}\u0000`, block);
  });
  return text
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n[ \t]*\n(?=[ \t]*\|)/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

const docNames = (await readdir(docsRoot)).filter((name) => name.endsWith('.md')).sort();
const pages = [];
for (const filename of docNames) {
  const source = await readFile(join(docsRoot, filename), 'utf8');
  const metadata = parseFrontmatter(source, filename);
  pages.push({
    ...metadata,
    url: pageUrl(`docs/${filename.slice(0, -3)}`),
    filename,
  });
}

const apiText = await readFile(apiSource, 'utf8');
pages.push({...parseFrontmatter(apiText, 'src/pages/api.mdx'), url: pageUrl('api'), filename: 'api.mdx'});

// The production sitemap excludes drafts and unlisted pages.
const sitemap = await readFile(join(buildRoot, 'sitemap.xml'), 'utf8');
const posts = [];
for (const filename of (await readdir(blogRoot)).filter((name) => name.endsWith('.md')).sort()) {
  const post = parseFrontmatter(await readFile(join(blogRoot, filename), 'utf8'), filename);
  if (!post.slug) throw new Error(`Missing blog slug in ${filename}`);
  const url = pageUrl(`blog/${post.slug}`);
  if (sitemap.includes(`<loc>${url}</loc>`)) posts.push({...post, url});
}

const llms = [
  '# CircuitGen',
  '',
  '> CircuitGen is a Python library and command-line tool for turning circuit descriptions or JSON netlists into schematics.',
  '',
  'AI providers can draft netlists from text. CircuitGen locally validates, places, routes, and renders them; supplied netlists can be checked and rendered offline.',
  '',
  'Install with `python -m pip install circuitgen`.',
  '',
  '## Documentation',
  '',
  ...pages.map((page) => `- [${page.title}](${page.url}): ${page.description}`),
  `- [Help](${pageUrl('help')}): Troubleshooting, quick references, and support links.`,
  '',
  '## Blog',
  '',
  ...posts.map((post) => `- [${post.title}](${post.url}): ${post.description}`),
  '',
  '## Full documentation',
  '',
  `- [llms-full.txt](${pageUrl('llms-full.txt')}): Combined public documentation generated from the documentation sources during the site build.`,
  '',
  '## Project resources',
  '',
  '- [CircuitGen Playground](https://circuitgen.vercel.app/playground): Browser-based JSON netlist editor and schematic renderer with appearance customization and SVG, PNG, PDF, and JSON downloads. Netlist rendering needs no installation or API key.',
  '- [GitHub repository](https://github.com/git-ishaan-kumar/circuitgen): Source code, releases, and issue tracker.',
  '- [PyPI project](https://pypi.org/project/circuitgen/): Package information and published distributions.',
  '- [MIT License](https://github.com/git-ishaan-kumar/circuitgen/blob/main/LICENSE).',
  '',
].join('\n');

const full = [
  '# CircuitGen full documentation',
  '',
  '> Generated from the public documentation sources during the Docusaurus production build. See llms.txt for a linked index.',
  '',
  ...[...pages, ...posts].map((page) => [
    `## ${page.title}`,
    '',
    `Source: ${page.url}`,
    '',
    cleanMdx(page.body, page.url),
    '',
  ].join('\n')),
  '## Project resources',
  '',
  '- CircuitGen Playground: https://circuitgen.vercel.app/playground',
  '- GitHub repository: https://github.com/git-ishaan-kumar/circuitgen',
  '- PyPI package: https://pypi.org/project/circuitgen/',
  '- License: https://github.com/git-ishaan-kumar/circuitgen/blob/main/LICENSE',
  '',
].join('\n');

await writeFile(join(buildRoot, 'llms.txt'), llms, 'utf8');
await writeFile(join(buildRoot, 'llms-full.txt'), full, 'utf8');
