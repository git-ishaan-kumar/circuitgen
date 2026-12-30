---
title: Python
description: Use as funções Python do CircuitGen para gerar esquemáticos a partir de descrições ou netlists, validar conexões, renderizar em SVG, PNG e PDF e personalizar a aparência.
---

import useBaseUrl from '@docusaurus/useBaseUrl';

# Python

<div className="docs-reading-time"><strong>Tempo de leitura</strong><span>~4-7 min</span></div>

<div className="docs-tldr">
  <strong>Resumo</strong>
  <ul>
    <li><strong>Gerar a partir de texto:</strong> <code>generate(description, provider=..., model=..., api_key=..., output=...)</code> exige um provedor e um modelo explícitos, acesso à internet e uma chave passada com <code>api_key=</code> ou definida na variável de ambiente do provedor.</li>
    <li><strong>Trabalhar com JSON:</strong> <code>from_netlist(netlist, output_format=...)</code> valida a netlist e salva <code>circuit.svg</code> no diretório atual, sem chave de API. Passe <code>output=None</code> para manter o resultado na memória.</li>
    <li><strong>Verificar ou desenhar:</strong> <code>validate(netlist)</code> informa erros estruturais e as verificações elétricas disponíveis; a função não simula o circuito. <code>render(netlist, output_format=...)</code> retorna texto SVG por padrão e pode retornar bytes PNG ou PDF.</li>
    <li><strong>Padrões:</strong> <code>generate()</code> salva em SVG no diretório atual e usa um tempo limite de 120 segundos por solicitação. Defina <code>output</code>, <code>output_format</code> e <code>timeout</code> para alterar esses valores.</li>
  </ul>
</div>

Os exemplos offline abaixo usam este pequeno circuito com LED. Baixe-o como `led.json`:

<a className="docs-download" href={useBaseUrl('/examples/led.json')} download="led.json"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2v8m0 0 3-3m-3 3L5 7M3 12v2h10v-2" /></svg> Baixar led.json</a>

Carregue o arquivo uma vez no início do script:

```python
import json
from pathlib import Path

netlist = json.loads(Path("led.json").read_text(encoding="utf-8"))
```

## Verificar uma netlist com `validate()` {#check-a-netlist-with-validate}

Chame `validate()` quando quiser encontrar componentes ausentes, pinos inválidos ou outros erros de conexão antes de desenhar. A função recebe um dicionário de netlist e não cria nenhum arquivo.

```python
from circuitgen import validate

check = validate(netlist)
if check.valid:
    print("Netlist is valid")
else:
    print(check.errors)
```

O `ValidationResult` retornado inclui:

- `valid`: se a validação estrutural foi aprovada.
- `errors`: os problemas estruturais encontrados, se houver.
- `electrical_report`: as verificações elétricas executadas.

A validação não simula o circuito nem garante a segurança elétrica.

## Gerar esquemáticos a partir de netlists com `from_netlist()` {#generate-schematics-from-netlists-with-from_netlist}

Use `from_netlist()` quando você já tiver uma netlist e quiser um esquemático salvo, além de acesso às conexões e ao SVG. A função valida e renderiza a netlist sem chave de API nem acesso à internet.

```python
from circuitgen import from_netlist

result = from_netlist(netlist, output="led.svg")
print(result.output_path)
```

Por padrão, `from_netlist()` salva `circuit.svg` no diretório de trabalho atual. Você pode alterar a saída com:

- `output="path/to/file.svg"` para escolher um nome de arquivo ou diretório.
- A extensão do arquivo (`.svg`, `.png` ou `.pdf`) para escolher o formato.
- `output_format="png"` ou `output_format="pdf"` para escolher o formato explicitamente.

O dicionário de entrada não é alterado.

<div className="docs-schematic docs-schematic--compact">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Circuito com LED renderizado" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Circuito com LED renderizado" />
</div>

## Gerar esquemáticos a partir de descrições com `generate()` {#generate-schematics-from-descriptions-with-generate}

Use `generate()` quando quiser descrever um circuito com palavras. O provedor cria uma netlist; o CircuitGen a verifica, renderiza e salva o esquemático. Isso exige acesso à internet e uma chave de API do provedor escolhido.

### Configurar sua chave {#set-up-your-key}

Escolha uma destas opções para fornecer a chave de API. Use a variável de ambiente indicada para o seu provedor (consulte [Provedores de IA](/ai-providers.md)) ou passe a chave para `generate()` com `api_key=`. A biblioteca Python não lê chaves salvas em Settings na CLI. Evite colocar chaves reais diretamente no código-fonte.

### Opção 1: definir uma variável de ambiente no shell {#option-1-set-an-environment-variable-in-your-shell}

Defina a variável de ambiente do provedor antes de iniciar o Python:

```sh
# macOS or Linux
export YOUR_PROVIDER_API_KEY="YOUR_API_KEY"
```

```powershell
# PowerShell
$env:YOUR_PROVIDER_API_KEY = "YOUR_API_KEY"
```

### Opção 2: carregar um arquivo `.env` {#option-2-load-a-env-file}

Use um pacote como `python-dotenv` para carregar o arquivo. O CircuitGen não lê arquivos `.env` por conta própria. Instale `python-dotenv` e carregue o arquivo antes de chamar `generate()`:

```sh
python -m pip install python-dotenv
```

```dotenv
YOUR_PROVIDER_API_KEY=your-key-here
```

```python
import os
from dotenv import load_dotenv
from circuitgen import generate

load_dotenv()
result = generate(
    "A battery powering an LED through a resistor.",
    provider="YOUR_PROVIDER",
    model="YOUR_MODEL_ID",
    api_key=os.environ["YOUR_PROVIDER_API_KEY"],
)
```

### Opção 3: passar a chave para `generate()` {#option-3-pass-the-key-to-generate}

Use esta opção quando o aplicativo obtiver a chave de um gerenciador de segredos ou de outra fonte segura:

```python
result = generate(
    "A battery powering an LED through a resistor.",
    provider="YOUR_PROVIDER",
    model="YOUR_MODEL_ID",
    api_key=api_key,
)
```

### Escolher um provedor e um modelo {#choose-a-provider-and-model}

Passe `provider` e `model` quando quiser uma combinação específica. O ID do modelo deve estar disponível para a sua chave:

```python
from circuitgen import generate

result = generate(
    "A 9 V battery connected in series with a 360 Ω resistor and a red LED.",
    provider="YOUR_PROVIDER",  # Replace with your provider.
    model="YOUR_MODEL_ID",     # Replace with a model available to your key.
    api_key="YOUR_API_KEY",    # Replace with your provider's API key.
    output="led.svg"
)
print(result.output_path)
```

Substitua os marcadores de provedor e modelo por valores que a sua conta possa usar e forneça a chave de API desse provedor por meio de uma das opções acima. `provider` e `model` são obrigatórios; o CircuitGen não escolhe nenhum dos dois automaticamente. Um modelo ou uma chave salvos em Settings na CLI não são usados pela biblioteca Python.

`generate()` usa estes padrões:

- **Saída:** `circuit.svg` no diretório de trabalho atual. Defina `output="path/to/file.svg"` para escolher outro caminho.
- **Formato:** SVG. Escolha PNG ou PDF pela extensão do arquivo ou com `output_format`.
- **Tempo limite:** 120 segundos. Defina `timeout=60` para usar 60 segundos, por exemplo.
- **Novas tentativas e esclarecimentos:** ambos desativados. Ative-os com `retry_transient=True` ou `clarify=True`.

Revise os valores e as conexões gerados antes de usar um projeto.

## Editar uma netlist com `edit()` {#edit-a-netlist-with-edit}

`edit()` aceita um dicionário de netlist, o caminho de um arquivo JSON (uma string ou `Path`) ou uma string com um objeto JSON. A função envia a netlist e uma instrução ao provedor de IA selecionado. Ela retorna um `EditResult` com uma proposta estruturalmente válida, uma lista de alterações e um relatório das regras elétricas.

```python
from circuitgen import edit, export_netlist, load_netlist

original = load_netlist("rc_low_pass.json")
result = edit(original, "Change R1 to 3.3 kOhm", provider="gemini", model="YOUR_MODEL_ID")
for change in result.changes:
    print(change.entity, change.reference, change.before, change.after)
print(result.electrical_report.format_text())
export_netlist(result.netlist, output="edited.json")
```

Defina a chave do provedor como em `generate()` ou passe `api_key=`. O dicionário original continua disponível para comparação. Revise a proposta antes de salvá-la ou renderizá-la. `ProviderRequestError` informa falhas do provedor, `EditProposalError` indica dados de edição malformados e `EditValidationError` indica que a alteração proposta é inválida. Uma lista de alterações vazia significa que a edição não mudou nada.

## Criar uma lista de materiais com `bom()` {#build-a-bill-of-materials-with-bom}

`bom()` valida uma netlist e retorna um `BomResult` determinístico. A operação é offline e não modifica a netlist. Peças físicas, itens cuja condição física é desconhecida e elementos ideais ou virtuais excluídos são representados separadamente.

```python
from circuitgen import bom, bom_csv, bom_json, load_netlist

netlist = load_netlist("led.json")
result = bom(netlist, series="E24")
print(bom_json(result))
with open("led-bom.csv", "w", encoding="utf-8", newline="") as output:
    output.write(bom_csv(result))
```

Passe objetos `PartMetadata` opcionais em um mapeamento indexado pela referência do componente para informar fabricante, número da peça, footprint, tolerância, especificação nominal ou condição física. Valores nominais iguais, por si só, não comprovam que as peças são idênticas. As peças são agrupadas somente quando o fabricante, o número da peça, o valor, os pinos e as especificações fornecidas são explícitos e coincidem. `bom_table(result)` gera uma saída em texto simples para o terminal.

Fontes ideais e componentes virtuais aparecem em `excluded`. Baterias ambíguas e peças personalizadas sem condição física conhecida aparecem em `unknown`. O relatório preserva os valores e as referências originais em todas as categorias.

As sugestões de valores preferenciais são opcionais. Para valores positivos compatíveis de resistores, capacitores e indutores, o CircuitGen informa o valor mais próximo em E6, E12, E24 ou E96 e a diferença percentual com sinal. Em caso de empate, o menor valor é escolhido. As sugestões não alteram a entrada. Verifique as especificações nominais dos componentes e o comportamento resultante do circuito antes de usar um valor sugerido.

## Trabalhar com `CircuitResult` {#work-with-circuitresult}

`generate()` e `from_netlist()` retornam um `CircuitResult`. Você pode usá-lo depois de salvar um arquivo ou guardá-lo para outra exportação.

| Atributo | O que contém |
| --- | --- |
| `svg` | O esquemático como texto SVG, mesmo que você tenha salvado em PNG ou PDF. |
| `netlist` | A netlist com os valores de componentes reconhecidos já normalizados. |
| `model` | O modelo do circuito interpretado e suas conexões. |
| `output_path` | O caminho do arquivo salvo ou `None` quando nenhum arquivo foi salvo. |
| `output_format` | O formato selecionado: `svg`, `png` ou `pdf`. |
| `electrical_report` | As verificações elétricas realizadas no circuito. |

Use estes métodos para trabalhar com o resultado:

- `save(path)`: salva o esquemático em um arquivo. A extensão seleciona SVG, PNG ou PDF.
- `encode(format)`: retorna o conteúdo diretamente, como texto SVG ou bytes PNG/PDF.

```python
result.save("led.pdf")
pdf_bytes = result.encode("pdf")
```

Para não gravar o arquivo inicial, passe `output=None` para `generate()` ou `from_netlist()`. Você pode salvar o resultado retornado mais tarde. Se `from_netlist()` não conseguir renderizar uma entrada, a função lança `NetlistRenderError`; o atributo `netlist` da exceção mantém a entrada fornecida.

## Exportar uma netlist {#export-a-netlist}

Use `export_netlist()` para gravar uma netlist em um formato selecionado ou `encode_netlist()` para retornar o conteúdo codificado na memória. As duas aceitam um dicionário de netlist, incluindo o `result.netlist` de `generate()`. Para solicitar um dicionário sem renderizar uma imagem, chame `generate_netlist(prompt, provider=..., model=...)` com as mesmas credenciais do provedor.

O exemplo a seguir usa `led.json` e o [filtro RC passa-baixas](/examples.md#rc-low-pass-filter). Ele funciona offline.

```python
from circuitgen import SpiceOptions, encode_netlist, export_netlist, load_netlist

led = load_netlist("led.json")
sheet = export_netlist(led, output="led.kicad_sch")
print(sheet.device_map)
json_text = encode_netlist(led, output_format="json").content

rc = load_netlist("rc_low_pass.json")
deck = export_netlist(
    rc, output="filter.cir",
    spice=SpiceOptions(reference_net="RETURN", ac_phase_degrees={"V1": 0}),
)
print(deck.net_map)
```

- **JSON:** preserva os valores dos componentes, as conexões e as listas de pinos explícitas que você forneceu. A validação estrutural é executada sem desenhar o circuito.
- **KiCad:** cria um esquemático editável de uma única folha com símbolos incorporados. Consulte o [guia de exportação](/exports.md#component-support) para ver as peças compatíveis e a numeração dos pinos. Os símbolos incorporados usam pinos do tipo elétrico passivo, e o KiCad pode exibir avisos sobre o registro da biblioteca. Revise a pinagem dos encapsulamentos e atribua os footprints separadamente.
- **SPICE:** exporta componentes passivos e fontes ideais e permite associar modelos explicitamente a outras peças. Consulte o [guia de exportação para SPICE](/exports.md#spice) para saber sobre nós de referência, fase CA e modelos externos. A exportação não executa um simulador nem adiciona comandos de análise.
- **Imagens:** use `image=ImageOptions(color="#336699", optimize=True)` para SVG, PNG ou PDF. Importe `ImageOptions` de `circuitgen`.

Para substituir arquivos existentes, é preciso usar `overwrite=True`. Componentes incompatíveis lançam `ExportError` com um `diagnostic` estruturado. Consulte `result.diagnostics` nas exportações bem-sucedidas. Use `validate()` separadamente para obter os resultados elétricos. Consulte a [API de exportação](/api#export-netlist) para ver os tipos de retorno e as opções.

`CircuitResult.save()` grava imagens. Para JSON, KiCad ou SPICE, passe `result.netlist` para `export_netlist()`. Use `load_netlist()` diretamente para exportar o arquivo original sem renderizar antes. Consulte o [guia de exportação](/exports.md) para saber sobre a configuração de desenvolvimento e os componentes compatíveis.

## Renderizar esquemáticos com `render()` {#render-schematics-with-render}

Use `render()` quando precisar apenas do conteúdo da imagem final, sem um arquivo nem um `CircuitResult`. A função aceita um dicionário de netlist ou um `CircuitModel` validado.

```python
from circuitgen import render

svg_text = render(netlist)                        # SVG text by default
png_bytes = render(netlist, output_format="png")  # Image bytes
```

`render()` também aceita PDF e retorna os bytes. Os parâmetros opcionais incluem:

- `output_format`: escolha `svg`, `png` ou `pdf`; o padrão é SVG.
- `style`: passe um `SchematicStyle` para personalizar a aparência.
- `optimize=True`: ative a otimização opcional do layout.

Consulte [Customization](/customization.md) para personalizar o estilo e a [referência da API](/api) para ver a lista completa de parâmetros.
