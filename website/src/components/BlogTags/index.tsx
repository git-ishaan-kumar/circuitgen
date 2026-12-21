import React from 'react';
import Link from '@docusaurus/Link';
import type {Props as Tag} from '@theme/Tag';
import styles from './styles.module.css';

export default function BlogTags({tags, showCounts = false}: {
  tags: readonly Tag[];
  showCounts?: boolean;
}) {
  return (
    <ul className={styles.tags} aria-label="Tags">
      {tags.map(({permalink, description, label, count}) => (
        <li key={permalink}>
          <Link rel="tag" to={permalink} title={description}>
            {label}{showCounts && count !== undefined && <span> · {count}</span>}
          </Link>
        </li>
      ))}
    </ul>
  );
}
