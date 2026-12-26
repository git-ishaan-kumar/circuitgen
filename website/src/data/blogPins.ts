export function isPinnedPost(permalink: string): boolean {
  return permalink.replace(/\/$/, '').endsWith('/getting-started-with-circuitgen');
}
