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

// Asset sizes and digests come from the published GitHub release.
export const verifiedRelease: VerifiedRelease | null = {
  version: '1.4.0',
  assets: [
    {
      os: 'linux', architecture: 'arm64', format: 'tar.gz',
      filename: 'circuitgen-1.4.0-linux-arm64-portable.tar.gz',
      bytes: 44016076,
      sha256: 'bae229be182c360ff09dcfd27dec4f6566129392c8eea747ebe4517ee5fc08cf',
      requirements: 'Smoke-tested on Ubuntu 24.04 ARM64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'linux', architecture: 'x64', format: 'tar.gz',
      filename: 'circuitgen-1.4.0-linux-x64-portable.tar.gz',
      bytes: 45748921,
      sha256: '53740283dca11f9e75c6a307969a3085396f45bcdce978580516a42868c9ff2d',
      requirements: 'Smoke-tested on Ubuntu 24.04 x64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'macos', architecture: 'arm64', format: 'tar.gz',
      filename: 'circuitgen-1.4.0-macos-arm64-portable.tar.gz',
      bytes: 22578161,
      sha256: 'ada170b8787e84532686ac759074ae7165fd87d74d045412b3376ee4e90cec26',
      requirements: 'Smoke-tested on macOS 15 (Apple Silicon).',
      signing: 'No distribution signature.',
    },
    {
      os: 'macos', architecture: 'x64', format: 'tar.gz',
      filename: 'circuitgen-1.4.0-macos-x64-portable.tar.gz',
      bytes: 23531980,
      sha256: '7c02992c5b9748198ecc76649563b34ea4b7ec41c4502fee012f019d9ee438a0',
      requirements: 'Smoke-tested on macOS 15 (Intel).',
      signing: 'No distribution signature.',
    },
    {
      os: 'windows', architecture: 'arm64', format: 'zip',
      filename: 'circuitgen-1.4.0-windows-arm64-portable.zip',
      bytes: 20311932,
      sha256: '3909a75e77234340b9ff20a62da825f50aaab1ad275f21971f3ca9ffb6f85a4d',
      requirements: 'Smoke-tested on Windows 11 ARM64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'windows', architecture: 'x64', format: 'zip',
      filename: 'circuitgen-1.4.0-windows-x64-portable.zip',
      bytes: 25156619,
      sha256: 'f128a2e7f3cd636ae4287b8bcd1f6d15a169b0b85e3ddd2025ce486fa1b9e690',
      requirements: 'Smoke-tested on the Windows x64 CI runner.',
      signing: 'No distribution signature.',
    },
  ],
};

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
