export type NativeTarget = 'windows' | 'macos' | 'linux' | 'chromeos';
export type Architecture = 'x64' | 'arm64';
export type DownloadFormat = 'exe' | 'zip' | 'tar.gz' | 'deb' | 'rpm';

export interface VerifiedDownload {
  os: Exclude<NativeTarget, 'chromeos'>;
  architecture: Architecture;
  format: DownloadFormat;
  filename: string;
  bytes: number;
  sha256: string;
  requirements: string;
  signing: string;
}

interface VerifiedRelease {
  version: string;
  assets: readonly VerifiedDownload[];
}

// Asset sizes and digests come from the 1.4.1 CI artifacts.
export const verifiedRelease: VerifiedRelease | null = {
  version: '1.4.1',
  assets: [
    {
      os: 'windows', architecture: 'x64', format: 'exe',
      filename: 'circuitgen-1.4.1-windows-x64-setup.exe',
      bytes: 21112757,
      sha256: 'a1cf4b1220e11cc841d5e0358d1c1175b6023bee9a34edd74a51f4f6cee46375',
      requirements: 'Built and smoke-tested on the Windows x64 CI runner.',
      signing: 'No distribution signature.',
    },
    {
      os: 'windows', architecture: 'x64', format: 'zip',
      filename: 'circuitgen-1.4.1-windows-x64-portable.zip',
      bytes: 25153495,
      sha256: '10586c8c93cf6b81fc2681e1eb326494b247fb45c0aed3a7c37ce0fe65bc870c',
      requirements: 'Built and smoke-tested on the Windows x64 CI runner.',
      signing: 'No distribution signature.',
    },
    {
      os: 'windows', architecture: 'arm64', format: 'exe',
      filename: 'circuitgen-1.4.1-windows-arm64-setup.exe',
      bytes: 18626794,
      sha256: '1f04f19eac5059078dfdd775d458cf4c4bd1cfa8047c5bd3e3726862d9641bcc',
      requirements: 'Built and smoke-tested on Windows 11 ARM64 CI.',
      signing: 'No distribution signature.',
    },
    {
      os: 'windows', architecture: 'arm64', format: 'zip',
      filename: 'circuitgen-1.4.1-windows-arm64-portable.zip',
      bytes: 20313466,
      sha256: '768f864194c5b449d71d19ccc6f5f40f3c3c731c99175f2d24cfb6bdf21f5e7f',
      requirements: 'Built and smoke-tested on Windows 11 ARM64 CI.',
      signing: 'No distribution signature.',
    },
    {
      os: 'macos', architecture: 'x64', format: 'tar.gz',
      filename: 'circuitgen-1.4.1-macos-x64-portable.tar.gz',
      bytes: 23531105,
      sha256: '37111022472744a8ac7059327643df8de1c5822a6308dd19fdcfd746b4b65aea',
      requirements: 'Built and smoke-tested on macOS 15 (Intel).',
      signing: 'No distribution signature.',
    },
    {
      os: 'macos', architecture: 'arm64', format: 'tar.gz',
      filename: 'circuitgen-1.4.1-macos-arm64-portable.tar.gz',
      bytes: 22577515,
      sha256: '9f4a1c2e89681060de3ee9d42472612ce835f4be08eb9b1be3170f018788947f',
      requirements: 'Built and smoke-tested on macOS 15 (Apple Silicon).',
      signing: 'No distribution signature.',
    },
    {
      os: 'linux', architecture: 'x64', format: 'deb',
      filename: 'circuitgen-1.4.1-linux-x64.deb',
      bytes: 37555810,
      sha256: 'd34f0aef7c72ea5dcf5ae87f76ec8337c7fb29f55b58860905957eb1c19aa00e',
      requirements: 'Smoke-tested on Ubuntu 24.04 and Debian 13 x64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'linux', architecture: 'x64', format: 'rpm',
      filename: 'circuitgen-1.4.1-linux-x64.rpm',
      bytes: 45797137,
      sha256: '9cb82bffd85d49ec5d99b60b84315584076be898481b6fba3220f31635db0bc1',
      requirements: 'Smoke-tested on Fedora 43 x64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'linux', architecture: 'x64', format: 'tar.gz',
      filename: 'circuitgen-1.4.1-linux-x64-portable.tar.gz',
      bytes: 45752562,
      sha256: 'c5cd068c4cf41b3beeeb82fb140f0dd364f3bdf7ad4712716b0969986bce2297',
      requirements: 'Smoke-tested on Ubuntu 24.04 x64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'linux', architecture: 'arm64', format: 'deb',
      filename: 'circuitgen-1.4.1-linux-arm64.deb',
      bytes: 35859462,
      sha256: '3de9e16e8d83b7b7e02ac334800ef8e8a0c34d4fa5960d35e291ea2168d13347',
      requirements: 'Smoke-tested on Ubuntu 24.04 and Debian 13 ARM64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'linux', architecture: 'arm64', format: 'rpm',
      filename: 'circuitgen-1.4.1-linux-arm64.rpm',
      bytes: 44061769,
      sha256: '588e7510a8c809dea992be5699976b9cae9ca18f2b1e869c50f90ea5621056a1',
      requirements: 'Smoke-tested on Fedora 43 ARM64.',
      signing: 'No distribution signature.',
    },
    {
      os: 'linux', architecture: 'arm64', format: 'tar.gz',
      filename: 'circuitgen-1.4.1-linux-arm64-portable.tar.gz',
      bytes: 44015949,
      sha256: '40d6323d967e1b50aeb4320497c6c924c4017f4fce35a3847990b434cb2dbf90',
      requirements: 'Smoke-tested on Ubuntu 24.04 ARM64.',
      signing: 'No distribution signature.',
    },
  ],
};

export const repositoryUrl = 'https://github.com/ishaan-kumar0/circuitgen';
export const releasesUrl = `${repositoryUrl}/releases`;

export function matchingDownloads(target: NativeTarget, architecture: Architecture, release = verifiedRelease) {
  if (!release) return [];
  const os = target === 'chromeos' ? 'linux' : target;
  return release.assets.filter(asset =>
    asset.os === os && asset.architecture === architecture &&
    (target !== 'chromeos' || asset.format === 'deb')
  );
}

export function assetUrl(filename: string): string {
  return `${releasesUrl}/download/v${verifiedRelease?.version}/${encodeURIComponent(filename)}`;
}
