import {useState, type ReactNode} from 'react';
import CodeBlock from '@theme/CodeBlock';
import Layout from '@theme/Layout';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import useBaseUrl from '@docusaurus/useBaseUrl';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import styles from './index.module.css';
import DownloadIcon from '../components/DownloadIcon';

const installCommand = 'pip install circuitgen';
const example = `from circuitgen import generate

generate(
    "A 9 V battery connected in series with a "
    "360 Ω resistor and a red LED.",
    provider="gemini",
    model="gemini-3.5-flash-lite",
    output="circuit.svg"
)`;

const features = [
  {
    title: 'AI Generation',
    text: 'Generate circuit schematics from natural-language descriptions.',
  },
  {
    title: 'Automatic Routing',
    text: 'Place components and route wires from netlists automatically.',
  },
  {
    title: 'Python & CLI',
    text: 'Generate, render, and export schematics from code or your terminal.',
  },
];

export default function Home(): ReactNode {
  const {siteConfig} = useDocusaurusContext();
  const homeTitle = `${siteConfig.title} | ${siteConfig.tagline}`;
  const [copied, setCopied] = useState(false);
  const lightLogo = useBaseUrl('/img/icon-light.svg');
  const darkLogo = useBaseUrl('/img/icon-dark.svg');
  const darkSchematic = useBaseUrl('/img/example-dark.svg');
  const lightSchematic = useBaseUrl('/img/example-light.svg');

  async function copyInstallCommand() {
    try {
      await navigator.clipboard.writeText(installCommand);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  return (
    <Layout
      description="CircuitGen is a Python library and CLI for AI schematic generation and offline JSON netlist rendering. Try netlists in the browser playground without installing CircuitGen or using an API key.">
      <Head>
        <title>{homeTitle}</title>
        <meta property="og:title" content={homeTitle} />
      </Head>
      <main className={styles.main}>
        <section className={styles.hero}>
          <div className={styles.brand}>
            <img className={`${styles.logo} ${styles.lightLogo}`} src={lightLogo} alt="" aria-hidden="true" />
            <img className={`${styles.logo} ${styles.darkLogo}`} src={darkLogo} alt="" aria-hidden="true" />
            <h1>CircuitGen</h1>
          </div>
          <p className={styles.tagline}>{siteConfig.tagline}</p>
          <div className={styles.actions}>
            <Link className={`button button--primary button--lg ${styles.downloadAction}`} to="/download"><DownloadIcon /> Download</Link>
            <Link className="button button--secondary button--lg" to="/docs/getting-started">Get Started</Link>
            <a className="button button--secondary button--lg" href="https://circuitgen.vercel.app/playground">Try Playground</a>
          </div>
          <div className={styles.install}>
            <code>{installCommand}</code>
            <button type="button" onClick={copyInstallCommand} aria-label={copied ? 'Install command copied' : 'Copy install command'} title={copied ? 'Copied' : 'Copy'}>
              {copied ? (
                <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3 8 3.2 3.2L13 4.5" /></svg>
              ) : (
                <svg viewBox="0 0 16 16" aria-hidden="true"><rect x="5" y="5" width="8" height="9" rx="1" /><path d="M10.5 3H4a1 1 0 0 0-1 1v8" /></svg>
              )}
            </button>
            <span className={styles.copyStatus} aria-live="polite">{copied ? 'Command copied' : ''}</span>
          </div>
        </section>

        <section className={styles.features} aria-label="What CircuitGen does">
          {features.map((feature) => (
            <article className={styles.feature} key={feature.title}>
              <h2>{feature.title}</h2>
              <p>{feature.text}</p>
            </article>
          ))}
        </section>

        <section className={styles.example}>
          <div>
            <h2>Example</h2>
            <CodeBlock language="python">{example}</CodeBlock>
          </div>
          <figure className={styles.schematic}>
            <img className={styles.darkSchematic} src={darkSchematic} alt="Battery, 360 ohm resistor, and red LED in a closed circuit" />
            <img className={styles.lightSchematic} src={lightSchematic} alt="" aria-hidden="true" />
            <a className={`button button--secondary ${styles.playgroundLink}`} href="https://circuitgen.vercel.app/playground">Try in Playground</a>
          </figure>
        </section>
      </main>
    </Layout>
  );
}
