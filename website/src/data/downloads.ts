export type NativeTarget = 'windows' | 'macos' | 'linux' | 'chromeos';
export type Architecture = 'x64' | 'arm64';
export type DownloadFormat = 'exe' | 'zip' | 'pkg' | 'tar.gz' | 'deb' | 'rpm';

export interface VerifiedDownload {
  os: Exclude<NativeTarget, 'chromeos'>;
  architecture: Architecture;
  format: DownloadFormat;
  filename: string;
  bytes: number;
  sha256: string;
  requirements: string;
  signing: string;
  chromeosVerified?: boolean;
}

interface VerifiedRelease {
  version: string;
  assets: readonly VerifiedDownload[];
}

// Populate during release preparation from verified, publicly uploaded artifacts.
// CI smoke-test manifests alone do not establish compatibility.
export const verifiedRelease: VerifiedRelease | null = null;

const repository = 'https://github.com/git-ishaan-kumar/circuitgen';
export const releasesUrl = `${repository}/releases`;

export function matchingDownloads(target: NativeTarget, architecture: Architecture, release = verifiedRelease) {
  if (!release) return [];
  const os = target === 'chromeos' ? 'linux' : target;
  return release.assets.filter(asset =>
    asset.os === os && asset.architecture === architecture &&
    (target !== 'chromeos' || (asset.format === 'deb' && asset.chromeosVerified))
  );
}

export function assetUrl(filename: string): string {
  return `${releasesUrl}/download/v${verifiedRelease?.version}/${encodeURIComponent(filename)}`;
}
