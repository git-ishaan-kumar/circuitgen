import {useEffect, useState, type ReactNode} from 'react';
import Link from '@docusaurus/Link';
import Layout from '@theme/Layout';
import CodeBlock from '@theme/CodeBlock';
import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';
import DownloadIcon from '../components/DownloadIcon';
import {assetUrl, matchingDownloads, releasesUrl, repositoryUrl, verifiedRelease,
  type Architecture, type DownloadFormat, type NativeTarget, type VerifiedDownload} from '../data/downloads';
import styles from './download.module.css';

const playground = 'https://circuitgen.vercel.app/playground';
const guide = '/docs/getting-started';
const platforms = [
  ['windows', 'Windows'], ['macos', 'macOS'], ['linux', 'Linux'],
  ['chromeos', 'ChromeOS'], ['python', 'Python'],
] as const;
type Target = typeof platforms[number][0];
type InstallMethod = DownloadFormat | 'homebrew' | 'pip' | 'pipx' | 'uv';
const pythonMethods: readonly InstallMethod[] = ['pip', 'pipx', 'uv'];

const methods: Record<NativeTarget, readonly InstallMethod[]> = {
  windows: ['exe', 'zip'],
  macos: ['homebrew', 'tar.gz'],
  linux: ['deb', 'rpm', 'tar.gz'],
  chromeos: ['deb'],
};
const methodDetails: Record<InstallMethod, readonly [string, string]> = {
  exe: ['.exe', 'Windows setup installer'],
  zip: ['.zip', 'Portable archive'],
  homebrew: ['Homebrew', 'Install from a terminal'],
  'tar.gz': ['.tar.gz', 'Portable archive'],
  deb: ['.deb', 'Debian and Ubuntu package'],
  rpm: ['.rpm', 'Fedora and RHEL package'],
  pip: ['pip', 'Python library and CLI'],
  pipx: ['pipx', 'CLI in an isolated environment'],
  uv: ['uv', 'CLI in an isolated environment'],
};

function setupMethodName(method: InstallMethod): string {
  if (method === 'exe') return '.exe';
  if (method === 'zip') return '.zip';
  if (method === 'homebrew') return 'Homebrew';
  if (method === 'tar.gz') return '.tar.gz';
  if (method === 'deb') return '.deb';
  if (method === 'rpm') return '.rpm';
  return method;
}

const homebrewInstallCommand = [
  'brew tap ishaan-kumar0/circuitgen',
  'brew trust --cask ishaan-kumar0/circuitgen/circuitgen',
  'brew install --cask circuitgen',
];

export function detectTarget(agent: string): Target {
  if (/CrOS/i.test(agent)) return 'chromeos';
  if (/Android|iPad|iPhone|iPod/i.test(agent)) return 'python';
  if (/Windows/i.test(agent)) return 'windows';
  if (/Macintosh/i.test(agent)) return 'macos';
  return /Linux/i.test(agent) ? 'linux' : 'python';
}

// Microsoft and Chrome marks from Wikimedia Commons. Other marks from Devicon v2.17.0 (MIT).
const devicon = 'https://cdn.jsdelivr.net/gh/devicons/devicon@v2.17.0/icons';
const platformMarks: Record<Target, string> = {
  windows: 'https://upload.wikimedia.org/wikipedia/commons/2/25/Microsoft_icon.svg',
  macos: `${devicon}/apple/apple-original.svg`,
  linux: `${devicon}/linux/linux-original.svg`,
  chromeos: 'https://upload.wikimedia.org/wikipedia/commons/e/e1/Google_Chrome_icon_%28February_2022%29.svg',
  python: `${devicon}/python/python-original.svg`,
};

function PlatformIcon({target}: {target: Target}) {
  const mark = platformMarks[target];
  const [failed, setFailed] = useState(false);
  return <span className={styles.iconSlot} aria-hidden="true">
    {!failed && <img src={mark}
      alt="" referrerPolicy="no-referrer" className={target === 'macos' ? `${styles.platformIcon} ${styles.apple}` : styles.platformIcon}
      onError={() => setFailed(true)} />}
  </span>;
}

function Option({name, checked, onChange, title, description, disabled = false}: {
  name: string; checked: boolean; onChange: () => void; title: string; description: string; disabled?: boolean;
}) {
  return <label className={`${styles.option}${disabled ? ` ${styles.optionDisabled}` : ''}`}>
    <input type="radio" name={name} checked={checked} onChange={onChange} disabled={disabled} />
    <span><strong>{title}</strong><small>{description}</small>
      {disabled && <small className={styles.unavailableLabel}>Not in this release</small>}
    </span>
  </label>;
}

function defaultArchitecture(target: Target): Architecture | '' {
  if (target === 'python') return '';
  return (['x64', 'arm64'] as const).find(arch => matchingDownloads(target, arch).length > 0) ?? 'x64';
}

function archiveFolder(asset: VerifiedDownload): string {
  return asset.filename.replace(/-portable\.(?:zip|tar\.gz)$/, '');
}

function installationMethods(target: Target, selectedMethod: InstallMethod | undefined,
  assets: readonly VerifiedDownload[]): ReactNode {
  const fileFor = (format: DownloadFormat) => assets.find(asset => asset.format === format);
  if (target === 'python') {
    const command = selectedMethod === 'pipx' ? 'pipx install circuitgen'
      : selectedMethod === 'uv' ? 'uv tool install circuitgen' : 'python -m pip install circuitgen';
    const description = selectedMethod === 'pipx'
      ? <><code>pipx</code> gives CircuitGen its own Python environment and makes the <code>circuit</code> command available.</>
      : selectedMethod === 'uv'
        ? <><code>uv</code> gives CircuitGen its own Python environment and makes the <code>circuit</code> command available.</>
        : <><code>pip</code> installs the Python library and CLI into the active Python environment.</>;
    return <>
      <p>{description}</p>
      <CodeBlock language="bash">{command}</CodeBlock>
      <p>After installation, start CircuitGen with:</p>
      <CodeBlock language="bash">circuit</CodeBlock>
    </>;
  }

  if (target === 'windows') {
    if (selectedMethod === 'exe') return <>
      <p>Run the installer and follow its steps. Select <strong>Add to PATH</strong> if offered. Open a new terminal, then run:</p>
      <CodeBlock language="powershell">circuit</CodeBlock>
    </>;
    const archive = fileFor('zip');
    if (!archive) return <p>No <code>.zip</code> is published for this selection.</p>;
    const folder = archiveFolder(archive);
    return <>
      <p>In File Explorer, open the folder containing the <code>.zip</code> file. Right-click an empty area and choose <strong>Open in Terminal</strong>. In Terminal, choose PowerShell or Command Prompt. If that option is missing, open your terminal and navigate to this folder first.</p>
      <Tabs groupId="windows-terminal" defaultValue="powershell">
        <TabItem value="powershell" label="PowerShell">
          <p>Extract the <code>.zip</code> into a new folder named <code>{folder}</code>:</p>
          <CodeBlock language="powershell">{`Expand-Archive -LiteralPath ".\\${archive.filename}" -DestinationPath ".\\${folder}"`}</CodeBlock>
          <p>Go into the extracted folder:</p>
          <CodeBlock language="powershell">{`Set-Location ".\\${folder}"`}</CodeBlock>
          <p>Start CircuitGen:</p>
          <CodeBlock language="powershell">.\circuit.exe</CodeBlock>
        </TabItem>
        <TabItem value="cmd" label="Command Prompt">
          <p>Extract the <code>.zip</code>. Windows' built-in <code>tar</code> command keeps its files in the named folder:</p>
          <CodeBlock language="batch">{`tar -xf "${archive.filename}"`}</CodeBlock>
          <p>Go into the extracted folder:</p>
          <CodeBlock language="batch">{`cd /d ".\\${folder}"`}</CodeBlock>
          <p>Start CircuitGen:</p>
          <CodeBlock language="batch">circuit.exe</CodeBlock>
        </TabItem>
      </Tabs>
      <p>You do not re-extract the <code>.zip</code> each time. To start CircuitGen again, open a terminal in the extracted folder and run the last command. The archive does not add CircuitGen to PATH, so the command only works from its folder until PATH is set up.</p>
    </>;
  }

  if (target === 'macos') {
    if (selectedMethod === 'homebrew') return <>
      <p>Install CircuitGen with Homebrew. Run these commands in Terminal:</p>
      {homebrewInstallCommand.map(command => <CodeBlock key={command} language="bash">{command}</CodeBlock>)}
      <p>Check that it installed:</p>
      <CodeBlock language="bash">circuit --version</CodeBlock>
      <p>To upgrade later, run <code>brew upgrade --cask circuitgen</code>. To remove it, run <code>brew uninstall --cask circuitgen</code>.</p>
    </>;
    const archive = fileFor('tar.gz');
    if (!archive) return <p>No macOS archive is published for this selection.</p>;
    const folder = archiveFolder(archive);
    return <>
      <p>Open Terminal. Type <code>cd </code>, drag the folder containing the <code>.tar.gz</code> file from Finder into Terminal, then press Enter.</p>
      <p>Extract the archive:</p>
      <CodeBlock language="bash">tar -xzf {archive.filename}</CodeBlock>
      <p>Move into the extracted folder:</p>
      <CodeBlock language="bash">cd {folder}</CodeBlock>
      <p>Start CircuitGen:</p>
      <CodeBlock language="bash">./circuit</CodeBlock>
      <p>Run <code>./circuit</code> again whenever you want to start it from the extracted folder. The archive does not add a global <code>circuit</code> command.</p>
    </>;
  }

  if (target === 'linux') {
    if (selectedMethod === 'deb') {
      const deb = fileFor('deb');
      return deb ? <><p>Open Terminal. Type <code>cd </code>, drag the folder containing the package into Terminal, then press Enter.</p><p>Install the package:</p><CodeBlock language="bash">sudo apt install ./{deb.filename}</CodeBlock><p>Start CircuitGen:</p><CodeBlock language="bash">circuit</CodeBlock></> : <p>No DEB is published for this selection.</p>;
    }
    if (selectedMethod === 'rpm') {
      const rpm = fileFor('rpm');
      return rpm ? <><p>Open Terminal. Type <code>cd </code>, drag the folder containing the package into Terminal, then press Enter.</p><p>Install the package:</p><CodeBlock language="bash">sudo dnf install ./{rpm.filename}</CodeBlock><p>Start CircuitGen:</p><CodeBlock language="bash">circuit</CodeBlock></> : <p>No RPM is published for this selection.</p>;
    }
    const archive = fileFor('tar.gz');
    if (!archive) return <p>No Linux archive is published for this selection.</p>;
    const folder = archiveFolder(archive);
    return <>
      <p>Open Terminal. Type <code>cd </code>, drag the folder containing the <code>.tar.gz</code> file from your file manager into Terminal, then press Enter.</p>
      <p>Extract the downloaded archive:</p>
      <CodeBlock language="bash">tar -xzf {archive.filename}</CodeBlock>
      <p>Move into the extracted folder:</p>
      <CodeBlock language="bash">cd {folder}</CodeBlock>
      <p>Start CircuitGen:</p>
      <CodeBlock language="bash">./circuit</CodeBlock>
      <p>Run <code>./circuit</code> again whenever you want to start it from the extracted folder. The archive does not add a global <code>circuit</code> command.</p>
    </>;
  }

  const deb = fileFor('deb');
  return deb ? <><p>Open the ChromeOS Linux terminal. Type <code>cd </code>, drag the folder containing the downloaded <code>.deb</code> from Files into Terminal, then press Enter.</p><p>Install the same Linux <code>.deb</code> package for this architecture:</p><CodeBlock language="bash">sudo apt install ./{deb.filename}</CodeBlock><p>Then start CircuitGen:</p><CodeBlock language="bash">circuit</CodeBlock></> : <p>No <code>.deb</code> is available for this architecture.</p>;
}

export default function Download(): ReactNode {
  const [target, setTarget] = useState<Target>('python');
  const [architecture, setArchitecture] = useState<Architecture | ''>('');
  const [method, setMethod] = useState<InstallMethod | ''>('');
  useEffect(() => {
    const detected = detectTarget(navigator.userAgent);
    setTarget(detected);
    setArchitecture(defaultArchitecture(detected));
    setMethod(detected === 'python' ? 'pip' : '');
  }, []);

  const name = platforms.find(([key]) => key === target)?.[1];
  const native = target !== 'python' ? target : null;
  const downloads = native && architecture ? matchingDownloads(native, architecture) : [];
  const nativeMethods = native ? methods[native].filter(choice =>
    choice === 'homebrew' ? Boolean(homebrewInstallCommand)
      : downloads.some(asset => asset.format === choice)) : [];
  const availableMethods = native ? nativeMethods : pythonMethods;
  const orderedMethods = native ? methods[native] : pythonMethods;
  const selectedMethod = method && availableMethods.includes(method)
    ? method : availableMethods[0];
  const asset = native && selectedMethod && selectedMethod !== 'homebrew'
    ? downloads.find(item => item.format === selectedMethod) : undefined;
  const archLabel = architecture === 'x64' ? (target === 'macos' ? 'Intel' : 'x64')
    : architecture === 'arm64' ? (target === 'macos' ? 'Apple Silicon' : 'ARM64') : '';
  const unavailableMessage = !architecture ? 'Choose an architecture to check available downloads.'
      : target === 'chromeos' ? 'No .deb package is available for this architecture.'
        : 'This format is not included in the published release.';

  return <Layout title="Download" description="Installation options for CircuitGen Desktop, the CLI, and the Python library.">
    <main className={`container ${styles.page}`}>
      <header className={styles.intro}>
        <h1>Download CircuitGen</h1>
        <p>For interactive work, follow the <Link to={`${guide}#launch-the-desktop-application`}>CircuitGen Desktop installation guide</Link>. Choose a platform below for CLI and Python installation options.</p>
        {verifiedRelease && <small>Version {verifiedRelease.version}</small>}
      </header>
      <div className={styles.platforms} role="group" aria-label="Choose a platform">
        {platforms.map(([key, label]) => <button key={key} type="button" aria-pressed={target === key}
          className={styles.platform} onClick={() => {
            setTarget(key);
            setArchitecture(defaultArchitecture(key));
            setMethod(key === 'python' ? 'pip' : '');
          }}>
          <PlatformIcon target={key} /><span>{label}</span>
        </button>)}
      </div>

      <section className={styles.panel} aria-labelledby="platform-title">
        <h2 id="platform-title" tabIndex={-1}>CircuitGen for {name}</h2>
        {native ? <p className={styles.supporting}>The standalone CLI includes its own Python runtime.</p>
          : <p className={styles.supporting}>Python 3.10 or newer. Choose an install method.</p>}
        {native && <>
          <fieldset className={styles.fieldset}>
            <legend>Architecture</legend>
            <div className={styles.options}>
              <Option name="architecture" title={native === 'macos' ? 'Intel' : 'x64'} description="64-bit Intel or AMD"
                checked={architecture === 'x64'} onChange={() => setArchitecture('x64')} />
              <Option name="architecture" title={native === 'macos' ? 'Apple Silicon' : 'ARM64'} description="64-bit ARM"
                checked={architecture === 'arm64'} onChange={() => setArchitecture('arm64')} />
            </div>
          </fieldset>
        </>}
        <fieldset className={styles.fieldset}>
          <legend>{native === 'linux' ? 'Package or archive' : 'Installation method'}</legend>
          <div className={styles.options}>
            {orderedMethods.map(choice => <Option key={choice} name="method"
              title={methodDetails[choice][0]} description={native === 'chromeos' && choice === 'deb'
                ? 'ChromeOS Linux package' : methodDetails[choice][1]}
              checked={selectedMethod === choice} disabled={!availableMethods.includes(choice)}
              onChange={() => setMethod(choice)} />)}
          </div>
        </fieldset>
        {native && <>
          <div className={styles.actionArea} aria-live="polite">
            {asset ? <>
              <a className={styles.download} href={assetUrl(asset.filename)}>
                <strong><DownloadIcon /> Download for {name} ({archLabel})</strong>
              </a>
              <p className={styles.filename}>{asset.filename} ({(asset.bytes / 1024 ** 2).toFixed(1)} MiB)</p>
            </> : selectedMethod === 'homebrew' && homebrewInstallCommand ? <a className={styles.download} href="#installation-methods">
              <strong>See the Homebrew command below</strong>
            </a> : <>
              <button type="button" className={styles.download} disabled>
                <strong><DownloadIcon /> Download for {name}{archLabel ? ` (${archLabel})` : ''}</strong>
              </button>
              <p className={styles.supporting}>{unavailableMessage}</p>
            </>}
          </div>
        </>}
      </section>

      <section className={`alert alert--secondary ${styles.installSection}`} id="installation-methods" aria-labelledby="install-title">
        <div className={styles.installHeading}>
          <h2 id="install-title">Set up CircuitGen{selectedMethod ? <> with <code>{setupMethodName(selectedMethod)}</code></> : ''}</h2>
        </div>
        {target === 'windows' && selectedMethod && ['exe', 'zip'].includes(selectedMethod) && <div className={`docs-reading-time ${styles.installWarning}`}><p><strong>Windows security note:</strong> If SmartScreen warns about this download, choose <strong>More info</strong> → <strong>Run anyway</strong> only if you trust the file. Otherwise, try the other Windows download or choose a Python install method.</p></div>}
        {target === 'macos' && ['homebrew', 'tar.gz'].includes(selectedMethod ?? '') && <div className={`docs-reading-time ${styles.installWarning}`}><p><strong>macOS security note:</strong> macOS may block CircuitGen on first launch. If you trust the download, try opening it, then go to <strong>System Settings → Privacy &amp; Security</strong> and choose <strong>Open Anyway</strong>. Confirm <strong>Open</strong> when prompted. Or choose a Python install method. See <a href="https://support.apple.com/en-us/102445">Apple’s instructions</a>.</p></div>}
        {selectedMethod ? installationMethods(target, selectedMethod, downloads)
          : <p>{target === 'chromeos' ? 'No .deb package is available for this architecture.' : 'No installer is published for this selection yet.'}</p>}
      </section>

      <section className={styles.section} aria-labelledby="resources-title">
        <h2 id="resources-title">Installation resources</h2>
        <div className={styles.resources}>
          <div><Link to={guide}>Installation guide</Link><small>Set up the standalone CLI or Python library.</small></div>
          <div><Link to={guide + '#troubleshooting'}>Installation help</Link><small>Check PATH, dependencies, and Python environments.</small></div>
          <div><a href={verifiedRelease ? `${releasesUrl}/tag/v${verifiedRelease.version}` : `${releasesUrl}/latest`}>Release notes</a><small>See what changed in the latest release.</small></div>
          <div><a href={repositoryUrl}>Source code on GitHub</a><small>Browse the CircuitGen repository.</small></div>
          <div><a href={releasesUrl}>Previous releases</a><small>Browse versions and their published files.</small></div>
          {asset && <details className={styles.checksum}>
            <summary>SHA-256 checksum</summary>
            <p>A checksum is a fingerprint for the downloaded file. If the file's computed value matches this one, its contents match the published download.</p>
            <code>{asset.sha256}</code>
          </details>}
        </div>
      </section>
      <section className={styles.playground}>
        <h2>Try CircuitGen in the browser</h2>
        <p>Render and export a schematic from a JSON netlist without installing CircuitGen.</p>
        <a className="button button--secondary" href={playground}>Try Playground</a>
      </section>
    </main>
  </Layout>;
}
