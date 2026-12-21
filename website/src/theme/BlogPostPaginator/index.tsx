import React from 'react';
import Link from '@docusaurus/Link';
import PaginatorNavLink from '@theme/PaginatorNavLink';
import type {Props} from '@theme/BlogPostPaginator';

export default function BlogPostPaginator({prevItem, nextItem}: Props) {
  return (
    <>
      <nav className="pagination-nav margin-vert--lg" aria-label="Article navigation">
        {prevItem && <PaginatorNavLink {...prevItem} subLabel="Previous post" />}
        {nextItem && <PaginatorNavLink {...nextItem} subLabel="Next post" isNext />}
      </nav>
      <Link to="/blog">← Back to blog</Link>
    </>
  );
}
