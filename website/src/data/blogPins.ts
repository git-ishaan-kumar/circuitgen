const pinnedSlugs = [
  'getting-started-with-circuitgen',
  'why-i-built-circuitgen',
  'how-circuitgen-draws-a-circuit',
];

export function pinRank(permalink: string): number {
  const slug = permalink.replace(/\/$/, '').split('/').pop();
  const index = pinnedSlugs.findIndex(pinned => pinned === slug);
  return index === -1 ? pinnedSlugs.length : index;
}

export function isPinnedPost(permalink: string): boolean {
  return pinRank(permalink) < pinnedSlugs.length;
}
