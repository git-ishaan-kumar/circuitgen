---
title: Netlists
description: Crie e valide netlists de circuitos em JSON com IDs de componentes, referências de pinos e redes conectadas para convertê-las em esquemáticos.
---

import useBaseUrl from '@docusaurus/useBaseUrl';
import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Netlists

<div className="docs-reading-time"><strong>Tempo de leitura</strong><span>~4-6 min</span></div>

<div className="docs-tldr">
  <strong>Resumo</strong>
  <ul>
    <li><strong>Estrutura:</strong> Uma netlist é um objeto JSON com os arrays <code>components</code> e <code>nets</code>. Os componentes descrevem as peças; as redes (nets) descrevem quais terminais estão conectados.</li>
    <li><strong>Componente:</strong> Dê a cada peça um <code>id</code> único, um <code>type</code> compatível e um <code>value</code> para exibição. Os tipos integrados têm pinos predefinidos; tipos desconhecidos precisam de uma lista <code>pins</code> explícita.</li>
    <li><strong>Conexões:</strong> Escreva cada terminal como <code>componentID.pinName</code>, por exemplo, <code>R1.a</code>. O campo <code>name</code> de uma rede identifica a conexão; o array <code>pins</code> lista os terminais que a compartilham.</li>
    <li><strong>Regras:</strong> IDs e nomes de redes começam com uma letra e depois usam letras, dígitos ou sublinhados. Cada referência deve apontar para um componente existente e um pino válido, e um pino só pode pertencer a uma rede.</li>
    <li><strong>Verificar ou desenhar:</strong> Execute <code>circuit validate FILE.json</code> para verificar a estrutura da netlist e as regras elétricas disponíveis, ou <code>circuit render FILE.json -o FILE.svg</code> para criar um esquemático.</li>
  </ul>
</div>

## Estrutura da netlist {#netlist-structure}

Uma netlist é um objeto JSON com dois arrays: `components` e `nets`. Comece com esta estrutura e depois adicione peças e conexões aos arrays:

```json
{
  "components": [],
  "nets": []
}
```

Cada item de `components` descreve uma peça. Cada item de `nets` descreve uma conexão elétrica, chamada aqui de rede, compartilhada por um ou mais terminais de componentes.

Salve os arquivos de netlist como JSON em UTF-8. O formato atual não tem controle de versão. Somente `components` e `nets` são permitidos no nível superior. O CircuitGen rejeita campos desconhecidos, incluindo `version` e `schema_version`. A CLI e a interface de terminal também rejeitam chaves JSON duplicadas e números fora do padrão, como `NaN` e `Infinity`.

Para editar e renderizar uma netlist de forma interativa, abra o [CircuitGen Playground](https://circuitgen.vercel.app/playground). Baixe o JSON para guardar a entrada editável. O [guia de exportação](/exports.md) explica os formatos disponíveis e os requisitos de cada um quanto aos componentes.

## Componentes integrados {#built-in-components}

Use um `type` integrado quando o CircuitGen já tiver um símbolo para a peça. Os nomes dos pinos são predefinidos, então não é preciso adicionar o campo `pins`. A [referência de componentes](/components.md) lista os tipos integrados e seus pinos exatos.

### Campos do componente {#component-fields}

| Campo | O que significa | Regras |
| --- | --- | --- |
| `id` | Nome único desta instância, como `R1` ou `U1`. | Deve começar com uma letra ASCII; depois, use letras, dígitos ou `_`. Máximo de 32 caracteres. |
| `type` | Símbolo ou definição de componente a ser usado, como `resistor`, `battery` ou `ne555`. | Deve começar com uma letra e usar letras, dígitos ou `_`. Os tipos integrados usam seus nomes de pinos registrados. |
| `value` | Texto exibido como valor ou rótulo do componente. | String obrigatória. Valores elétricos reconhecidos são formatados para exibição; rótulos descritivos são mantidos. |
| `pins` | Nomes lógicos dos pinos de um tipo personalizado ou desconhecido. | Opcional para tipos integrados; obrigatório para tipos desconhecidos. Os nomes de pinos diferenciam maiúsculas de minúsculas. |

Por exemplo, estes componentes usam símbolos e pinos integrados:

```json
{"id": "R1", "type": "resistor", "value": "10 kΩ"}
{"id": "B1", "type": "battery", "value": "9 V"}
{"id": "D1", "type": "led", "value": "red"}
```

O resistor e o LED têm os pinos `a` e `b`; a bateria tem os pinos `p` e `n`. Use a grafia exata dos pinos mostrada na [referência de componentes](/components.md). Os nomes de pinos diferenciam maiúsculas de minúsculas.

## Componentes personalizados {#custom-components}

Use um componente personalizado quando a peça não tiver um símbolo integrado. Informe os nomes lógicos dos pinos em `pins`; o CircuitGen a desenha como um símbolo retangular. Você escolhe os nomes, mas cada um deve ter de 1 a 24 caracteres entre letras, dígitos, `_`, `+` ou `-`, e dois pinos do mesmo componente não podem ter o mesmo nome.

```json
{"id": "S1", "type": "soil_sensor_module", "value": "Sensor", "pins": ["VCC", "GND", "OUT"]}
```

Como esse tipo não é integrado, `pins` define os terminais disponíveis para referências como `S1.OUT`. São rótulos para o esquemático, não uma pinagem física verificada. Não adicione uma lista `pins` personalizada para redefinir os pinos de um tipo integrado; a lista precisa corresponder aos pinos registrados.

## Referências de terminais e redes {#terminal-references-and-nets}

Uma referência de terminal identifica um pino de um componente. Ela tem exatamente um ponto:

```text
componentID.pinName
```

Por exemplo, `R1.a` é o pino `a` do componente `R1`. `R1` é o ID do componente; `a` é o nome do pino. Nenhum dos dois é o nome de uma rede.

Toda rede tem um `name` e um array `pins`. O nome da rede identifica a conexão, e o array contém as referências de terminais. Todos os pinos de um mesmo array estão eletricamente conectados. O nome de uma rede começa com uma letra e pode conter letras, dígitos ou sublinhados; os nomes são únicos dentro de uma netlist.

### Conectar dois terminais {#connect-two-terminals}

Este exemplo liga o positivo da bateria a um lado do resistor:

```json
{"name": "SUPPLY", "pins": ["B1.p", "R1.a"]}
```

`SUPPLY` é apenas o rótulo da conexão. As referências `B1.p` e `R1.a` identificam os terminais de fato.

### Unir vários terminais {#join-several-terminals}

Adicione mais referências ao mesmo array quando elas compartilharem uma conexão:

```json
{"name": "SUPPLY", "pins": ["B1.p", "R1.a", "S1.VCC"]}
```

Isso conecta os três terminais listados à mesma rede. Toda referência deve indicar um componente de `components` e um dos pinos válidos dele. Um pino só pode aparecer em uma rede.

### Conectar redes por meio de um componente {#connect-nets-through-a-component}

Um componente liga os próprios terminais como parte do circuito, mas os terminais continuam sendo pinos distintos. Por exemplo, se `R1.a` estiver em `SUPPLY` e `R1.b` em `LED_IN`, o resistor conecta essas duas redes através do seu corpo. `SUPPLY` e `LED_IN` continuam sendo nomes de redes separadas.

```json
{"name": "SUPPLY", "pins": ["B1.p", "R1.a"]}
{"name": "LED_IN", "pins": ["R1.b", "D1.a"]}
```

### Conexões de terra e alimentação {#ground-and-power-connections}

Nomes como `GND`, `VCC` ou `5V` não criam uma fonte de tensão, um símbolo de alimentação nem um símbolo de terra. Eles apenas identificam redes. Conecte terminais reais de uma fonte, como `B1.p` e `B1.n`, às redes apropriadas. Para desenhar um símbolo de terra, inclua um componente `ground` e conecte o terminal `gnd` dele. O CircuitGen não adiciona símbolos de alimentação ou de terra apenas por causa do nome de uma rede.

## Exemplo completo com LED {#complete-led-example}

Salve este conteúdo como `led.json` ou <a href={useBaseUrl('/examples/led.json')} download="led.json">baixe o arquivo</a>:

```json
{
  "components": [
    {"id": "V1", "type": "battery", "value": "9 V"},
    {"id": "R1", "type": "resistor", "value": "360 Ω"},
    {"id": "D1", "type": "led", "value": "red"}
  ],
  "nets": [
    {"name": "SUPPLY", "pins": ["V1.p", "R1.a"]},
    {"name": "LED_ANODE", "pins": ["R1.b", "D1.a"]},
    {"name": "RETURN", "pins": ["D1.b", "V1.n"]}
  ]
}
```

`SUPPLY` conecta o terminal positivo da bateria ao resistor. `LED_ANODE` conecta o resistor ao ânodo do LED (`a`). `RETURN` conecta o outro terminal do LED (`b`) ao terminal negativo da bateria. Juntos, as três redes e os componentes formam uma única malha.

<div className="docs-schematic docs-schematic--compact">
  <img className="docs-schematic--dark" src={useBaseUrl('/img/led-dark.svg')} alt="Malha renderizada com bateria, resistor e LED" />
  <img className="docs-schematic--light" src={useBaseUrl('/img/led-light.svg')} alt="Malha renderizada com bateria, resistor e LED" />
</div>

## Erros comuns {#common-mistakes}

**Referenciar um componente que não existe**

Inválido: `R2` não está no array `components`.

```json
{"name": "SUPPLY", "pins": ["V1.p", "R2.a"]}
```

Corrija referenciando um componente existente ou adicione `R2` a `components`:

```json
{"name": "SUPPLY", "pins": ["V1.p", "R1.a"]}
```

**Usar o nome de pino errado**

Inválido: uma bateria usa `p` e `n`, não `+` e `-`.

```json
{"name": "SUPPLY", "pins": ["V1.+", "R1.a"]}
```

Correto: use o nome de pino integrado da bateria, `p`:

```json
{"name": "SUPPLY", "pins": ["V1.p", "R1.a"]}
```

**Reutilizar o ID de um componente**

Inválido: cada componente deve ter um ID único.

```json
{"components": [{"id": "R1", "type": "resistor", "value": "1 kΩ"}, {"id": "R1", "type": "resistor", "value": "2 kΩ"}]}
```

Correto: atribua outro ID à segunda peça, como `R2`.

**Atribuir um pino a várias redes**

Inválido: `R1.a` aparece nas duas redes.

```json
{"name": "SUPPLY", "pins": ["V1.p", "R1.a"]}
{"name": "OTHER", "pins": ["R1.a", "D1.a"]}
```

Corrija deixando `R1.a` em apenas uma rede. Se todos os terminais precisarem estar conectados entre si, coloque-os no array `pins` da mesma rede.

## Validar e renderizar {#validate-and-render}

Use a interface mais adequada ao seu fluxo de trabalho para validar e renderizar a netlist.

<Tabs defaultValue="command" groupId="netlist-workflow">
<TabItem value="command" label="Linha de comando">

Valide o JSON e as referências de terminais antes de renderizar:

```sh
circuit validate led.json
```

A validação verifica a estrutura da netlist, os IDs dos componentes, as referências de pinos e as regras elétricas disponíveis. Ela não é uma simulação do circuito e não certifica a segurança elétrica.

Renderize um esquemático em SVG:

```sh
circuit render led.json -o led.svg
```

A renderização também verifica se o CircuitGen consegue criar um layout eletricamente verificado e traçar os fios. Uma netlist válida ainda pode falhar na renderização se não for possível encontrar um layout sem colisões.

</TabItem>
<TabItem value="interactive" label="CLI interativa">

Execute `circuit` e escolha **Validate** para verificar a estrutura do JSON e as regras elétricas disponíveis. Escolha **Render** para abrir um arquivo JSON e criar um esquemático. Os dois fluxos funcionam offline.

</TabItem>
<TabItem value="python" label="Python">

```python
from circuitgen import from_netlist, load_netlist, validate

netlist = load_netlist("led.json")
check = validate(netlist)
print(check.valid, check.errors)

result = from_netlist(netlist, output="led.svg")
```

`validate()` verifica a estrutura da netlist e as regras elétricas disponíveis. `from_netlist()` valida novamente antes de renderizar e lança `NetlistRenderError` se não for possível renderizar a netlist.

</TabItem>
<TabItem value="playground" label="Playground">

Abra o [CircuitGen Playground](https://circuitgen.vercel.app/playground), carregue o exemplo com LED ou importe um arquivo JSON e selecione **Render**. A prévia mostra o esquemático renderizado ou um erro, caso não seja possível renderizar a entrada.

</TabItem>
</Tabs>
