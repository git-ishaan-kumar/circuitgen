
import {themes as prismThemes} from 'prism-react-renderer';
import type {PrismTheme} from 'prism-react-renderer';
import googleGtag from '@docusaurus/plugin-google-gtag';
import type {Config} from '@docusaurus/types';
import type * as Preset from '@docusaurus/preset-classic';
import {pinRank} from './src/data/blogPins';

const githubDark: PrismTheme = {
  plain: {color: '#e6edf3', backgroundColor: '#0d1117'},
  styles: [
    {types: ['comment', 'prolog', 'doctype', 'cdata'], style: {color: '#8b949e', fontStyle: 'italic'}},
    {types: ['namespace'], style: {opacity: 0.7}},
    {types: ['string', 'attr-value', 'char', 'inserted'], style: {color: '#a5d6ff'}},
    {types: ['punctuation', 'operator'], style: {color: '#e6edf3'}},
    {types: ['entity', 'url', 'symbol', 'number', 'boolean', 'variable', 'constant', 'property', 'regex'], style: {color: '#79c0ff'}},
    {types: ['atrule', 'keyword', 'attr-name', 'selector'], style: {color: '#ff7b72'}},
    {types: ['function', 'function-variable', 'class-name'], style: {color: '#d2a8ff'}},
    {types: ['tag', 'deleted'], style: {color: '#ffa198'}},
  ],
};

const config: Config = {
  title: 'CircuitGen',
  tagline: 'Generate circuit schematics from text descriptions or netlists.',
  favicon: 'img/favicon.ico',
  headTags: [
    {
      tagName: 'link',
      attributes: {
        rel: 'describedby',
        href: '/circuitgen/llms.txt',
      },
    },
    {
      tagName: 'meta',
      attributes: {property: 'og:site_name', content: 'CircuitGen'},
    },
    {
      tagName: 'script',
      attributes: {type: 'application/ld+json'},
      innerHTML: JSON.stringify({
        '@context': 'https://schema.org',
        '@graph': [
          {
            '@type': 'WebSite',
            '@id': 'https://ishaan-kumar0.github.io/circuitgen/#website',
            name: 'CircuitGen',
            url: 'https://ishaan-kumar0.github.io/circuitgen/',
            description: 'Documentation for CircuitGen, a Python library and CLI for generating circuit schematics from text descriptions or JSON netlists.',
            inLanguage: 'en',
          },
          {
            '@type': 'SoftwareApplication',
            '@id': 'https://ishaan-kumar0.github.io/circuitgen/#software',
            name: 'CircuitGen',
            url: 'https://ishaan-kumar0.github.io/circuitgen/',
            description: 'A Python library and CLI that turns AI-generated or supplied JSON netlists into schematics using local validation, component placement, and wire routing.',
            applicationCategory: 'DeveloperApplication',
            operatingSystem: 'Cross-platform',
            softwareRequirements: 'Python 3.10 or newer',
            downloadUrl: 'https://pypi.org/project/circuitgen/',
            featureList: [
              'Generate netlists from circuit descriptions with a configured AI provider',
              'Validate, place, route, and render supplied netlists offline',
              'Export schematics as SVG, PNG, or PDF',
            ],
            isPartOf: {'@id': 'https://ishaan-kumar0.github.io/circuitgen/#website'},
          },
          {
            '@type': 'SoftwareSourceCode',
            '@id': 'https://github.com/ishaan-kumar0/circuitgen#source',
            name: 'CircuitGen source code',
            codeRepository: 'https://github.com/ishaan-kumar0/circuitgen',
            programmingLanguage: 'Python',
            runtimePlatform: 'Python 3.10 or newer',
            license: 'https://github.com/ishaan-kumar0/circuitgen/blob/main/LICENSE',
            targetProduct: {'@id': 'https://ishaan-kumar0.github.io/circuitgen/#software'},
          },
        ],
      }),
    },
    {
      tagName: 'link',
      attributes: {
        rel: 'icon',
        type: 'image/png',
        sizes: '96x96',
        href: '/circuitgen/img/favicon.png',
      },
    },
  ],
  url: 'https://ishaan-kumar0.github.io',
  baseUrl: '/circuitgen/',
  organizationName: 'ishaan-kumar0',
  projectName: 'circuitgen',
  trailingSlash: false,
  onBrokenLinks: 'throw',
  i18n: {
    defaultLocale: 'en',
    locales: ['en', 'es', 'zh-CN', 'fr', 'pt-BR'],
    localeConfigs: {
      'zh-CN': {label: '简体中文'},
      'pt-BR': {label: 'Português (Brasil)'},
    },
  },
  plugins: [
    function analytics(context) {
      // Keep Docusaurus's production-only initialization and initial page view.
      // Replace its unguarded route listener so unavailable analytics cannot break navigation.
      const plugin = googleGtag(context, {
        trackingID: ['G-M34S539HW3'],
        anonymizeIP: true,
      });
      return plugin && {
        ...plugin,
        getClientModules: () => [require.resolve('./src/analytics.mjs')],
      };
    },
  ],
  presets: [
    [
      'classic',
      {
        docs: {
          routeBasePath: 'docs',
          sidebarPath: './sidebars.ts',
          editUrl: 'https://github.com/ishaan-kumar0/circuitgen/edit/main/website/',
          editLocalizedFiles: true,
          lastVersion: 'current',
          versions: {
            current: {label: '1.4.1'},
          },
        },
        sitemap: {
          filename: 'sitemap.xml',
          ignorePatterns: ['**/search'],
        },
        blog: {
          blogTitle: 'Blog',
          blogDescription: 'Notes on drawing schematics with Python, working with netlists and building CircuitGen.',
          blogTagsListComponent: '@site/src/theme/BlogTagsListPage',
          blogTagsPostsComponent: '@site/src/theme/BlogTagsPostsPage',
          blogAuthorsPostsComponent: '@site/src/theme/Blog/Pages/BlogAuthorsPostsPage',
          blogSidebarCount: 'ALL',
          blogSidebarTitle: 'Blog',
          processBlogPosts: async ({blogPosts}) => [...blogPosts].sort(
            (a, b) => pinRank(a.metadata.permalink) - pinRank(b.metadata.permalink),
          ),
          showReadingTime: true,
          feedOptions: {type: ['rss', 'atom']},
        },
        theme: {
          customCss: './src/css/custom.css',
        },
      } satisfies Preset.Options,
    ],
  ],
  themes: [
    [
      require.resolve('@easyops-cn/docusaurus-search-local'),
      {
        hashed: 'filename',
        indexDocs: true,
        indexBlog: true,
        ignoreFiles: ['blog/archive', 'blog/authors'],
        indexPages: true,
        language: ['en'],
        removeDefaultStopWordFilter: true,
        searchBarPosition: 'right',
      },
    ],
  ],
  themeConfig: {
    image: 'img/banner-light.png',
    metadata: [
      // Page-level metadata can override this default for blog articles.
      {property: 'og:type', content: 'website'},
      {
        name: 'keywords',
        content: 'CircuitGen, Python circuit schematic generator, automatic circuit layout and routing, AI schematic generation, netlist-to-schematic conversion, circuit schematics, electronics',
      },
    ],
    colorMode: {
      defaultMode: 'dark',
      respectPrefersColorScheme: false,
    },
    navbar: {
      title: 'CircuitGen',
      logo: {
        alt: 'CircuitGen',
        src: 'img/icon-light.svg',
        srcDark: 'img/icon-dark.svg',
      },
      items: [
        {type: 'docsVersionDropdown', position: 'right'},
        {to: '/docs/getting-started', label: 'Docs', position: 'right'},
        {to: '/api', label: 'API', position: 'right'},
        {to: '/download', label: 'Download', position: 'right'},
        {to: '/blog', label: 'Blog', position: 'right'},
        {href: 'https://circuitgen.vercel.app/playground', label: 'Playground', position: 'right'},
        {to: '/help', label: 'Help', position: 'right'},
        {type: 'localeDropdown', position: 'right'},
        {
          type: 'html',
          position: 'right',
          value: '<a class="navbar__link circuitgen-github" href="https://github.com/ishaan-kumar0/circuitgen" aria-label="CircuitGen on GitHub" title="GitHub"><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61-.546-1.387-1.333-1.757-1.333-1.757-1.09-.745.083-.73.083-.73 1.205.084 1.84 1.238 1.84 1.238 1.07 1.835 2.807 1.305 3.492.998.108-.776.42-1.305.763-1.605-2.665-.3-5.467-1.334-5.467-5.931 0-1.31.468-2.381 1.235-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.323 3.3 1.23a11.5 11.5 0 0 1 3.003-.404c1.02.005 2.047.138 3.003.404 2.29-1.553 3.296-1.23 3.296-1.23.655 1.652.244 2.873.12 3.176.77.84 1.233 1.911 1.233 3.221 0 4.61-2.807 5.628-5.48 5.921.43.372.814 1.102.814 2.222 0 1.604-.015 2.896-.015 3.286 0 .322.216.694.825.576C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/></svg></a>',
        },
      ],
    },
    prism: {
      theme: prismThemes.github,
      darkTheme: githubDark,
    },
  } satisfies Preset.ThemeConfig,
};

export default config;
