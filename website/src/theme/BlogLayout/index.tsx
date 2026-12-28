import React from 'react';
import clsx from 'clsx';
import Layout from '@theme/Layout';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';
import {useLocation} from '@docusaurus/router';
import {useWindowSize} from '@docusaurus/theme-common';
import {groupBlogSidebarItemsByYear, useVisibleBlogSidebarItems} from '@docusaurus/plugin-content-blog/client';
import type {Props} from '@theme/BlogLayout';
import BlogPin from '@site/src/components/BlogPin';
import {isPinnedPost, pinRank} from '@site/src/data/blogPins';
import styles from './styles.module.css';

function Navigation({sidebar}: {sidebar: NonNullable<Props['sidebar']>}) {
  const items = useVisibleBlogSidebarItems(sidebar.items);
  const root = useBaseUrl('/blog');
  const {pathname} = useLocation();
  const mobile = useWindowSize() === 'mobile';
  const current = pathname.replace(/\/$/, '');
  const pinned = items.filter(({permalink}) => isPinnedPost(permalink))
    .sort((a, b) => pinRank(a.permalink) - pinRank(b.permalink));
  const renderPost = ({permalink, title}: typeof items[number]) => (
    <li key={permalink} className="menu__list-item">
      <Link to={permalink} aria-current={current === permalink ? 'page' : undefined}
        className={clsx('menu__link', current === permalink && 'menu__link--active',
          isPinnedPost(permalink) && styles.pinnedLink)}>
        <span>{title}</span>{isPinnedPost(permalink) && <BlogPin />}
      </Link>
    </li>
  );
  const navigation = (
    <nav className={clsx('menu thin-scrollbar', styles.navigation)} aria-label="Blog">
      <h2 className={styles.heading}><Link to={root}>{sidebar.title}</Link></h2>
      {pinned.length > 0 && <ul className="menu__list">{pinned.map(renderPost)}</ul>}
      {groupBlogSidebarItemsByYear(items.filter(({permalink}) => !isPinnedPost(permalink))).map(([year, posts]) => (
        <section key={year}>
          <h3 className={styles.year}>{year}</h3>
          <ul className="menu__list">
            {posts.map(renderPost)}
          </ul>
        </section>
      ))}
      <div className={styles.browse}>
        <Link to="/blog/tags">All tags</Link>
        <Link to="/blog/authors">Authors</Link>
      </div>
    </nav>
  );
  return mobile ? (
    <details key={pathname} className={styles.mobile}>
      <summary>Blog navigation</summary>
      {navigation}
    </details>
  ) : <aside className={styles.sidebar}>{navigation}</aside>;
}

export default function BlogLayout({sidebar, toc, children, ...props}: Props) {
  const root = useBaseUrl('/blog');
  const darkIcon = useBaseUrl('/img/icon-dark.svg');
  const lightIcon = useBaseUrl('/img/icon-light.svg');
  return (
    <Layout {...props}>
      <header className={styles.brand}>
        <div className={styles.brandLockup}>
          <img className={styles.darkIcon} src={darkIcon} alt="" aria-hidden="true" />
          <img className={styles.lightIcon} src={lightIcon} alt="" aria-hidden="true" />
          <span className={styles.wordmark}>CircuitGen</span>
        </div>
        <p className={styles.tagline}>Generate circuit schematics from text descriptions or netlists.</p>
      </header>
      <div className={clsx(styles.frame, toc && styles.withToc)}>
        {sidebar && <Navigation sidebar={sidebar} />}
        <main>
          {children}
          {process.env.NODE_ENV === 'production' && (
            <nav className={styles.feeds} aria-label="Subscribe">
              Subscribe
              <a href={root + '/rss.xml'}>RSS</a>
              <a href={root + '/atom.xml'}>Atom</a>
            </nav>
          )}
        </main>
        {toc && <aside className={styles.contents} aria-label="On this page">{toc}</aside>}
      </div>
    </Layout>
  );
}
