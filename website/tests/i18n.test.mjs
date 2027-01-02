import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {readFile} from 'node:fs/promises';
import test from 'node:test';

const locales = ['en', 'es', 'zh-CN', 'fr', 'pt-BR'];
const site = 'https://ishaan-kumar0.github.io/circuitgen/';
const routes = ['docs/getting-started', 'docs/1.3.0/getting-started'];

function localizedRoute(locale, route) {
  return locale === 'en' ? route : `${locale}/${route}`;
}

for (const route of routes) {
  for (const locale of locales) {
    test(`${locale} keeps the language selector on ${route}`, async () => {
      const localized = localizedRoute(locale, route);
      const html = await readFile(new URL(`../build/${localized}.html`, import.meta.url), 'utf8');
      assert.match(html, new RegExp(`<html\\b[^>]*\\blang="${locale}"`));

      const links = html.match(/<link\b[^>]+>/g) ?? [];
      assert.ok(links.some((link) => link.includes('rel="canonical"') &&
        link.includes(`href="${site}${localized}"`)), 'canonical URL must use the GitHub Pages base path');

      const anchors = html.match(/<a\b[^>]+>/g) ?? [];
      for (const target of locales) {
        const href = `/circuitgen/${localizedRoute(target, route)}`;
        assert.ok(anchors.some((anchor) => anchor.includes(`lang="${target}"`) &&
          anchor.includes(`href="${href}"`)), `missing language link to ${href}`);
      }
    });
  }
}

test('untranslated Getting Started pages show the English content', async () => {
  for (const locale of locales.slice(1)) {
    const translation = new URL(
      `../i18n/${locale}/docusaurus-plugin-content-docs/current/getting-started.md`,
      import.meta.url,
    );
    if (existsSync(translation)) continue;

    const page = new URL(`../build/${locale}/docs/getting-started.html`, import.meta.url);
    const html = await readFile(page, 'utf8');
    assert.match(html, /<h1>Getting Started<\/h1>/, `${locale} should show the English page heading`);
    assert.match(html, /Use the desktop app for interactive work/, `${locale} should show the English page body`);
  }
});
