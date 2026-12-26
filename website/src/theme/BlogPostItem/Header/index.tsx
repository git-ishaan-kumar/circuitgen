import React from 'react';
import {useBlogPost} from '@docusaurus/plugin-content-blog/client';
import Link from '@docusaurus/Link';
import {useLocation} from '@docusaurus/router';
import useBaseUrl from '@docusaurus/useBaseUrl';
import {useDateTimeFormat} from '@docusaurus/theme-common/internal';
import Author from '@theme/Blog/Components/Author';
import TOCCollapsible from '@theme/TOCCollapsible';
import BlogPin from '@site/src/components/BlogPin';
import {isPinnedPost} from '@site/src/data/blogPins';
import styles from './styles.module.css';

export default function Header() {
  const {metadata, toc, isBlogPostPage} = useBlogPost();
  const {pathname} = useLocation();
  const blogRoot = useBaseUrl('/blog');
  const isBlogRoot = pathname.replace(/\/$/, '') === blogRoot;
  const {title, permalink, authors, frontMatter, date, readingTime} = metadata;
  const summary = frontMatter.tldr as {label: string; text: string}[] | undefined;
  const formatDate = useDateTimeFormat({
    day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
  });
  // Docusaurus estimates at 200 wpm. The docs' median implied rates are about 230–380 wpm.
  const words = (readingTime ?? 0) * 200;
  const lower = Math.max(1, Math.round(words / 380));
  const upper = Math.max(lower + 1, Math.round(words / 230));
  const byline = (
    <div className={styles.byline}>
      {authors.map(author => (
        <Author key={author.name} author={author} />
      ))}
    </div>
  );
  return (
    <header className={styles.header}>
      {isBlogPostPage ? <h1>{title}</h1> : (
        <h2 className={styles.title}><Link to={permalink}
          className={isPinnedPost(permalink) ? styles.pinnedTitle : undefined}>
          <span>{title}</span>{isPinnedPost(permalink) && <BlogPin />}
        </Link></h2>
      )}
      <div className={styles.date}>
        <time dateTime={date}>{formatDate.format(new Date(date))}</time>
        {isBlogRoot && words > 0 && ` · ${lower}–${upper} min read`}
      </div>
      {isBlogPostPage && byline}
      {!isBlogRoot && words > 0 && (
        <div className="docs-reading-time">
          <strong>Estimated read</strong>
          <span>~{lower}–{upper} min</span>
        </div>
      )}
      {!isBlogPostPage && byline}
      {isBlogPostPage && summary && (
        <div className="docs-tldr">
          <strong>TL;DR</strong>
          <ul>
            {summary.map(({label, text}) => (
              <li key={label}>
                <strong>{label}:</strong>{' '}
                {text.split('`').map((part, i) => i % 2 ? <code key={i}>{part}</code> : part)}
              </li>
            ))}
          </ul>
        </div>
      )}
      {isBlogPostPage && !frontMatter.hide_table_of_contents && toc.length > 0 && (
        <TOCCollapsible className={styles.contents} toc={toc}
          minHeadingLevel={frontMatter.toc_min_heading_level}
          maxHeadingLevel={frontMatter.toc_max_heading_level} />
      )}
    </header>
  );
}
