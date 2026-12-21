import React, {useEffect, useRef, useState} from 'react';
import clsx from 'clsx';
import Link from '@docusaurus/Link';
import GitHub from '@theme/Icon/Socials/GitHub';
import type {Props} from '@theme/Blog/Components/Author';
import styles from './styles.module.css';

export default function Author({author, as, className, count}: Props) {
  const Name = as ?? 'strong';
  const {name, imageURL, page, url} = author;
  const image = useRef<HTMLImageElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    // The browser may have failed to load the server-rendered image before hydration.
    if (image.current?.complete && !image.current.naturalWidth) {
      setFailed(true);
    }
  }, [imageURL]);
  return (
    <>
      <div className={clsx(styles.profile, className)}>
        <span className={styles.avatar} aria-hidden="true">
          {imageURL && !failed ? (
            <img ref={image} src={imageURL} alt="" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
          ) : name?.[0]}
        </span>
        <Name>
          {page && as !== 'h1' ? <Link to={page.permalink}>{name}</Link> : name}
        </Name>
        {url && (
          <a href={url} className={styles.github} aria-label={`${name} on GitHub`}>
            <GitHub aria-hidden="true" />
          </a>
        )}
      </div>
      {count !== undefined && (
        <span className={styles.count}>{count} {count === 1 ? 'article' : 'articles'}</span>
      )}
    </>
  );
}
