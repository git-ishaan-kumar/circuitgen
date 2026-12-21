import React from 'react';
import {useBlogPost} from '@docusaurus/plugin-content-blog/client';
import ReadMoreLink from '@theme/BlogPostItem/Footer/ReadMoreLink';
import BlogTags from '@site/src/components/BlogTags';
import styles from './styles.module.css';

export default function Footer() {
  const {metadata: {tags, title, permalink, hasTruncateMarker}, isBlogPostPage} = useBlogPost();
  return (
    <footer className={styles.footer}>
      {tags.length > 0 && (
        <div className={styles.topics}>
          <strong>Tags:</strong>
          <BlogTags tags={tags} />
        </div>
      )}
      {!isBlogPostPage && hasTruncateMarker && (
        <ReadMoreLink className={styles.more} blogPostTitle={title} to={permalink} />
      )}
    </footer>
  );
}
