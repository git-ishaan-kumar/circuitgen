import {useEffect, useState, type ReactNode} from 'react';
import Link from '@docusaurus/Link';
import Layout from '@theme/Layout';
import CodeBlock from '@theme/CodeBlock';
import DownloadIcon from '../components/DownloadIcon';
import {assetUrl, matchingDownloads, releasesUrl, verifiedRelease,
  type Architecture, type DownloadFormat, type NativeTarget} from '../data/downloads';
import styles from './download.module.css';

const playground = 'https://circuitgen.vercel.app/playground';
const guide = '/docs/getting-started';
const platforms = [
  ['windows', 'Windows'], ['macos', 'macOS'], ['linux', 'Linux'],
  ['chromeos', 'ChromeOS'], ['python', 'Python'],
] as const;
type Target = typeof platforms[number][0];

const formats: Record<DownloadFormat, readonly [string, string]> = {
  exe: ['.exe', 'Windows setup wizard'],
  pkg: ['.pkg', 'macOS installer'],
  zip: ['.zip', 'Portable archive'],
  'tar.gz': ['.tar.gz', 'Portable archive'],
  deb: ['.deb', 'Debian and Ubuntu package'],
  rpm: ['.rpm', 'Fedora and RHEL package'],
};
const choices: Record<NativeTarget, DownloadFormat[]> = {
  windows: ['exe', 'zip'], macos: ['pkg', 'tar.gz'], linux: ['deb', 'rpm', 'tar.gz'], chromeos: ['deb'],
};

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

function Option({name, checked, onChange, title, description}: {
  name: string; checked: boolean; onChange: () => void; title: string; description: string;
}) {
  return <label className={styles.option}>
    <input type="radio" name={name} checked={checked} onChange={onChange} />
    <span><strong>{title}</strong><small>{description}</small></span>
  </label>;
}

function defaultArchitecture(target: Target): Architecture | '' {
  if (target === 'python') return '';
  return (['x64', 'arm64'] as const).find(arch => matchingDownloads(target, arch).length > 0) ?? '';
}

export default function Download(): ReactNode {
  const [target, setTarget] = useState<Target>('python');
  const [architecture, setArchitecture] = useState<Architecture | ''>('');
  const [format, setFormat] = useState<DownloadFormat | ''>('');
  useEffect(() => {
    const detected = detectTarget(navigator.userAgent);
    setTarget(detected);
    setArchitecture(defaultArchitecture(detected));
  }, []);

  const name = platforms.find(([key]) => key === target)?.[1];
  const native = target !== 'python' ? target : null;
  const downloads = native && architecture ? matchingDownloads(native, architecture) : [];
  const availableFormats = native ? choices[native].filter(key =>
    downloads.some(asset => asset.format === key)) : [];
  const selectedFormat = format && availableFormats.includes(format) ? format : availableFormats[0];
  const asset = downloads.find(item => item.format === selectedFormat);
  const archLabel = architecture === 'x64' ? (target === 'macos' ? 'Intel' : 'x64')
    : architecture === 'arm64' ? (target === 'macos' ? 'Apple Silicon' : 'ARM64') : '';
  const portable = selectedFormat === 'zip' || selectedFormat === 'tar.gz';

  return <Layout title="Download" description="Installation options for the CircuitGen CLI and Python library.">
    <main className={`container ${styles.page}`}>
      <header className={styles.intro}>
        <h1>Download CircuitGen</h1>
        <p>Choose a platform or install CircuitGen with Python.</p>
        {verifiedRelease && <small>Version {verifiedRelease.version}</small>}
      </header>
      <div className={styles.platforms} role="group" aria-label="Choose a platform">
        {platforms.map(([key, label]) => <button key={key} type="button" aria-pressed={target === key}
          className={styles.platform} onClick={() => {
            setTarget(key);
            setArchitecture(defaultArchitecture(key));
            setFormat('');
          }}>
          <PlatformIcon target={key} /><span>{label}</span>
        </button>)}
      </div>

      <section className={styles.panel} aria-labelledby="platform-title">
        <h2 id="platform-title" tabIndex={-1}>CircuitGen for {name}</h2>
        {native ? <>
          <p className={styles.supporting}>The standalone CLI includes its own Python runtime.</p>
          {native === 'chromeos' && <p className={styles.supporting}>Requires the ChromeOS Linux development environment.</p>}
          <fieldset className={styles.fieldset}>
            <legend>Architecture</legend>
            <div className={styles.options}>
              <Option name="architecture" title={native === 'macos' ? 'Intel' : 'x64'} description="64-bit Intel or AMD"
                checked={architecture === 'x64'} onChange={() => setArchitecture('x64')} />
              <Option name="architecture" title={native === 'macos' ? 'Apple Silicon' : 'ARM64'} description="64-bit ARM"
                checked={architecture === 'arm64'} onChange={() => setArchitecture('arm64')} />
            </div>
          </fieldset>
          {availableFormats.length > 1 && <fieldset className={styles.fieldset}>
            <legend>{native === 'linux' ? 'Package format' : 'Installation type'}</legend>
            <div className={styles.options}>
              {availableFormats.map(key => <Option key={key} name="format" title={formats[key][0]}
                description={native === 'chromeos' ? 'Install in the Chromebook’s Linux environment' : formats[key][1]}
                checked={selectedFormat === key} onChange={() => setFormat(key)} />)}
            </div>
          </fieldset>}
          <div className={styles.actionArea} aria-live="polite">
            {asset ? <>
              <a className={styles.download} href={assetUrl(asset.filename)}>
                <strong><DownloadIcon /> Download for {name} ({archLabel})</strong>
              </a>
              <p className={styles.filename}>{asset.filename} ({(asset.bytes / 1024 ** 2).toFixed(1)} MiB)</p>
            </> : <>
              <button type="button" className={styles.download} disabled>
                <strong><DownloadIcon /> Download for {name}{archLabel ? ` (${archLabel})` : ''}</strong>
              </button>
              <p className={styles.supporting}>
                {!verifiedRelease ? 'Standalone downloads are pending release.'
                  : !architecture ? 'Choose an architecture to view available downloads.'
                  : 'There is no verified download for this selection.'}
              </p>
              <button type="button" className="button button--secondary"
                onClick={() => {setTarget('python'); document.getElementById('platform-title')?.focus();}}>
                Install with Python
              </button>
            </>}
          </div>
        </> : <p className={styles.supporting}>Python 3.10 or newer. Install the library in your project or run the CLI in an isolated environment.</p>}
      </section>

      {!native && <section className={styles.section} aria-labelledby="terminal-title">
        <h2 id="terminal-title">Install from your terminal</h2>
        <h3>Python library and CLI (pip)</h3>
        <CodeBlock language="bash">python -m pip install circuitgen</CodeBlock>
        <h3>Isolated CLI (pipx)</h3>
        <CodeBlock language="bash">pipx install circuitgen</CodeBlock>
        <h3>Isolated CLI (uv)</h3>
        <CodeBlock language="bash">uv tool install circuitgen</CodeBlock>
      </section>}

      {(!native || asset) && <section className={styles.section}>
        <h2>Getting started</h2>
        <p>{portable ? 'Extract the archive and open a terminal in the extracted folder.'
          : native === 'windows' ? 'If you selected the PATH option, open a new terminal and run:'
          : 'Open a terminal with the installation directory on PATH and run:'}</p>
        <CodeBlock language={native === 'windows' && portable ? 'powershell' : 'bash'}>
          {portable ? (native === 'windows' ? '.\\circuit.exe' : './circuit') : 'circuit'}
        </CodeBlock>
      </section>}

      <section className={styles.section} aria-labelledby="resources-title">
        <h2 id="resources-title">Installation resources</h2>
        <div className={styles.resources}>
          <div><Link to={guide}>Installation guide</Link><small>Set up the CLI or Python library.</small></div>
          <div><Link to={guide + '#troubleshooting'}>Installation help</Link><small>Check PATH, dependencies, and Python environments.</small></div>
          <div><a href={verifiedRelease ? `${releasesUrl}/tag/v${verifiedRelease.version}` : `${releasesUrl}/latest`}>Release notes</a><small>See what changed in the latest release.</small></div>
          <div><a href={releasesUrl}>Previous releases</a><small>Browse the version history on GitHub.</small></div>
          {asset && <details className={styles.checksum}><summary>SHA-256 checksum</summary><code>{asset.sha256}</code></details>}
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
