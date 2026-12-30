---
title: Componentes
description: Consulte os símbolos de esquemático integrados do CircuitGen, os tipos de componentes compatíveis, os pinos lógicos e as regras para componentes personalizados.
---

import useBaseUrl from '@docusaurus/useBaseUrl';

# Componentes

<div className="docs-reading-time"><strong>Tempo de leitura</strong><span>~2-3 min</span></div>

<div className="docs-tldr">
  <strong>Resumo</strong>
  <ul>
    <li>Use exatamente o `type` e os nomes de pinos do catálogo para cada componente integrado; eles diferenciam maiúsculas de minúsculas.</li>
    <li>Componentes precisam de `id`, `type` e `value`. Tipos desconhecidos também precisam de uma lista `pins`.</li>
    <li>Use `ComponentID.pinName` para conectar um pino, como `R1.b`; consulte [Netlists](/netlists.md) para ver exemplos de conexões.</li>
  </ul>
</div>

As prévias são geradas pelo renderizador de símbolos do CircuitGen. Os valores são exemplos. Para cada símbolo, use o `type` e os pinos lógicos válidos exatamente como aparecem.

O catálogo de desenho inclui mais peças do que os exportadores para KiCad e SPICE. Consulte os [componentes compatíveis](/exports.md#component-support) antes de selecionar um formato de engenharia.

Você pode experimentar os componentes compatíveis e ver as netlists renderizadas no [CircuitGen Playground](https://circuitgen.vercel.app/playground).

## Componentes integrados {#built-in-components}

<table className="component-catalog">
  <colgroup>
    <col style={{width: '19%'}} />
    <col style={{width: '19%'}} />
    <col style={{width: '36%'}} />
    <col style={{width: '26%'}} />
  </colgroup>
  <thead>
    <tr><th>Símbolo</th><th>Tipo</th><th>Pinos válidos</th><th>Exemplo de valor</th></tr>
  </thead>
  <tbody>
    <tr className="component-category-row"><th colSpan={4}>Componentes passivos</th></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/resistor-light.svg')} alt="Símbolo de resistor" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/resistor-dark.svg')} alt="" /></span></td><td><code>resistor</code></td><td><code>a</code>, <code>b</code></td><td>10 kΩ</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/capacitor-light.svg')} alt="Símbolo de capacitor" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/capacitor-dark.svg')} alt="" /></span></td><td><code>capacitor</code></td><td><code>a</code>, <code>b</code></td><td>100 nF</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/inductor-light.svg')} alt="Símbolo de indutor" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/inductor-dark.svg')} alt="" /></span></td><td><code>inductor</code></td><td><code>a</code>, <code>b</code></td><td>10 mH</td></tr>

    <tr className="component-category-row"><th colSpan={4}>Diodos e LEDs</th></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/diode-light.svg')} alt="Símbolo de diodo" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/diode-dark.svg')} alt="" /></span></td><td><code>diode</code></td><td><code>a</code> (ânodo), <code>b</code> (cátodo)</td><td>1N4148</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/led-light.svg')} alt="Símbolo de LED" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/led-dark.svg')} alt="" /></span></td><td><code>led</code></td><td><code>a</code> (ânodo), <code>b</code> (cátodo)</td><td>red</td></tr>

    <tr className="component-category-row"><th colSpan={4}>Fontes de alimentação e terra</th></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/battery-light.svg')} alt="Símbolo de bateria" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/battery-dark.svg')} alt="" /></span></td><td><code>battery</code></td><td><code>p</code> (positivo), <code>n</code> (negativo)</td><td>9 V</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/dc_source-light.svg')} alt="Símbolo de fonte CC" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/dc_source-dark.svg')} alt="" /></span></td><td><code>dc_source</code></td><td><code>p</code> (positivo), <code>n</code> (negativo)</td><td>5 V</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/ac_source-light.svg')} alt="Símbolo de fonte CA" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/ac_source-dark.svg')} alt="" /></span></td><td><code>ac_source</code></td><td><code>p</code>, <code>n</code></td><td>230 V AC</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/current_source-light.svg')} alt="Símbolo de fonte de corrente" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/current_source-dark.svg')} alt="" /></span></td><td><code>current_source</code></td><td><code>p</code>, <code>n</code></td><td>2 mA</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/ground-light.svg')} alt="Símbolo de terra" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/ground-dark.svg')} alt="" /></span></td><td><code>ground</code></td><td><code>gnd</code></td><td>—</td></tr>

    <tr className="component-category-row"><th colSpan={4}>Chaves e outros componentes</th></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/switch-light.svg')} alt="Símbolo de chave" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/switch-dark.svg')} alt="" /></span></td><td><code>switch</code></td><td><code>a</code>, <code>b</code></td><td>push button</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/lamp-light.svg')} alt="Símbolo de lâmpada" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/lamp-dark.svg')} alt="" /></span></td><td><code>lamp</code></td><td><code>a</code>, <code>b</code></td><td>6 V</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/fuse-light.svg')} alt="Símbolo de fusível" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/fuse-dark.svg')} alt="" /></span></td><td><code>fuse</code></td><td><code>a</code>, <code>b</code></td><td>1 A</td></tr>

    <tr className="component-category-row"><th colSpan={4}>Transistores</th></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/npn-light.svg')} alt="Símbolo de transistor NPN" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/npn-dark.svg')} alt="" /></span></td><td><code>npn</code></td><td><code>C</code> (coletor), <code>B</code> (base), <code>E</code> (emissor)</td><td>2N2222</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/pnp-light.svg')} alt="Símbolo de transistor PNP" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/pnp-dark.svg')} alt="" /></span></td><td><code>pnp</code></td><td><code>C</code> (coletor), <code>B</code> (base), <code>E</code> (emissor)</td><td>2N2907</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/nmos-light.svg')} alt="Símbolo de MOSFET de canal N" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/nmos-dark.svg')} alt="" /></span></td><td><code>nmos</code></td><td><code>G</code> (porta), <code>D</code> (dreno), <code>S</code> (fonte)</td><td>2N7000</td></tr>
    <tr><td><span className="component-symbol-preview"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/pmos-light.svg')} alt="Símbolo de MOSFET de canal P" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/pmos-dark.svg')} alt="" /></span></td><td><code>pmos</code></td><td><code>G</code> (porta), <code>D</code> (dreno), <code>S</code> (fonte)</td><td>BS250</td></tr>
  </tbody>
</table>

### Observações sobre polaridade e pinos {#polarity-and-pin-notes}

- `diode` e `led`: `a` é o ânodo e `b` é o cátodo.
- `battery` e `dc_source`: `p` é o positivo e `n` é o negativo. Fontes CA e de corrente também se conectam por `p` e `n`.
- Um componente `ground` desenha um símbolo de terra no terminal `gnd`. Uma rede chamada `GND`, `VCC` ou `5V` é apenas o nome de uma conexão; ela não adiciona um símbolo nem uma fonte.
- Os pinos dos transistores usam os rótulos convencionais de terminais mostrados na tabela. O valor pode identificar uma peça, mas não verifica as especificações elétricas nem a pinagem do encapsulamento.

## Circuitos integrados e microcontroladores {#integrated-circuits-and-microcontrollers}

Esses componentes têm mais pinos, por isso o mapeamento dos pinos aparece ao lado de prévias maiores.

### Amplificador operacional {#operational-amplifier}

<div className="component-ic-entry">
  <span className="component-symbol-preview component-symbol-preview--large"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/opamp-light.svg')} alt="Símbolo de amplificador operacional" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/opamp-dark.svg')} alt="" /></span>
  <table className="component-pin-table"><thead><tr><th>Tipo</th><th>Pinos</th></tr></thead><tbody><tr><td><code>opamp</code><br />Exemplo: LM358</td><td><code>IN+</code> entrada não inversora<br /><code>IN-</code> entrada inversora<br /><code>OUT</code> saída<br /><code>V+</code> alimentação positiva<br /><code>V-</code> alimentação negativa</td></tr></tbody></table>
</div>

### Temporizador NE555 {#ne555-timer}

<div className="component-ic-entry">
  <span className="component-symbol-preview component-symbol-preview--large"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/ne555-light.svg')} alt="Símbolo do NE555" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/ne555-dark.svg')} alt="" /></span>
  <table className="component-pin-table"><thead><tr><th>Tipo</th><th>Pinos e numeração do encapsulamento</th></tr></thead><tbody><tr><td><code>ne555</code><br />Exemplo: NE555</td><td><code>TRIG</code> 2 · <code>RESET</code> 4 · <code>CTRL</code> 5 · <code>THRES</code> 6<br /><code>OUT</code> 3 · <code>DISCH</code> 7 · <code>VCC</code> 8 · <code>GND</code> 1</td></tr></tbody></table>
</div>

### Arduino Uno {#arduino-uno}

<div className="component-ic-entry">
  <span className="component-symbol-preview component-symbol-preview--microcontroller"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/arduino_uno-light.svg')} alt="Símbolo do Arduino Uno" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/arduino_uno-dark.svg')} alt="" /></span>
  <table className="component-pin-table"><thead><tr><th>Tipo</th><th>Pinos lógicos</th></tr></thead><tbody><tr><td><code>arduino_uno</code><br />Exemplo: Arduino Uno</td><td>Digitais: <code>D0</code> a <code>D13</code><br />Analógicos: <code>A0</code> a <code>A5</code><br />Alimentação/controle: <code>3V3</code>, <code>5V</code>, <code>VIN</code>, <code>GND</code>, <code>RESET</code></td></tr></tbody></table>
</div>

Estes são os pinos lógicos dos símbolos do CircuitGen. O símbolo da placa não verifica a posição dos conectores, a compatibilidade do módulo nem as especificações elétricas.

## Componentes personalizados {#custom-components}

Use um componente personalizado quando a peça não tiver um tipo integrado. Adicione `pins` para nomear os terminais lógicos; o CircuitGen desenha um símbolo retangular e posiciona os pinos ao redor dele.

<div className="component-custom-preview">
  <span className="component-symbol-preview component-symbol-preview--custom"><img className="component-symbol-preview__light" src={useBaseUrl('/img/components/soil_sensor_module-light.svg')} alt="Símbolo renderizado de um módulo personalizado de sensor de solo" /><img className="component-symbol-preview__dark" src={useBaseUrl('/img/components/soil_sensor_module-dark.svg')} alt="" /></span>
  <pre><code>{`{"id":"S1","type":"soil_sensor_module","value":"Sensor module","pins":["VCC","GND","OUT"]}`}</code></pre>
</div>

Conecte os pinos com referências como `S1.OUT` ou `S1.VCC`. Os nomes de pinos devem ser strings únicas de 1 a 24 caracteres entre letras, dígitos, `_`, `+` ou `-`, e diferenciam maiúsculas de minúsculas; um componente pode ter de 1 a 128 pinos. Os nomes personalizados descrevem apenas o esquemático. O CircuitGen não confirma a pinagem real, os níveis de tensão nem as especificações de um módulo.

## Regras dos componentes {#component-rules}

- Todo componente precisa de `id`, `type` e `value`. Os valores são strings de até 100 caracteres; `pins` é opcional para tipos integrados e obrigatório para tipos desconhecidos.
- IDs começam com uma letra e depois podem conter letras, dígitos ou sublinhados; máximo de 32 caracteres. Os IDs devem ser únicos em uma netlist.
- Os tipos usam o mesmo padrão de nomes, de 1 a 32 caracteres. Os tipos integrados são exatamente os do catálogo acima.
- As listas de pinos dos tipos integrados não podem ser alteradas. Se `pins` for informado para um tipo integrado, a lista deverá corresponder aos pinos registrados. `ground` permite um pino renomeado; se vários pinos forem informados, ele se torna um símbolo personalizado retangular.
- Os tipos de componentes personalizados usam letras, dígitos e sublinhados e começam com uma letra; os nomes de pinos personalizados também aceitam `+` e `-`. Nenhum desses campos verifica as conexões físicas de uma peça real.

As referências de terminais usam `ComponentID.pinName`, por exemplo `R1.b` ou `D1.a`. Consulte [Netlists](/netlists.md) para saber como as referências são reunidas em redes.
