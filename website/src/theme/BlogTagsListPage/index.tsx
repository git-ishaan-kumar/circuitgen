import React from 'react';
import {PageMetadata, HtmlClassNameProvider, ThemeClassNames} from '@docusaurus/theme-common';
import Link from '@docusaurus/Link';
import BlogLayout from '@theme/BlogLayout';
import SearchMetadata from '@theme/SearchMetadata';
import BlogTags from '@site/src/components/BlogTags';
import type {Props} from '@theme/BlogTagsListPage';
import styles from './styles.module.css';

export default function BlogTagsListPage({tags, sidebar}: Props) {
  return (
    <HtmlClassNameProvider className={[ThemeClassNames.wrapper.blogPages,
      ThemeClassNames.page.blogTagsListPage].join(' ')}>
      <PageMetadata title="Tags" description="Browse CircuitGen articles by topic." />
      <SearchMetadata tag="blog_tags_list" />
      <BlogLayout sidebar={sidebar}>
        <h1>Tags</h1>
        <div className={styles.topics}>
          <BlogTags tags={[...tags].sort((a, b) => a.label.localeCompare(b.label))} showCounts />
        </div>
        <Link to="/blog">← Back to blog</Link>
      </BlogLayout>
    </HtmlClassNameProvider>
  );
}
