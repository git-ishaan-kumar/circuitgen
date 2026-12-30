---
title: Provedores de IA
description: Configure chaves de API e IDs de modelos dos provedores para gerar esquemáticos de circuitos com IA em Python e na CLI do CircuitGen.
---

import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Provedores de IA

<div className="docs-reading-time"><strong>Tempo de leitura</strong><span>~3-4 min</span></div>

<div className="docs-tldr">
  <strong>Resumo</strong>
  <ul>
    <li><strong>Escolha o provedor e o modelo:</strong> Em Python, <code>provider</code> e <code>model</code> são obrigatórios em toda chamada a <code>generate()</code>. A CLI interativa salva a seleção em Settings; as opções da CLI direta têm prioridade sobre os valores salvos. O CircuitGen não escolhe um provedor ou modelo padrão.</li>
    <li><strong>Forneça uma chave:</strong> Python aceita <code>api_key=</code> ou a variável de ambiente do provedor; o parâmetro explícito tem prioridade. Python não lê chaves salvas pela CLI. A CLI verifica primeiro o ambiente e depois o armazenamento de credenciais do sistema operacional.</li>
    <li><strong>Exemplos de shell:</strong> No PowerShell, defina <code>$env:PROVIDER_KEY_VARIABLE="YOUR_API_KEY"</code>; no Bash, use <code>export PROVIDER_KEY_VARIABLE="YOUR_API_KEY"</code>. Substitua o nome da variável pelo indicado para o seu provedor.</li>
    <li><strong>Outras opções em Python:</strong> Carregue um arquivo <code>.env</code> do projeto com <code>python-dotenv</code> ou passe uma chave de um gerenciador de segredos com <code>api_key=</code>. O CircuitGen não carrega arquivos <code>.env</code> por conta própria.</li>
    <li><strong>Padrões das solicitações:</strong> O tempo limite é de 120 segundos. Em Python, as novas tentativas e os pedidos de esclarecimento vêm desativados por padrão; as configurações da CLI ativam os dois. O CircuitGen não troca de modelo automaticamente e faz no máximo duas tentativas de correção da netlist.</li>
  </ul>
</div>

## Provedores compatíveis {#supported-providers}

Cada provedor exige uma conta e uma chave de API próprias. Use o link da coluna Chaves de API para abrir a página oficial de chaves de cada um.

| Provedor | ID | Variável da chave | Chaves de API |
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

## Configurar um provedor {#configure-a-provider}

O CircuitGen não escolhe um provedor ou modelo automaticamente. Escolha os dois em cada chamada em Python ou salve-os em Settings na CLI. Use um ID de modelo retornado pela lista de modelos do provedor ou indicado na documentação da API dele. O fato de um modelo aparecer na lista não garante que a sua conta possa usá-lo em todas as solicitações.

<Tabs defaultValue="interactive" groupId="provider-setup">
<TabItem value="interactive" label="CLI interativa">

1. Execute `circuit` e abra **Settings → AI Providers**. Na primeira execução, escolha **Set up AI generation**.
2. Selecione um provedor.
3. Escolha **Manage API key** para inserir uma chave. Selecione **Verify and save key** para testá-la ou **Save without verification** para guardá-la no armazenamento seguro de credenciais do sistema operacional.
4. Escolha **Browse models** para listar os modelos disponíveis para a chave ou digite um ID de modelo e salve-o.
5. Use **Test connection** para verificar a chave. Isso testa a autenticação; não garante que todas as solicitações ao modelo funcionem.

Se a variável de ambiente de um provedor estiver definida, o CircuitGen a usa antes de uma chave guardada no armazenamento seguro. As chaves inseridas em Settings na CLI não são usadas pela biblioteca Python.

</TabItem>
<TabItem value="command" label="CLI direta">

Defina uma chave na variável de ambiente do provedor ou salve-a em Settings na CLI interativa. Quando as duas existirem, a variável de ambiente terá prioridade sobre a chave salva.

**Windows PowerShell:**

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"
circuit generate "A battery powering an LED through a resistor." --provider openai --model YOUR_MODEL_ID -o led.svg
```

**Bash no macOS ou no Linux:**

```sh
export OPENAI_API_KEY="YOUR_API_KEY"
circuit generate "A battery powering an LED through a resistor." --provider openai --model YOUR_MODEL_ID -o led.svg
```

- `--provider` e `--model` substituem o provedor e o modelo salvos nesta execução.
- Se um deles for omitido, o CircuitGen usará o valor salvo para o provedor selecionado. Uma configuração nova não tem provedor nem modelo selecionado, então escolha-os em Settings ou passe as duas opções.
- Se você escolher um provedor diferente do que está salvo, informe também `--model`.
- A chave de API vem primeiro da variável de ambiente desse provedor e depois do armazenamento seguro de credenciais da CLI.
- A CLI não carrega arquivos `.env`. Para usar um, carregue antes o valor no ambiente do shell ou salve a chave em Settings.

</TabItem>
<TabItem value="python" label="Python">

Python não lê chaves salvas pela CLI. Escolha uma destas formas de fornecer a chave. Os exemplos usam a OpenAI; substitua a variável pela indicada para o seu provedor. Se você passar `api_key=` e também definir uma variável de ambiente, `api_key=` terá prioridade.

**Opção 1: definir uma variável de ambiente no shell.** Inicie o script Python no mesmo terminal; o CircuitGen lê automaticamente a variável do provedor, então você pode omitir `api_key=`. Substitua `OPENAI_API_KEY` pela variável indicada para o seu provedor.

**Windows PowerShell:**

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"
```

**Bash no macOS ou no Linux:**

```sh
export OPENAI_API_KEY="YOUR_API_KEY"
```

**Opção 2: colocar a chave em um arquivo `.env`.** Crie um arquivo de texto simples chamado `.env` na pasta do projeto, ao lado do script Python. Adicione uma linha com o nome da variável de ambiente do seu provedor:

```dotenv
OPENAI_API_KEY=YOUR_API_KEY
```

Não faça commit desse arquivo no Git. Instale `python-dotenv` e chame `load_dotenv()` antes de `generate()`. Isso carrega o valor do `.env` no ambiente do processo:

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

**Opção 3: passar a chave diretamente.** Isso é útil quando o aplicativo obtém a chave de um gerenciador de segredos. Prefira essa opção a escrever uma chave real no código-fonte:

```python
from circuitgen import generate

result = generate(
    "A battery powering an LED through a resistor.",
    provider="openai",
    model="YOUR_MODEL_ID",
    api_key=api_key,
)
```

Em Python, `provider` e `model` são obrigatórios. O CircuitGen não os escolhe automaticamente.

</TabItem>
</Tabs>

## Configurações das solicitações {#request-settings}

- **Tempo limite:** o padrão de `timeout` é 120 segundos; o valor deve ser maior que 0 e no máximo 600 segundos. Altere-o com `timeout=60`, por exemplo. As configurações da CLI usam o mesmo padrão de 120 segundos.
- **Nova tentativa em erros temporários:** em Python, o padrão de `retry_transient` é `False`; nas configurações da CLI, a opção vem ativada. Quando ativada, o CircuitGen faz uma solicitação extra para os erros temporários elegíveis.
- **Esclarecimentos:** em Python, o padrão de `clarify` é `False`; nas configurações da CLI, a opção vem ativada. Quando ativada, o provedor pode fazer uma pergunta curta se detalhes essenciais das ligações não estiverem claros.
- **Troca de modelo:** o CircuitGen não muda automaticamente para outro modelo. Selecione um modelo disponível para a sua conta.
- **Correção da netlist:** se uma netlist gerada falhar na validação, o CircuitGen poderá fazer até duas tentativas de correção após a resposta inicial. Esse limite é fixo.

Revise os valores e as conexões gerados antes de usar um esquemático. A validação e a renderização não garantem que um circuito funcione como pretendido.
