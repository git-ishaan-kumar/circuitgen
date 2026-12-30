# CircuitGen documentation site

## Local preview

```sh
cd website
npm install
npm start
```

Open the local URL printed by Docusaurus. To preview the production build, run `npm run build` followed by `npm run serve`.

## Translating the docs

English pages keep the `/circuitgen/docs/` URL prefix. Spanish (`es`), Simplified Chinese (`zh-CN`), French (`fr`), and Brazilian Portuguese (`pt-BR`) use `/circuitgen/<locale>/docs/`.

- Copy the page from `docs/` to `i18n/<locale>/docusaurus-plugin-content-docs/current/` and keep its relative path and filename. Leave a page out of that directory until it is translated. Docusaurus serves the English source on the localized route in the meantime.
- In a translated page, link to other docs using paths from the docs content root. For example, use `/exports.md#export-a-circuit` instead of `./exports.md#export-a-circuit`. Docusaurus can then resolve the link even if the target has no translation yet.
- Keep explicit heading IDs, commands, and API names unchanged. Preserve IDs referenced by links when translating a heading.
- Site-specific navigation strings go in `i18n/<locale>/docusaurus-theme-classic/navbar.json`. To generate the other translation catalogs, run `npm run write-translations -- --locale <locale>`.

Use `npm start -- --locale pt-BR` to preview one language while editing. `npm run build` checks the localized routes and language links in the output. Run `npm run serve` to try the language selector across locales, or `npm run test:i18n` to repeat the checks on the existing build. GitHub Pages publishes the same `build/` directory, which contains all locales.
