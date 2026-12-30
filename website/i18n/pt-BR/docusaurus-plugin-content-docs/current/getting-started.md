---
title: Primeiros passos
description: Instale o CircuitGen e crie um esquemático de circuito com Python ou pela CLI. Saiba como configurar a IA, renderizar netlists offline, validar circuitos e diagnosticar problemas.
---

import useBaseUrl from '@docusaurus/useBaseUrl';
import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Primeiros passos

<div className="docs-reading-time"><strong>Tempo de leitura</strong><span>~4-6 min</span></div>

<div className="docs-tldr">
  <strong>Resumo</strong>
  <ul>
    <li><strong>Instale:</strong> Execute <code>python -m pip install circuitgen</code> com Python 3.10 ou mais recente.</li>
    <li><strong>Abra a CLI:</strong> Execute <code>circuit</code> e escolha Generate, Render ou Validate. Generate exige um provedor de IA, um modelo e uma chave de API; Render e Validate funcionam offline.</li>
    <li><strong>Use em Python:</strong> Chame <code>generate()</code> para descrições em texto ou <code>from_netlist()</code>, <code>validate()</code> e <code>render()</code> para netlists em JSON.</li>
    <li><strong>Diagnostique a instalação:</strong> Execute <code>python -m circuitgen doctor</code> se o CircuitGen ou o comando <code>circuit</code> não funcionar.</li>
  </ul>
</div>

O CircuitGen é uma biblioteca Python e uma CLI que gera esquemáticos de circuitos a partir de descrições em texto ou de netlists.

Quer testar a renderização de netlists no navegador, sem instalar o CircuitGen? O [CircuitGen Playground](https://circuitgen.vercel.app/playground) é um editor interativo de netlists em JSON que renderiza esquemáticos, permite personalizar a aparência e oferece downloads em SVG, PNG, PDF e JSON. A renderização de netlists funciona sem chave de API; a geração por IA a partir de linguagem natural não faz parte do Playground.

## Instalação {#install}

A [página de download](/download) lista as versões independentes disponíveis e as opções de instalação com Python. Escolha o pacote Python se um projeto precisar importar `circuitgen`. Escolha uma versão independente, quando houver uma para o seu sistema, para executar a CLI com o ambiente Python que já vem incluído.

### Instalar com Python {#install-with-python}

Instale a biblioteca e a CLI juntas usando Python 3.10 ou mais recente. Use um ambiente virtual para as dependências do projeto.

```sh
python -m pip install circuitgen
```

Para instalar a CLI de forma isolada, use um destes comandos:

```sh
pipx install circuitgen
uv tool install circuitgen
```

As duas ferramentas disponibilizam o comando `circuit` e mantêm as dependências em um ambiente separado. Projetos Python ainda precisam ter o CircuitGen instalado no próprio ambiente.

### Abrir o aplicativo para desktop {#launch-the-desktop-application}

Instale as dependências opcionais do PySide6 no seu ambiente virtual:

```sh
python -m pip install "circuitgen[desktop]"
circuitgen-desktop
```

Se estiver usando uma cópia do código-fonte, execute `python -m pip install -e ".[desktop]"`. Você também pode abrir o aplicativo com `python -m circuitgen.desktop`.

A janela de boas-vindas tem seis ações. **Generate** cria um rascunho de netlist a partir de uma descrição e mostra uma prévia do esquemático. **Edit** abre uma netlist em JSON e propõe alterações para você revisar. As duas permitem salvar um arquivo JSON separado. Defina o provedor e o modelo em **Settings** e use uma credencial salva pela CLI ou a variável de ambiente com a chave de API do provedor. **Help** abre uma janela com links para a documentação.

**Render** abre uma netlist em JSON em uma janela própria do editor e exibe o esquemático. **Validate** abre o editor com diagnósticos da estrutura e resultados das regras elétricas. As duas ações funcionam offline. **File → New netlist** e **Open…** abrem janelas separadas do editor. Clique duas vezes no nome do arquivo para escolher outro. Enter confirma e Escape cancela. O novo nome de um circuito já salvo passa a ser o nome sugerido na próxima vez que você salvar.

Use o menu **Save** da barra de ferramentas ou **File → Save as…** para exportar um esquemático, uma netlist ou uma lista de materiais. **File → Save** salva a netlist atual em JSON. **Customization** controla as cores, a visibilidade e a otimização do layout do esquemático. Por padrão, a prévia mostra os elementos do esquemático em preto sobre branco nos dois temas. As exportações em SVG, PNG e PDF têm fundo transparente por padrão e respeitam as cores e o fundo que você definir. Use **Hide editor** no cabeçalho Preview para que o esquemático ocupe toda a área de trabalho e use o mesmo controle para mostrar o editor novamente.

Clique em um arquivo em **Recent Circuits**, ou selecione-o e pressione Enter, para reabri-lo diretamente em outra janela do editor. Use **Open** abaixo da lista para procurar outra netlist em JSON. A lista fica salva no diretório de configuração do CircuitGen. Clique com o botão direito em um arquivo para removê-lo ou use **Clear list** para remover todos os itens. Essas ações alteram apenas a lista. **Close window** volta à tela de boas-vindas depois que o último editor é fechado. Use **View** para trocar o tema do aplicativo.

Use `circuit` para a interface de terminal ou `import circuitgen` em Python. Os dois funcionam com a instalação padrão.

### Instalar a CLI independente {#install-the-standalone-cli}

O CircuitGen 1.4.1 oferece downloads independentes para várias plataformas. Todas as versões independentes incluem o próprio ambiente Python, portanto não é preciso instalar o Python separadamente para executar a CLI. Consulte a [página de download](/download) para ver os arquivos atuais, as opções de arquitetura, as etapas de configuração e as somas de verificação SHA-256.

| Plataforma | Downloads disponíveis |
| --- | --- |
| Windows | Instalador `.exe` ou `.zip` portátil, para x64 e ARM64. O Windows pode exibir um aviso ou bloquear qualquer um dos downloads. |
| macOS | Homebrew Cask ou `.tar.gz` portátil para Intel ou Apple Silicon. O macOS pode exibir um aviso ou bloquear o CircuitGen na primeira execução. |
| Linux | `.deb` para Debian ou Ubuntu, `.rpm` para Fedora ou distribuições da família RHEL, ou `.tar.gz` portátil, para x64 e ARM64. |
| ChromeOS | Instale o mesmo `.deb` do Linux no ambiente de desenvolvimento Linux. Escolha x64 ou ARM64 de acordo com o contêiner. |

### Verificar e gerenciar a instalação {#verify-and-manage-the-installation}

Abra um novo terminal e execute `circuit --version`. Em seguida, execute `circuit` para abrir a CLI interativa. Se você baixou uma versão portátil, execute `./circuit` no macOS ou no Linux, ou `.\circuit.exe` no PowerShell, a partir da pasta extraída. Adicione essa pasta ao PATH para usar o comando de qualquer lugar. No Windows, o instalador oferece uma opção para configurar o PATH.

Se houver mais de uma instalação, execute `where.exe circuit` no Windows ou `command -v circuit` no macOS ou no Linux para ver qual executável o terminal usa. Execute `circuit doctor` a partir da instalação desejada para verificar o ambiente de execução e as configurações.

| Método de instalação | Atualizar | Desinstalar |
| --- | --- | --- |
| pip | `python -m pip install --upgrade circuitgen` | `python -m pip uninstall circuitgen` |
| pipx | `pipx upgrade circuitgen` | `pipx uninstall circuitgen` |
| uv | `uv tool upgrade circuitgen` | `uv tool uninstall circuitgen` |
| Homebrew Cask | `brew upgrade --cask circuitgen` | `brew uninstall --cask circuitgen` |
| Instalador do Windows | Execute o instalador mais recente. | Use **Aplicativos instalados** nas Configurações do Windows. |
| DEB ou RPM | Instale o pacote mais recente com o mesmo gerenciador de pacotes. | Use `sudo apt remove circuitgen` ou `sudo dnf remove circuitgen`. |
| Arquivo portátil | Extraia a nova versão em uma pasta separada e atualize o PATH, se necessário. | Remova a pasta extraída e a entrada dela no PATH, se você a adicionou. |

O plano de empacotamento atual não inclui um instalador PKG para macOS. Quem usa macOS pode instalar o Cask pelo [tap do Homebrew](https://github.com/ishaan-kumar0/homebrew-circuitgen) ou usar o arquivo portátil.

## Biblioteca Python ou CLI? {#python-library-or-cli}

Use a **biblioteca Python** quando um script precisar gerar, validar ou renderizar um circuito e trabalhar com a netlist ou o SVG retornado. Use a **CLI interativa** para descrever um circuito, abrir arquivos JSON e escolher configurações no terminal. Os **comandos diretos da CLI** fazem as mesmas tarefas a partir de scripts ou do shell. As duas interfaces compartilham o mesmo mecanismo de validação e renderização.

## Gere seu primeiro esquemático {#generate-your-first-schematic}

Crie um esquemático a partir da descrição de um circuito. Para isso, é preciso ter um provedor de IA configurado e a chave de API dele. Todos os métodos abaixo usam a mesma descrição, mas o resultado da IA pode variar; por isso, confira os valores e as conexões.

<Tabs defaultValue="interactive" groupId="getting-started-generate">
<TabItem value="interactive" label="CLI interativa">

Abra o aplicativo no terminal:

```sh
circuit
```

Selecione **Generate**, digite a descrição abaixo, escolha um arquivo de saída e inicie a geração. Na primeira execução, você pode configurar um provedor; também é possível fazer isso em Settings.

**Descrição**

```text
A 9 V battery connected to a red LED through a 360 Ω resistor.
```

<div className="docs-schematic"><img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Exemplo de esquemático com bateria, resistor e LED" /><img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Exemplo de esquemático com bateria, resistor e LED" /></div>

</TabItem>
<TabItem value="command" label="Comandos diretos">

Passe a descrição diretamente. Substitua os marcadores de provedor e modelo por valores disponíveis para a sua conta:

```sh
circuit generate "A 9 V battery connected to a red LED through a 360 Ω resistor." --provider YOUR_PROVIDER --model YOUR_MODEL_ID -o led.svg
```

<div className="docs-schematic"><img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Exemplo de esquemático com bateria, resistor e LED" /><img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Exemplo de esquemático com bateria, resistor e LED" /></div>

</TabItem>
<TabItem value="python" label="Python">

Passe a descrição para `generate()`. Defina a chave de API do provedor em uma variável de ambiente e substitua os dois marcadores por um ID de provedor e um modelo disponíveis para a sua conta:

```python
from circuitgen import generate

generate(
    "A 9 V battery connected in series with a 360 Ω resistor and a red LED.",
    provider="YOUR_PROVIDER",  # Replace with your provider.
    model="YOUR_MODEL_ID",     # Replace with a model available to your key.
    api_key="YOUR_API_KEY",    # Replace with your provider's API key.
    output="led.svg"
)
```

<div className="docs-schematic"><img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Exemplo de esquemático com bateria, resistor e LED" /><img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Exemplo de esquemático com bateria, resistor e LED" /></div>

</TabItem>
</Tabs>

A ilustração mostra a netlist verificada do exemplo com LED, renderizada pelo CircuitGen. Ela é uma amostra do circuito pretendido, não uma garantia de que todo provedor de IA retorne um JSON idêntico.

## Renderizar e validar netlists {#render-and-validate-netlists}

O CircuitGen também pode verificar e desenhar uma netlist em JSON sem chave de API nem acesso à internet. Baixe este arquivo já testado, salve-o como `led.json` e experimente uma das ações:

<a className="docs-download" href={useBaseUrl('/examples/led.json')} download="led.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Baixar led.json</a>

<Tabs defaultValue="interactive" groupId="getting-started-netlist">
<TabItem value="interactive" label="CLI interativa">

```sh
circuit
```

Selecione **Render**, abra `led.json` e salve o esquemático. Depois, volte à tela inicial, selecione **Validate** e abra o mesmo arquivo para ver as verificações sem criar outra imagem.

</TabItem>
<TabItem value="command" label="Comandos diretos">

```sh
circuit render led.json -o led.svg
circuit validate led.json
```

</TabItem>
<TabItem value="python" label="Python">

```python
import json
from pathlib import Path
from circuitgen import from_netlist, validate

netlist = json.loads(Path("led.json").read_text(encoding="utf-8"))
result = from_netlist(netlist, output="led.svg")
check = validate(netlist)
print(check.valid, check.errors)
```

</TabItem>
</Tabs>

## Exportar o circuito {#export-the-circuit}

Execute `circuit export led.json -o led.kicad_sch` para editar o circuito do LED no KiCad. Guarde `led.json` para alterações futuras no CircuitGen. Para SPICE, comece pelo [filtro RC](/exports.md#export-a-circuit). O LED exige um modelo de dispositivo que o CircuitGen não fornece.

## Solução de problemas {#troubleshooting}

Comece pelo comando doctor, mesmo que `circuit` não abra:

```sh
python -m circuitgen doctor
```

Ele informa **PASS**, **WARNING** ou **FAIL** para o Python, o pacote instalado, o executável, o PATH, as dependências, a configuração, as credenciais e o terminal. Leia **Suggested Actions** abaixo do resumo. Um aviso pode indicar um recurso limitado, como a indisponibilidade do armazenamento seguro de chaves; uma falha precisa ser corrigida.

Se o comando `circuit` ainda não funcionar, `python -m circuitgen` abre o mesmo aplicativo interativo usando a instalação atual do Python. O nome do módulo é **circuitgen**.

### `circuit` não é encontrado {#circuit-is-not-found}

Se **Console Launcher** passar, mas **PATH Resolution** falhar ou exibir um aviso, o executável existe, mas este terminal não encontra o correto. No Windows, verifique antes de alterar qualquer coisa e execute a configuração se for necessário:

```sh
python -m circuitgen setup-path --check
python -m circuitgen setup-path
```

Depois, reinicie o terminal. No macOS ou no Linux, adicione ao PATH o diretório de scripts instalado ou siga as etapas de ativação do seu ambiente. `python -m circuitgen` pode abrir o aplicativo enquanto você corrige o PATH.

### Ambiente Python incorreto {#wrong-python-environment}

Se **Python Version**, **Python Environment Type** ou **CircuitGen Package** mostrar uma versão ou um local inesperado, ative o ambiente desejado e instale com o Python dele:

```sh
python -m pip install circuitgen
```

Execute o doctor novamente com o mesmo `python` para confirmar os locais do pacote e do executável.

### Dependências ausentes ou falta de acesso às configurações {#missing-dependencies-or-settings-access}

Se uma verificação **Dependency** falhar, tente `python -m pip install --upgrade circuitgen`; se o problema continuar, tente `python -m pip install --force-reinstall circuitgen`. Se **Config Directory** exibir um aviso, verifique se é possível gravar no diretório informado. Se **Credential Storage** exibir um aviso, use a variável de ambiente do provedor em vez de salvar uma chave em Settings.

### Erros do provedor ou da geração {#provider-or-generation-errors}

Se a chave for inválida ou estiver ausente, confira o provedor selecionado em Settings e a chave ou variável de ambiente correspondente. Se um modelo não estiver disponível ou uma cota tiver se esgotado, verifique a conta do provedor e escolha um modelo disponível. Se a geração retornar uma netlist inválida, analise o erro de validação informado e as conexões geradas; tente uma descrição mais clara ou outro modelo. A renderização e a validação continuam funcionando offline.
