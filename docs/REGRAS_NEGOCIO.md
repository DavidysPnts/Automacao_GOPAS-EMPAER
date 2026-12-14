# Regras de Negócio — Auditoria GOPAS / EMPAER

Este documento consolida os critérios operacionais, fiscais e de auditoria implementados no pipeline de validação de atendimentos rurais (isenção de ICMS — SEFAZ / Energisa).

---

## 1. Estrutura de Dados e Identificação

* **Base de Entrada (Planilha Oficial — 37 Colunas):** Planilha contendo identificação cadastral (`UC DO CLIENTE`, `NOME/RAZÃO SOCIAL`, `TIPO PESSOA`, `CPF/CNPJ`, `REGIONAL`, `MUNICÍPIO`), campos de auditoria (`CADASTRO UNIDADE FAMILIAR`, `EXTENSIONISTA`, `ATENDIMENTO`), colunas mensais (`2024-01` a `2026-12`) e campos finais (`OBSERVAÇÃO`, `CORREÇÃO REGIONAL`).
* **Chave Composta (`CPF/CNPJ` + `UC DO CLIENTE`):** Um mesmo beneficiário pode aparecer em múltiplas linhas caso possua mais de uma Unidade Consumidora. Cada linha é auditada individualmente para a respectiva UC.
* **Coluna `CORREÇÃO REGIONAL`:** Campo de retorno exclusivo das gerências regionais e extensionistas após apontamento do GOPAS. O pipeline preserva a coluna intacta.

---

## 2. Fontes de Consulta no SIGATER (3 Módulos)

Para cada `CPF/CNPJ` auditado, o pipeline avalia informações provenientes de três abas/módulos do sistema:

### 2.1. Aba Unidade Familiar
* **Existência de Cadastro (`CADASTRO UNIDADE FAMILIAR`):** Preenche `1` se o CPF possuir Unidade Familiar ativa no sistema; caso contrário, `0`.
* **Regra de Duplicidade por CPF no Lote:** Quando um mesmo `CPF/CNPJ` com Unidade Familiar ativa aparece em múltiplas UCs no mesmo lote, apenas a **primeira ocorrência** mantém `CADASTRO UNIDADE FAMILIAR = 1`; as demais linhas do mesmo CPF recebem `0` com destaque visual em **fonte azul** (`_pintar_uf_azul`), evitando dupla contagem de famílias atendidas. Beneficiários sem UF mantêm `0` sem destaque azul.
* **Extensionista Responsável:** Preenche a coluna `EXTENSIONISTA` com o técnico responsável pelo cadastro da Unidade Familiar.

### 2.2. Aba Beneficiário
* **Propriedade Vinculada:** Caso o beneficiário possua propriedade rural cadastrada, extraem-se suas **coordenadas geográficas** (`latitude`, `longitude`) para cruzamento espacial com o atendimento e com as unidades da EMPAER.

### 2.3. Aba Atendimento
* **Filtro de Método (Whitelist SEFAZ):** Considera exclusivamente atendimentos cujo método (normalizado sem acentos e em minúsculo) pertença à lista oficial:
  * `Beneficiário não encontrado (SEFAZ)`
  * `Acessou a propriedade (SEFAZ)`
  * `Sem acesso a propriedade (SEFAZ)`
* **Cruzamento de UC (`X/XXXXXX-X`):** Extrai o núcleo numérico da UC e valida correspondência com o `codigo_cliente` informado no atendimento (ignorando espaços, zeros à esquerda/dígitos verificadores conforme regra de fatiamento e sufixos `.0` de planilhas).
* **Caso Nenhum Atendimento Compatível Seja Encontrado:** Sinaliza a inconsistência `"Nenhum atendimento (SEFAZ) encontrado para esta UC"` e encaminha o registro para quarentena.
* **Preenchimento de Saída:** Grava o **Código do Atendimento** na coluna `ATENDIMENTO` e marca `1` na coluna mensal correspondente à data de realização (`AAAA-MM`, dentro do intervalo `2024-01` a `2026-12`).

---

## 3. Auditoria de Conformidade (Esteira de Validação)

Todo atendimento que passar pelo filtro de método e UC é submetido às seguintes verificações:

### 3.1. Campos Obrigatórios (Não Nulos)
O registro é sinalizado como inconsistente caso qualquer um dos 7 campos abaixo esteja em branco:
* `atividade_produtiva`
* `codigo_cliente`
* `tem_isencao_icms`
* `licenciamento_ambiental`
* `outorga_agua`
* `tarifa_verde`
* `quantidade_medidores`

### 3.2. Validação Estrita `Sim` / `Não`
Os campos booleanos/categóricos abaixo aceitam exclusivamente `Sim` ou `Não` (independentemente de acentuação ou caixa):
* `tem_isencao_icms`
* `licenciamento_ambiental`
* `outorga_agua`
* `tarifa_verde`

### 3.3. Consistência de Atividade Produtiva
* Cada cultura elegível possui um ID numérico de referência cadastrado em `data/referencia/culturas_elegiveis.json` (ex.: `Abacaxi -> 1`).
* **Exceção Válida (`0`):** Quando o beneficiário não possui atividade produtiva (ex.: aposentado rural sem produção agropecuária), o preenchimento com `0` é aceito sem gerar pendência.
* **Critério de Erro:** Campo vazio, texto sem ID numérico ou ID diferente de `0` que não conste entre os IDs ativos de `culturas_elegiveis.json`.

### 3.4. Regra Temporal de Evidências (Anexos Obrigatórios)
* **Até Janeiro/2026 (`< 01/02/2026`):** Exige obrigatoriamente **1 evidência** (Foto do medidor de energia).
* **A partir de Fevereiro/2026 (`>= 01/02/2026`):** Exige obrigatoriamente **2 evidências** (Foto do medidor de energia **+** Foto da conta de energia).

### 3.5. Auditoria de Geolocalização (Distância Geodésica — Haversine)
A validação espacial executa duas verificações independentes:
1. **Proximidade com Escritórios Locais e Gerências Regionais da EMPAER (`RAIO_ESCRITORIO_METROS = 100 m`):**
   * Compara tanto a coordenada do **atendimento** quanto a coordenada da **propriedade** contra a base `data/referencia/escritorios_empaer.json` (**178 unidades ativas** da EMPAER na Paraíba).
   * Caso qualquer uma das coordenadas esteja a **até 100 metros** de um escritório local ou gerência regional, o registro é sinalizado (evitando que coordenadas administrativas da unidade sejam lançadas no lugar da propriedade rural).
2. **Divergência entre Propriedade e Atendimento (`RAIO_TOLERANCIA_METROS = 1.000 m`):**
   * Quando o beneficiário possui propriedade cadastrada na Aba Beneficiário, exige-se que o atendimento possua coordenadas válidas e que a distância geodésica entre ambos seja de **no máximo 1.000 metros (1 km)**.
   * Caso o beneficiário possua propriedade cadastrada e o atendimento esteja sem coordenadas, também é gerada inconsistência.

---

## 4. Regras Especiais de Fluxo

### 4.1. Justificativa Automática de Ausência de UF
* Quando o beneficiário **não possui** Unidade Familiar (`CADASTRO UNIDADE FAMILIAR = 0`), o método do atendimento é `Acessou a propriedade (SEFAZ)` e o extensionista deixou o campo de observação vazio no SIGATER, o pipeline preenche automaticamente `"Falta UF."` antes de concatenar eventuais erros.

### 4.2. Falecimento do Titular e Substituição na Mesma UC
* Se a observação consolidada do titular indicar falecimento ou substituição e informar o CPF de um substituto, o pipeline consulta o cadastro desse CPF.
* Caso o substituto possua atendimento `(SEFAZ)` elegível vinculado à **mesma UC** do titular, uma nova linha auditada (`TIPO PESSOA = "FÍSICA"`) é inserida imediatamente abaixo da linha do titular e submetida às mesmas regras de auditoria e deduplicação de UF.

---

## 5. Consolidação de Observações e Roteamento de Saída

* **Composição da Coluna `OBSERVAÇÃO`:**
  * A observação original do extensionista (ou `"Falta UF."`, quando aplicável) é preservada.
  * Todos os erros detectados na esteira de auditoria são unidos por `" | "` e concatenados à observação original separados por `" - "`.
* **Roteamento entre Abas:**
  * **`VALIDADOS`:** Registros sem nenhuma inconsistência (`aprovado = True`).
  * **`REVISÃO_MANUAL`:** Registros com uma ou mais inconsistências (`aprovado = False`), contendo diagnóstico detalhado na coluna `MOTIVO_QUARENTENA` e destaques visuais em **fonte vermelha** na planilha de saída.