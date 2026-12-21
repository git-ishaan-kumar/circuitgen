import React, {type ReactNode} from 'react';
import clsx from 'clsx';
import Link from '@docusaurus/Link';
import {HtmlClassNameProvider, PageMetadata, ThemeClassNames} from '@docusaurus/theme-common';
import {useBlogMetadata} from '@docusaurus/plugin-content-blog/client';
import type {Props as TagProps} from '@theme/BlogTagsPostsPage';
import type {Props as AuthorProps} from '@theme/Blog/Pages/BlogAuthorsPostsPage';
import Author from '@theme/Blog/Components/Author';
import BlogLayout from '@theme/BlogLayout';
import BlogListPaginator from '@theme/BlogListPaginator';
import BlogPostItems from '@theme/BlogPostItems';
import SearchMetadata from '@theme/SearchMetadata';
import Unlisted from '@theme/ContentVisibility/Unlisted';
import styles from './styles.module.css';

type Props = Pick<TagProps, 'sidebar' | 'items' | 'listMetadata'> & {
  name: string;
  description: string;
  children: ReactNode;
  kind: 'author' | 'tag';
};

function Results({kind, name, description, sidebar, items, listMetadata, children}: Props) {
  const isTag = kind === 'tag';
  const page = listMetadata.page > 1 ? ` · Page ${listMetadata.page}` : '';
  const title = `${name}${page} | CircuitGen Blog`;
  return (
    <HtmlClassNameProvider className={clsx(ThemeClassNames.wrapper.blogPages,
      isTag ? ThemeClassNames.page.blogTagPostListPage : ThemeClassNames.page.blogAuthorsPostsPage)}>
      <PageMetadata description={description}>
        <title>{title}</title>
        <meta property="og:title" content={title} />
      </PageMetadata>
      <SearchMetadata tag={isTag ? 'blog_tags_posts' : 'blog_authors_posts'} />
      <BlogLayout sidebar={sidebar}>
        <header>{children}</header>
        <BlogPostItems items={items} />
        <BlogListPaginator metadata={listMetadata} />
      </BlogLayout>
    </HtmlClassNameProvider>
  );
}

export function TagResults({tag, ...props}: TagProps) {
  return (
    <Results {...props} kind="tag" name={tag.label}
      description={tag.description ?? `CircuitGen articles tagged with ${tag.label}.`}>
      {tag.unlisted && <Unlisted />}
      <h1>{tag.label}</h1>
      <div className={styles.metadata}>
        {tag.count} {tag.count === 1 ? 'article' : 'articles'} · <Link to={tag.allTagsPath}>All tags</Link>
      </div>
      {tag.description && <p>{tag.description}</p>}
    </Results>
  );
}

export function AuthorResults({author, ...props}: AuthorProps) {
  const {authorsListPath} = useBlogMetadata();
  return (
    <Results {...props} kind="author" name={author.name ?? author.key}
      description={author.description ?? `Articles by ${author.name} on the CircuitGen blog.`}>
      <Author as="h1" author={author} />
      <div className={styles.metadata}>
        {author.count} {author.count === 1 ? 'article' : 'articles'} · <Link to={authorsListPath}>All authors</Link>
      </div>
    </Results>
  );
}
