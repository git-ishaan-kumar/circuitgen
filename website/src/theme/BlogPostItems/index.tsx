import React, {Fragment, type ReactNode} from 'react';
import {useLocation} from '@docusaurus/router';
import useBaseUrl from '@docusaurus/useBaseUrl';
import {BlogPostProvider} from '@docusaurus/plugin-content-blog/client';
import type {Props} from '@theme/BlogPostItems';
import Header from '@theme/BlogPostItem/Header';
import Content from '@theme/BlogPostItem/Content';
import Footer from '@theme/BlogPostItem/Footer';
import styles from './styles.module.css';

function Preview({children}: {children: ReactNode}) {
  return (
    <article className={styles.preview}>
      <Header />
      <Content>{children}</Content>
      <Footer />
    </article>
  );
}

export default function PostFeed({items, component: Item = Preview}: Props) {
  const {pathname} = useLocation();
  const root = useBaseUrl('/blog');
  const isIndex = pathname.replace(/\/$/, '').replace(/\/page\/\d+$/, '') === root;
  return (
    <>
      {isIndex && <h1>Blog</h1>}
      <div className={styles.feed}>
        {items.map(({content: Excerpt}, index) => (
          <Fragment key={Excerpt.metadata.permalink}>
            {index > 0 && <hr className={styles.divider} />}
            <BlogPostProvider content={Excerpt}>
              <Item><Excerpt /></Item>
            </BlogPostProvider>
          </Fragment>
        ))}
      </div>
    </>
  );
}
