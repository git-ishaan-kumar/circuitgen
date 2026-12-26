import type {ReactNode} from 'react';

export default function DownloadIcon({className}: {className?: string}): ReactNode {
  return <svg className={className} width="20" height="20" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4" />
  </svg>;
}
