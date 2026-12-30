---
title: Linha de comando
description: Use a CLI do CircuitGen para gerar esquemáticos com IA, renderizar e validar netlists em JSON, gerenciar configurações e resolver problemas de instalação.
---

import useBaseUrl from '@docusaurus/useBaseUrl';

# Linha de comando

<div className="docs-reading-time"><strong>Tempo de leitura</strong><span>~9-14 min</span></div>

<div className="docs-tldr">
  <strong>Resumo</strong>
  <ul>
    <li><strong>CLI interativa:</strong> Execute <code>circuit</code> e escolha Generate (IA; exige provedor e modelo), Render (desenha um JSON) ou Validate (verifica um JSON). Render e Validate funcionam offline.</li>
    <li><strong>Comandos diretos:</strong> Use <code>circuit generate "DESCRIPTION" --provider ID --model ID</code>, <code>circuit render FILE.json</code>, <code>circuit validate FILE.json</code>, <code>circuit erc FILE.json</code> e <code>circuit symbols</code>. Use <code>--json</code> para uma saída estruturada da validação ou da ERC, <code>--fail-on-warning</code> para que avisos da ERC sejam tratados como falha, <code>-o FILE</code> para escolher o caminho de saída e <code>--force</code> para substituir um arquivo existente.</li>
    <li><strong>Chaves e modelos:</strong> Generate usa o provedor e o modelo salvos em Settings, a menos que você passe opções. As chaves vêm primeiro da variável de ambiente do provedor e depois do armazenamento seguro de credenciais da CLI. Configurações novas não têm provedor nem modelo selecionado.</li>
    <li><strong>Ajuda com a instalação:</strong> Execute <code>python -m circuitgen doctor</code> para verificar o Python, a instalação, o PATH, as dependências, as configurações e o armazenamento de credenciais.</li>
  </ul>
</div>

Com a CLI do CircuitGen, você pode gerar esquemáticos, renderizar netlists e verificar conexões a partir de um terminal.

## Abrir a CLI {#open-the-cli}

```sh
circuit
```

Para uma melhor visualização, use um terminal com pelo menos 80 colunas de largura e 24 linhas de altura.

## Navegação {#navigation}

Para mudar de tela e escolher opções na CLI interativa, use estas teclas:

| Tecla | Ação |
| --- | --- |
| ↑ / ↓ | Percorrer os menus |
| Enter | Escolher um item |
| Tab / Shift+Tab | Alternar entre os campos |
| Esc | Voltar ou cancelar |
| Ctrl+Q | Sair do CircuitGen |
| Ctrl+C / Ctrl+V | Copiar e colar texto |
| Ctrl+A | Selecionar todo o texto em um editor |

Em um editor de texto, Enter adiciona uma linha. Os atalhos da área de transferência podem variar conforme o terminal; se Ctrl+C ou Ctrl+V não funcionar, tente Ctrl+Shift+C ou Ctrl+Shift+V. Clicar com o botão direito em um texto selecionado o copia, e clicar com o botão direito em um espaço vazio cola no campo em foco.

## Gerar {#generate}

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-generate.png')} alt="Tela Generate do CircuitGen" /></div>

Escolha **Generate** na tela inicial. Essa ação usa um provedor de IA e exige acesso à internet, um provedor e um modelo selecionados e uma chave disponível em Settings na CLI ou na variável de ambiente do provedor.

1. **Descreva o circuito.** Informe os componentes e como eles se conectam. Use nomes claros de terminais ou pinos quando forem importantes.
2. **Escolha um provedor e um modelo.** A linha abaixo da descrição mostra a seleção atual. Selecione **Change provider / model** para alterá-la, consultar modelos, gerenciar a chave de API ou testar a conexão.
3. **Escolha um formato de exportação.** Mantenha o padrão ou selecione outro formato para este circuito. Defina a pasta de saída e o nome do arquivo.
4. Selecione **Generate schematic**. O CircuitGen solicita uma netlist e pode pedir esclarecimentos se algum detalhe das ligações não estiver claro. Uma netlist válida é aberta na [tela de revisão](#review-and-edit-a-netlist).

A tela de geração mostra o progresso da solicitação ao provedor. Se a geração falhar, ela mostra o erro do provedor ou da validação e mantém a descrição.

## Renderizar {#render}

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-render.png')} alt="Tela Render do CircuitGen" /></div>

Escolha **Render** para desenhar uma netlist em JSON existente. Essa ação usa o mecanismo local de esquemáticos e funciona sem chave de API nem conexão com a internet. Selecione um dos dois métodos de entrada:

- **Open JSON file:** escolha uma netlist existente no disco. Você pode digitar o caminho ou usar o navegador de arquivos.
- **Paste JSON:** insira a netlist diretamente no editor. Isso é útil para uma netlist pequena ou copiada de outra ferramenta.

Defina o diretório de saída, o nome do arquivo e o **Export format** e selecione **Render schematic**. As imagens são renderizadas e salvas diretamente. JSON, KiCad e SPICE abrem as [opções de exportação](#interactive-export) da netlist validada.

Depois da renderização, escolha **Open schematic**, **View netlist**, **Render another** ou **Back to home**. Se **Open schematic** não conseguir abrir um visualizador, o arquivo continuará salvo no caminho exibido.

A tela de revisão após a geração e a tela do esquemático salvo também oferecem **View bill of materials**. Essa opção abre a lista de materiais (BOM) da netlist atual e pode salvá-la em CSV ou JSON sem alterar as configurações de exportação do esquemático.

## Revisar e editar uma netlist {#review-and-edit-a-netlist}

Na tela inicial, escolha **Edit** e depois **Open JSON file** ou **Paste JSON**. Procure um arquivo, digite o caminho ou cole a netlist completa no editor de várias linhas. Escolha **Continue to Edit** para validá-la e abrir a tela de revisão. Digite uma instrução como "Change R1 to 2.2 kOhm" e selecione **Propose edit**. Revise o JSON atualizado, o resumo das alterações e os resultados elétricos antes de aceitar ou descartar a proposta. Depois de aceitar, use **Export schematic or netlist** para salvar o JSON ou renderizar uma imagem. Escolha outro nome de arquivo para manter o original intacto.

A tela de revisão também é aberta depois da geração. Para abri-la com um JSON existente, selecione **Review and edit netlist** em qualquer uma das telas de entrada de Render. Abrir a revisão e exportar uma netlist sem alterações funcionam offline.

1. Digite uma instrução como “Change R1 to 220 ohms” e selecione **Propose edit**. O CircuitGen envia a netlist atual e a instrução ao provedor configurado.
2. Revise os componentes e as redes alterados e, separadamente, os resultados das regras elétricas. Selecione **Accept edit** ou **Discard edit**. Pressione **Esc** durante uma solicitação para deixar de aguardar a proposta.
3. Repita conforme necessário. Selecione **Undo last edit** para restaurar a netlist aceita anteriormente.
4. Selecione **Export schematic or netlist**, confira o formato e o destino e selecione **Save export**. Volte da tela de exportação para continuar editando.
5. Selecione **View bill of materials** para consultar as peças da netlist atual ou salvar um arquivo CSV ou JSON.

## Exportação interativa {#interactive-export}

A CLI interativa pode exportar para SVG, PNG, PDF, JSON, KiCad e SPICE. Consulte o [guia de exportação](/exports.md) para ver os componentes compatíveis e as opções específicas de cada formato.

Defina **Settings → Output → Default export format** como SVG, PNG, PDF, JSON, KiCad (`.kicad_sch`) ou SPICE (`.cir`). **Generate** e os dois métodos de entrada de **Render** já vêm com esse formato selecionado e o listam primeiro. Selecionar outro formato atualiza a extensão sugerida do arquivo apenas nessa operação. Uma extensão digitada manualmente deve corresponder ao formato selecionado.

As exportações de imagem usam as preferências do esquemático, a abertura automática e a configuração opcional do arquivo JSON auxiliar. Escolha **Export as...** na tela do esquemático salvo para exportar novamente a netlist original.

Para JSON, KiCad e SPICE, confira o destino e selecione **Save export**. Use um caminho diferente do arquivo JSON de entrada. Para SPICE, informe a rede de referência do nó `0` ou deixe o campo em branco se houver um símbolo de terra conectado. Informe, em graus, a fase de pequenos sinais de cada fonte de tensão CA.

Revise os diagnósticos e ajuste as opções ou escolha explicitamente outro formato para tentar de novo com a mesma netlist. Pressione **Esc** para voltar sem salvar.

## Validar {#validate}

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-validate.png')} alt="Tela Validate do CircuitGen" /></div>

Escolha **Validate** para analisar uma netlist em JSON sem criar um esquemático. Abra um arquivo ou cole o JSON no editor e selecione **Validate netlist**.

O resultado informa erros estruturais e avisos das verificações elétricas disponíveis no CircuitGen. Se a validação falhar, use **View details** para ver o relatório completo e depois **Edit JSON** ou **Change file** para corrigir a entrada. Você também pode validar outra netlist ou voltar à tela inicial.

A validação verifica a estrutura da netlist e algumas regras elétricas. Ela não renderiza o esquemático, não simula o comportamento analógico, não garante a segurança elétrica e não certifica um projeto para fabricação. O comando direto `circuit validate` informa resultados estruturais e elétricos; use `circuit erc` quando quiser apenas o relatório das regras elétricas.

## Configurações {#settings}

<div className="cli-screenshot"><img src={useBaseUrl('/img/cli-settings.png')} alt="Tela Settings do CircuitGen" /></div>

Abra **Settings** na tela inicial para configurar estas categorias. As alterações são salvas quando você as confirma.

| Categoria | O que controla |
| --- | --- |
| **AI Providers** | Selecionar o provedor e o modelo, consultar modelos, gerenciar a chave ou testar a conexão. Nada vem selecionado inicialmente. |
| **Generation** | Definir novas tentativas, esclarecimentos e o tempo limite das solicitações. Padrões: novas tentativas desativadas, esclarecimentos ativados, 120 segundos. |
| **Output** | Definir a pasta, o formato de exportação padrão, a confirmação antes de substituir arquivos, a abertura automática e o arquivo JSON auxiliar. Padrões: pasta atual, SVG, confirmação ativada; abertura automática e arquivo auxiliar desativados. |
| **Schematic Preferences** | Definir o fundo e as cores; mostrar ou ocultar IDs e valores dos componentes. Os padrões mantêm o estilo atual e mostram os rótulos. |
| **Interface** | Escolher PCB Green (padrão), Midnight Blue, Light, Monochrome ou Regular terminal; definir as opções de movimento e de cores do terminal. |
| **Reset Settings** | Restaurar os padrões após a confirmação. As chaves de API armazenadas continuam salvas. |
| **Run Setup Again** | Abrir novamente a configuração inicial. As configurações existentes são mantidas, a menos que você as altere. |

## Ajuda {#help}

Escolha **Help** na tela inicial para ver instruções para começar, atalhos de teclado, exemplos de descrições, dicas para problemas comuns e ajuda sobre os comandos. Selecione **Documentation** para abrir a [documentação hospedada](https://ishaan-kumar0.github.io/circuitgen/) ou o repositório no GitHub.

## Comandos diretos {#direct-commands}

Os comandos diretos executam uma operação e retornam ao shell. Use `circuit --help` para ver a lista de comandos principais ou `circuit help COMMAND` para obter ajuda sobre um comando específico.

### Gerar a partir de uma descrição {#generate-from-a-description}

```sh
circuit generate "A 9 V battery connected to an LED through a resistor." --provider YOUR_PROVIDER --model YOUR_MODEL_ID -o led.svg
```

| Argumento ou opção | Significado |
| --- | --- |
| `DESCRIPTION` | Descrição do circuito, obrigatória a menos que `--stdin` seja usado. |
| `--provider ID` | ID do provedor. Obrigatório, a menos que esteja salvo em Settings. |
| `--model ID` | ID exato de um modelo disponível para a sua chave. Obrigatório, a menos que esteja salvo em Settings. |
| `-o FILE`, `--output FILE` | Caminho de saída. Se omitido, usa `circuit.<format>` no diretório atual. Vale o formato de imagem salvo, ou SVG se o padrão for JSON, KiCad ou SPICE. |
| `--force` | Substitui um arquivo de saída existente sem pedir confirmação. Sem essa opção, um arquivo existente causa um erro. |
| `--stdin` | Lê a descrição da entrada padrão em vez do argumento posicional. As duas formas de entrada não podem ser usadas juntas. |
| `--color HEX` | Define a cor padrão do traço em hexadecimal de seis dígitos. Coloque o valor entre aspas, por exemplo `--color "#CC0000"`. As cores salvas para componentes, fios e textos continuam tendo prioridade. |
| `--quiet`, `-q` | Omite o caminho do arquivo salvo, o nome do modelo usado na geração e as notas elétricas informativas. Erros e avisos elétricos continuam visíveis. |
| `--no-color` | Exibe texto simples, sem as cores do terminal. |

Por exemplo, envie uma descrição a partir de um arquivo:

```sh
type prompt.txt | circuit generate --stdin --provider YOUR_PROVIDER --model YOUR_MODEL_ID -o led.svg
```

O comando obtém a chave de API da variável de ambiente do provedor ou da chave salva em Settings na CLI. Se as duas existirem, a variável de ambiente será usada. Ele também usa as preferências salvas de geração e de esquemático. A biblioteca Python não lê a chave armazenada pela CLI.

### Renderizar uma netlist {#render-a-netlist}

```sh
circuit render led.json -o led.pdf
```

| Argumento ou opção | Significado |
| --- | --- |
| `FILE` | Arquivo de netlist em JSON, obrigatório a menos que `--stdin` seja usado. |
| `-o FILE`, `--output FILE` | Caminho de saída. Se omitido, usa `circuit.<format>` no diretório atual, com o formato de imagem salvo ou SVG se o padrão for JSON, KiCad ou SPICE. `.svg`, `.png` ou `.pdf` seleciona o tipo de saída. |
| `--force` | Substitui um arquivo de saída existente. Sem essa opção, o comando para com um erro se o caminho já existir. |
| `--stdin` | Lê o JSON da entrada padrão em vez de um arquivo. As duas formas de entrada não podem ser usadas juntas. |
| `--color HEX` | Define a cor padrão do traço em hexadecimal de seis dígitos. Coloque o valor entre aspas, por exemplo `--color "#3366AA"`. As cores salvas para componentes, fios e textos continuam tendo prioridade. |
| `--quiet`, `-q` | Omite o caminho do arquivo salvo e as notas elétricas informativas. Erros e avisos continuam visíveis. |
| `--optimize` | Tenta outros posicionamentos compactos verificados. Isso pode demorar mais em circuitos densos; sem essa opção, o layout padrão não muda. |
| `--no-color` | Exibe texto simples, sem as cores do terminal. |

Por exemplo, renderize com uma cor entre aspas e posicionamento otimizado:

```sh
circuit render led.json --color "#3366AA" --optimize -o led.svg
```

A renderização é offline. Ela aplica as configurações de aparência salvas para o esquemático e não usa chaves de provedores.

### Exportar uma netlist {#export-a-netlist}

Use `circuit export` para salvar uma netlist em qualquer formato compatível. Baixe os exemplos do LED e do [filtro RC passa-baixas](/examples.md#rc-low-pass-filter) e execute estes comandos no diretório dos downloads.

```sh
circuit export led.json -o led.kicad_sch
circuit export led.json -o copy.json
circuit export rc_low_pass.json -o filter.cir --reference-net RETURN --ac-phase V1=0 --json
circuit export led.json --format svg -o figure --color "#336699"
```

Escolha uma única entrada. Um nome de arquivo ou `--stdin` lê o JSON offline. Use `--description` para solicitar uma netlist ao provedor e ao modelo configurados em Settings ou passe `--provider` e `--model` com a descrição.

```sh
circuit export --description "A 9 V battery in series with a 360 ohm resistor and a red LED" -o proposal.json
```

Revise o JSON salvo antes de exportar o mesmo circuito para outros formatos. Somente a descrição exige uma solicitação ao provedor.

| Opção | Comportamento |
| --- | --- |
| `-o FILE`, `--output FILE` | Obrigatória. A extensão seleciona `.json`, `.kicad_sch`, `.cir`, `.svg`, `.png` ou `.pdf`. Diretórios que não existirem no caminho são criados. |
| `--format` | Use `json`, `kicad`, `spice`, `svg`, `png` ou `pdf`. Obrigatória para arquivos sem extensão. Se houver uma extensão, ela deve corresponder ao formato. |
| `--force` | Permite substituir um arquivo existente. |
| `--reference-net NAME` | Seleciona o nó 0 do SPICE. Obrigatória, a menos que um símbolo de terra conectado forneça a referência. |
| `--ac-phase ID=DEGREES` | Repita uma vez para cada fonte de tensão CA na análise de pequenos sinais do SPICE. |
| `--color HEX`, `--optimize` | Define a cor do traço da imagem ou ativa a otimização do layout somente para SVG, PNG e PDF. |
| `--quiet`, `-q` | Omite a saída normal em caso de sucesso. Avisos e erros continuam sendo enviados para stderr. |
| `--json` | Imprime um objeto de status em stdout, mesmo com `--quiet`. O formato do arquivo continua sendo definido pelo caminho de saída ou por `--format`. |

O código de saída `0` significa que o arquivo foi salvo. Falhas de exportação ou de entrada retornam `1`. Erros na interpretação dos argumentos retornam `2` e imprimem as instruções de uso em stderr. O status em JSON inclui `ok`, o caminho e o formato da saída, os mapeamentos de dispositivos e redes e os diagnósticos em caso de sucesso, ou um objeto `error` em caso de falha.

Consulte os [componentes compatíveis e os limites de cada formato](/exports.md#component-support). Execute `circuit erc` separadamente para fazer as verificações elétricas.

### Editar uma netlist {#edit-a-netlist}

Execute `circuit edit circuit.json` em um terminal interativo para abrir e validar o arquivo no mesmo editor. Em scripts, forneça uma instrução e uma saída, como mostrado abaixo.

Use `circuit edit` para propor alterações em uma netlist JSON existente. O provedor configurado recebe a netlist e a instrução. O comando valida a proposta e a salva em um destino separado.

```bash
circuit edit rc_low_pass.json "Change R1 to 3.3 kOhm" --provider gemini --model YOUR_MODEL_ID -o edited.json
circuit validate edited.json
```

O comando usa o provedor e o modelo manual salvos, quando disponíveis. Ele nunca pede confirmação. Use um novo destino ou passe `--force` para substituir uma saída existente. O arquivo de entrada não pode ser o destino.

Valem os mesmos formatos e as mesmas opções por formato de `circuit export`. Use `--json` para obter um relatório estruturado com as alterações e os resultados elétricos. Use `--stdin` no lugar do arquivo de entrada para ler uma netlist de um pipe e `-o -` para gravar em stdout somente o JSON da proposta. Nesse modo, os resumos das alterações e os diagnósticos vão para stderr.

Revise as alterações e os resultados elétricos antes de usar o circuito. A validação estrutural não verifica o comportamento do circuito.

Use [Revisar e editar uma netlist](#review-and-edit-a-netlist) na CLI interativa para aceitar, descartar ou desfazer uma proposta antes da exportação. O provedor recebe a netlist atual e a instrução, portanto envie apenas detalhes do circuito que possam ser compartilhados com ele. Use as exportações locais e a geração da BOM para trabalhos que precisem permanecer offline.

### Criar uma lista de materiais {#build-a-bill-of-materials}

`circuit bom` cria localmente uma BOM a partir de uma netlist JSON estruturalmente válida. O comando não chama um provedor de IA nem deduz números de peça de fornecedores.

```sh
circuit bom led.json
circuit bom led.json -o led-bom.csv
circuit bom led.json -o led-bom.json --series E24
```

Sem `-o`, o comando imprime uma tabela no terminal. A extensão `.csv` ou `.json` seleciona o formato do arquivo. `--format csv` ou `--format json` grava essa representação na saída padrão quando nenhum caminho de saída é informado. `--format table` é o padrão para a saída no terminal. Um formato que não corresponda à extensão do arquivo é rejeitado. Para substituir arquivos existentes, é preciso usar `--force`.

| Opção | Significado |
| --- | --- |
| `--stdin` | Lê o JSON da entrada padrão em vez de um arquivo. |
| `-o`, `--output` | Salva CSV ou JSON em um arquivo. |
| `--format table/csv/json` | Seleciona a representação no terminal ou na saída padrão. |
| `--series E6/E12/E24/E96` | Adiciona sugestões informativas do valor preferencial mais próximo para os componentes passivos compatíveis. As sugestões não alteram a netlist nem garantem adequação elétrica. |
| `--force` | Substitui um arquivo existente. |

A BOM separa em categorias os itens físicos, os componentes ambíguos e os elementos ideais ou virtuais excluídos. As peças são agrupadas somente quando a identidade explícita e as especificações fornecidas coincidem. Itens cuja condição física é desconhecida continuam visíveis.

A [tela de revisão](#review-and-edit-a-netlist) interativa e a tela do esquemático salvo oferecem **View bill of materials**. No Playground, renderize a netlist atual e escolha **CSV** ou **JSON** em **Download → Bill of materials (BOM)** quando o backend oferecer esse recurso. Se a netlist mudar, renderize-a novamente antes de baixar.

### Validar uma netlist {#validate-a-netlist}

```sh
circuit validate led.json
```

| Argumento ou opção | Significado |
| --- | --- |
| `FILE` | Arquivo de netlist em JSON, obrigatório a menos que `--stdin` seja usado. |
| `--stdin` | Lê o JSON da entrada padrão em vez de um arquivo. |
| `--no-color` | Exibe texto simples, sem as cores do terminal. |

A validação verifica a estrutura e as regras elétricas disponíveis. Ela não grava um arquivo de saída. Uma netlist estruturalmente inválida ou um erro elétrico definitivo encerra o comando com o código `1`; avisos, por si só, não causam falha. `--json` grava um único resultado JSON em stdout, com os resultados estruturais e elétricos separados. O campo `valid` do nível superior é false tanto para uma falha estrutural quanto para um erro elétrico definitivo.

```sh
circuit validate led.json --json
```

Para validar um JSON recebido por pipe, use `type led.json | circuit validate --stdin --json` no Prompt de Comando do Windows ou no PowerShell; use `cat led.json | circuit validate --stdin --json` no macOS ou no Linux. No modo JSON, uma entrada malformada ou ilegível também é informada como JSON em stdout, com o código de saída `1`.

### Verificar as regras elétricas {#check-electrical-rules}

```sh
circuit erc led.json
circuit erc led.json --json
```

`erc` executa o verificador de regras elétricas (ERC) e imprime os erros, os avisos e as informações encontrados. Ele não substitui `validate`: `validate` informa as verificações estruturais e elétricas, enquanto `erc` se concentra nos resultados elétricos. Os dois comandos exigem um arquivo ou `--stdin`.

| Opção | Significado |
| --- | --- |
| `--json` | Imprime somente o relatório estruturado da ERC em stdout. Uma entrada inválida é retornada como um objeto JSON de erro. |
| `--fail-on-warning` | Retorna o código de saída `1` quando há qualquer aviso. Sem essa opção, avisos, por si só, retornam `0`. |
| `--stdin` | Lê a netlist JSON da entrada padrão em vez de um arquivo. Não informe também um nome de arquivo. |

Em `circuit erc`, o código de saída `0` significa que não há erros elétricos definitivos (avisos são permitidos, a menos que `--fail-on-warning` esteja definido); `1` significa que há erros elétricos, ou avisos com essa opção; `2` significa que não foi possível ler ou validar o arquivo, o JSON ou a netlist. Para enviar o JSON por pipe, use `type led.json | circuit erc --stdin --json` no Windows ou `cat led.json | circuit erc --stdin --json` no macOS ou no Linux.

O comando equivalente do módulo exige um caminho de arquivo explícito ou `-` para a entrada padrão. Omitir o argumento é um erro de uso (código de saída `2`):

```sh
python -m circuitgen.erc led.json --json
cat led.json | python -m circuitgen.erc - --json
```

#### Exemplo: interpretar os resultados da ERC {#example-interpreting-erc-findings}

O repositório inclui `examples/erc_issues.json` para demonstrar como `circuit erc` informa problemas elétricos em uma netlist que já é estruturalmente válida. Execute-o a partir da raiz do repositório:

```sh
circuit erc examples/erc_issues.json
```

O comando termina com o código `1` por causa de um erro elétrico definitivo e imprime:

```text
ERC: 1 error(s), 7 warning(s), 0 info message(s)
ERROR CONFLICTING_VOLTAGE_SOURCES [V1, V2]: Parallel sources V1 (9 V) and V2 (5 V) specify different DC voltages.
  Suggestion: Avoid directly paralleling voltage sources with different voltages.
WARNING BYPASSED_COMPONENT [POWER, R1]: Both terminals of R1 connect to the same net; the component is bypassed.
  Suggestion: Check whether the two terminals were assigned to the intended nets.
WARNING DANGLING_NET [U1.IN+, UNUSED]: Net UNUSED has only one attached pin.
  Suggestion: Connect another terminal or remove an unused net declaration.
WARNING OUTPUT_CONFLICT [POWER, U1.OUT, U2.OUT]: More than one potentially driven output is connected to POWER.
  Suggestion: Check whether the outputs are push-pull, open-drain, or intentionally shared.
WARNING UNCONNECTED_POWER_PIN [U1.V+]: U1.V+ does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
WARNING UNCONNECTED_POWER_PIN [U1.V-]: U1.V- does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
WARNING UNCONNECTED_POWER_PIN [U2.V+]: U2.V+ does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
WARNING UNCONNECTED_POWER_PIN [U2.V-]: U2.V- does not have a connection to another component.
  Suggestion: Check its power and ground connections against the device datasheet.
```

Cada resultado inclui a severidade, o código, os componentes, as redes e os pinos afetados entre colchetes, uma mensagem curta e uma sugestão:

- **`CONFLICTING_VOLTAGE_SOURCES` (erro):** `V1` (9 V) e `V2` (5 V) compartilham `POWER` e `RETURN`, o que coloca tensões CC diferentes diretamente em paralelo.
- **`BYPASSED_COMPONENT` (aviso):** `R1.a` e `R1.b` estão ligados a `POWER`, portanto `R1` está em curto na mesma rede.
- **`DANGLING_NET` (aviso):** `UNUSED` se conecta apenas a `U1.IN+`.
- **`OUTPUT_CONFLICT` (aviso):** `U1.OUT` e `U2.OUT` estão conectados à mesma rede `POWER`.
- **`UNCONNECTED_POWER_PIN` (aviso):** nenhum dos amplificadores operacionais (`U1`, `U2`) tem o pino de alimentação `V+` ou `V-` conectado a outro componente.

Passe `--json` para obter os mesmos resultados como um objeto estruturado com os campos `ok`, `summary` e `issues`.

**Validação e ERC:** a validação da netlist verifica o esquema JSON e a estrutura básica (campos obrigatórios, tipos de componentes válidos e referências de pinos), portanto um arquivo como `examples/erc_issues.json` pode estar estruturalmente correto. As verificações de regras elétricas analisam como esses componentes estão ligados para apontar problemas como fontes em conflito, peças em curto, redes soltas, conflitos de saída e pinos de alimentação desconectados. `circuit validate` executa as duas; `circuit erc` informa somente os resultados das regras elétricas.

### Listar os símbolos integrados {#list-built-in-symbols}

Use `symbols` para descobrir os nomes dos símbolos de componentes integrados que o CircuitGen aceita. O comando não exige netlist, chave de provedor nem conexão com a internet.

```sh
circuit symbols
circuit symbols --json
circuit help symbols
```

| Opção | Significado |
| --- | --- |
| `--json` | Imprime os nomes como um array JSON, com uma string para cada símbolo integrado. |
| `--no-color` | Solicita a saída em texto simples. A saída de texto padrão já não tem cores; o JSON continua legível por máquina. |

Por padrão, o comando imprime um nome por linha e termina com o código `0`. Argumentos de linha de comando inválidos, como uma opção desconhecida, usam o código de saída `2`, que o argparse reserva para erros de uso.

### Mostrar ou abrir as configurações {#show-or-open-settings}

```sh
circuit config --show
```

| Argumento ou opção | Significado |
| --- | --- |
| `--show` | Imprime as preferências salvas em JSON, sem as chaves de API. |
| `--no-color` | Exibe texto simples, sem as cores do terminal. |

Sem opções, `circuit config` abre a tela interativa Settings em um terminal. Se a entrada ou a saída padrão não for interativa, o comando imprime a configuração salva.

## Solução de problemas {#troubleshooting}

### Executar diagnósticos {#run-diagnostics}

```sh
python -m circuitgen doctor
python -m circuitgen doctor --debug
```

`doctor` verifica o ambiente Python, o pacote instalado, o executável e o PATH, as dependências, a configuração, o armazenamento de credenciais e o terminal. O comando não altera as configurações. `--debug` mostra os tracebacks completos se uma verificação falhar.

### Verificar ou atualizar o PATH do Windows {#check-or-update-windows-path}

```sh
python -m circuitgen setup-path --check
python -m circuitgen setup-path
```

| Opção | Significado |
| --- | --- |
| `--check` | Informa se o PATH precisa ser atualizado, sem alterá-lo. |
| `--yes`, `-y` | Aplica a atualização do PATH sem pedir confirmação. |

Sem `--check` ou `--yes`, o comando pergunta antes de atualizar o PATH do usuário no Windows. Reinicie o terminal depois de uma alteração no PATH. Este comando é para Windows; em outros sistemas, use a configuração apropriada do shell ou do ambiente.

### O CircuitGen usa o ambiente Python errado {#circuitgen-uses-the-wrong-python-environment}

Execute `python -m circuitgen doctor`. Se **Python Version**, **Python Environment Type** ou **CircuitGen Package** mostrar uma versão ou um local inesperado, ative o ambiente desejado e instale o CircuitGen com esse Python:

```sh
python -m pip install circuitgen
```

### O CircuitGen ou uma dependência está ausente {#circuitgen-or-a-dependency-is-missing}

Se o Doctor informar falha na verificação **CircuitGen Package** ou **Dependency**, reinstale ou atualize o CircuitGen com o Python mostrado no relatório:

```sh
python -m pip install --upgrade circuitgen
```

### Não é possível salvar as configurações {#settings-cannot-be-saved}

A verificação **Config Directory** usa a mesma pasta de Settings, incluindo qualquer alteração feita por meio de `CIRCUITGEN_CONFIG_DIR`. Se ela exibir um aviso ou falhar, verifique se a sua conta pode gravar na pasta informada.

### O armazenamento seguro de chaves de API não está disponível {#secure-api-key-storage-is-unavailable}

Se **Credential Storage** exibir um aviso, defina a variável de ambiente do provedor. A CLI pode usar essa chave sem salvá-la em Settings.

### Opções comuns dos comandos {#shared-command-options}

| Opção | Significado |
| --- | --- |
| `--help`, `-h` | Mostra a ajuda de um comando e encerra. Por exemplo, `circuit render --help`. |
| `--version`, `-v` | Imprime a versão do CircuitGen e encerra. |
| `--debug` | Ativa a exibição de tracebacks para diagnóstico. Use `circuit --debug COMMAND` para o modo de depuração global; `python -m circuitgen doctor --debug` também é aceito. |

`--stdin` não pode ser combinado com uma descrição ou um arquivo de entrada. Use `--force` para substituir um arquivo de saída existente. Os comandos `generate` e `render` aceitam `.svg`, `.png` ou `.pdf`. Use `export` para outros formatos.
