---
title: AI Providers
description: Configure provider API keys and model IDs for AI circuit schematic generation in Python, the CircuitGen CLI, and desktop app.
---

import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# AI Providers

<div className="docs-reading-time"><strong>Estimated read</strong><span>~3-4 min</span></div>

<div className="docs-tldr">
  <strong>TL;DR</strong>
  <ul>
    <li><strong>Choose provider and model:</strong> Python requires <code>provider</code> and <code>model</code> on every <code>generate()</code> call. The interactive CLI saves a selection in Settings; direct CLI flags override saved values. CircuitGen does not choose a default provider or model.</li>
    <li><strong>Provide a key:</strong> Python accepts <code>api_key=</code> or the provider's environment variable; the explicit parameter wins. CLI and Desktop share the environment and OS credential store; Desktop also supports a session-only key. Python does not read saved keys.</li>
    <li><strong>Shell examples:</strong> In PowerShell, set <code>$env:PROVIDER_KEY_VARIABLE="YOUR_API_KEY"</code>; in Bash, use <code>export PROVIDER_KEY_VARIABLE="YOUR_API_KEY"</code>. Replace the variable name with the one listed for your provider.</li>
    <li><strong>Other Python options:</strong> Load a project <code>.env</code> file with <code>python-dotenv</code>, or pass a key from a secret manager with <code>api_key=</code>. CircuitGen does not load <code>.env</code> files itself.</li>
    <li><strong>Request defaults:</strong> Timeout is 120 seconds. Python retries and clarifications are off by default; CLI Settings enable both. CircuitGen does not switch models automatically and makes at most two netlist correction attempts.</li>
  </ul>
</div>

## Supported Providers

Each provider needs its own account and API key. Select a provider name to open its official key page.

| Provider | ID | Key variable | API keys |
| --- | --- | --- | --- |
| Google Gemini | `gemini` | `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/app/apikey) |
| OpenAI | `openai` | `OPENAI_API_KEY` | [OpenAI Platform](https://platform.openai.com/api-keys) |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` | [Anthropic Console](https://console.anthropic.com/settings/keys) |
| DeepSeek | `deepseek` | `DEEPSEEK_API_KEY` | [DeepSeek Platform](https://platform.deepseek.com/api_keys) |
| Groq | `groq` | `GROQ_API_KEY` | [Groq Console](https://console.groq.com/keys) |
| Mistral | `mistral` | `MISTRAL_API_KEY` | [Mistral Console](https://console.mistral.ai/api-keys/) |
| xAI | `xai` | `XAI_API_KEY` | [xAI Console](https://console.x.ai/) |
| OpenRouter | `openrouter` | `OPENROUTER_API_KEY` | [OpenRouter](https://openrouter.ai/keys) |
| Together AI | `together` | `TOGETHER_API_KEY` | [Together AI](https://api.together.xyz/settings/api-keys) |
| Fireworks AI | `fireworks` | `FIREWORKS_API_KEY` | [Fireworks AI](https://fireworks.ai/api-keys) |
| Cerebras | `cerebras` | `CEREBRAS_API_KEY` | [Cerebras Cloud](https://cloud.cerebras.ai/) |

## Configure a provider

CircuitGen does not pick a provider or model automatically. Choose both for each Python call, or save them in CLI or Desktop Settings. Use a model ID returned by the provider's model list or shown in its API documentation. A model appearing in the list does not guarantee that your account can use it for every request.

<Tabs defaultValue="interactive" groupId="provider-setup">
<TabItem value="interactive" label="Interactive CLI">

1. Run `circuit` and open **Settings → AI Providers**. On first launch, choose **Set up AI generation** instead.
2. Select a provider.
3. Choose **Manage API key** to enter a key. Select **Verify and save key** to test it, or **Save without verification** to store it in the operating system's secure credential store.
4. Choose **Browse models** to list models available to the key, or enter a model ID and save it.
5. Use **Test connection** to check the key. This tests authentication; it does not guarantee every model request will work.

If a provider environment variable is set, CircuitGen uses it before a key saved in the secure store. Keys entered in CLI Settings are not used by the Python library.

</TabItem>
<TabItem value="desktop" label="Desktop">

1. Open **Settings** from the welcome screen.
2. Select a provider, then enter a model ID or choose **Load models** to query the provider using the configured key.
3. Paste an API key. **Save securely** stores it in the operating system credential store; **Use for this session** keeps it in memory until CircuitGen closes. **Get API key** opens that provider's key page.
4. Select **Test connection** to verify authentication. This does not guarantee that every model is available to your account.

Desktop and the interactive CLI use the same saved provider, model, environment variables, and OS credential-store entries. Environment variables take precedence over saved credentials; an explicitly entered session-only key takes precedence over a stored key until Desktop closes. Session-only keys remain in that Desktop process and are not shared with the CLI. If secure credential storage is unavailable, Desktop explains the backend limitation and offers session-only use or the provider's environment variable; it never writes a key to the normal configuration file. Python library calls continue to use only their `api_key=` argument or environment variable.

</TabItem>
<TabItem value="command" label="Direct CLI">

Set a key in the provider's environment variable or save it through the interactive CLI or Desktop Settings. When both are available, the environment variable takes precedence over the saved key.

**Windows PowerShell:**

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"
circuit generate "A battery powering an LED through a resistor." --provider openai --model YOUR_MODEL_ID -o led.svg
```

**macOS or Linux Bash:**

```sh
export OPENAI_API_KEY="YOUR_API_KEY"
circuit generate "A battery powering an LED through a resistor." --provider openai --model YOUR_MODEL_ID -o led.svg
```

- `--provider` and `--model` override the saved provider and model for this run.
- If either is omitted, CircuitGen uses its saved value for the selected provider. A new configuration has no provider or model selected, so choose them in Settings or pass both flags.
- If you choose a provider different from the saved one, provide `--model` too.
- The API key comes from that provider's environment variable first, then the shared OS credential store. A Desktop session-only key is available only within the current Desktop process.
- The CLI does not load `.env` files. To use one, load its value into your shell environment first, or save the key through Settings.

</TabItem>
<TabItem value="python" label="Python">

Python does not read keys saved by the CLI. Choose one of these ways to provide a key. The examples use OpenAI; replace the variable with the one listed for your provider. If you pass both `api_key=` and an environment variable, `api_key=` takes precedence.

**Option 1: Set an environment variable in your shell.** Start your Python script from the same terminal; CircuitGen reads the provider variable automatically, so you can omit `api_key=`. Replace `OPENAI_API_KEY` with the variable listed for your provider.

**Windows PowerShell:**

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"
```

**macOS or Linux Bash:**

```sh
export OPENAI_API_KEY="YOUR_API_KEY"
```

**Option 2: Put the key in a `.env` file.** Create a plain text file named `.env` in your project folder, next to your Python script. Add one line using your provider's environment variable name:

```dotenv
OPENAI_API_KEY=YOUR_API_KEY
```

Do not commit this file to Git. Install `python-dotenv`, then call `load_dotenv()` before `generate()`. This loads the `.env` value into the process environment:

```sh
python -m pip install python-dotenv
```

```python
from dotenv import load_dotenv
from circuitgen import generate

load_dotenv()
result = generate(
    "A battery powering an LED through a resistor.",
    provider="openai",
    model="YOUR_MODEL_ID",
    output="led.svg",
)
```

**Option 3: Pass a key directly.** This is useful when your application gets the key from a secret manager. Prefer this to writing a real key in source code:

```python
from circuitgen import generate

result = generate(
    "A battery powering an LED through a resistor.",
    provider="openai",
    model="YOUR_MODEL_ID",
    api_key=api_key,
)
```

In Python, `provider` and `model` are required. CircuitGen does not choose them automatically.

</TabItem>
</Tabs>

## Request settings

- **Timeout:** `timeout` defaults to 120 seconds and must be greater than 0 and at most 600 seconds. Change it with `timeout=60`, for example. CLI Settings use the same 120-second default.
- **Retry temporary errors:** Python's `retry_transient` defaults to `False`; CLI Settings default to on. When enabled, CircuitGen makes one extra request for eligible temporary errors.
- **Clarifications:** Python's `clarify` defaults to `False`; CLI Settings default to on. When enabled, the provider may ask one short question when essential wiring details are unclear.
- **Model fallback:** CircuitGen does not automatically switch to another model. Select a model available to your account.
- **Netlist correction:** If a generated netlist fails validation, CircuitGen can make up to two correction attempts after the initial response. This limit is fixed.

Review generated values and connections before using a schematic. Validation and rendering do not guarantee that a circuit will operate as intended.
