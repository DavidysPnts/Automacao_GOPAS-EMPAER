# Automação GOPAS — EMPAER

Pipeline de engenharia, higienização e auditoria de dados desenvolvido para automatizar a validação de atendimentos a produtores rurais na **Gerência Operacional de Produção Agropecuária e Ação Social (GOPAS / EMPAER)**, apoiando a fiscalização das Unidades Consumidoras (UCs) vinculadas ao programa de isenção de ICMS rural (Convênio/Decreto SEFAZ-PB e Energisa).

## Arquitetura e Módulos (`src/`)

* **`src/config.py`:** Centraliza constantes de negócio, whitelist de métodos `(SEFAZ)`, data de corte documental (`01/02/2026`), raios de tolerância geográfica (`1.000 m` e `100 m`) e carregamento das bases de referência (`culturas_elegiveis.json` e `escritorios_empaer.json`).
* **`src/higienizacao.py`:** Normalização textual (remoção de acentos e espaços), sanitização de CPF/CNPJ, conversão de datas e limpeza de identificadores numéricos.
* **`src/validacao_uc.py`:** Fatiamento e validação dinâmica de Unidades Consumidoras no formato `X/XXXXXX-X`, comparando o código da planilha SEFAZ com o código do cliente no SIGATER.
* **`src/validacao_atendimento.py`:** Verificação de método elegível `(SEFAZ)`, preenchimento dos 7 campos obrigatórios, validação estrita `Sim/Não`, consistência do ID da atividade produtiva (`0` ou ID ativo em `culturas_elegiveis.json`) e regra temporal de evidências anexadas.
* **`src/validacao_geolocalizacao.py`:** Cálculo geodésico via fórmula de Haversine para:
  1. Detectar atendimentos ou propriedades cadastrados dentro do raio de **100 metros** de qualquer um dos **178 escritórios locais e gerências regionais** da EMPAER;
  2. Validar se a coordenada do atendimento está dentro do raio de **1.000 metros** da coordenada da propriedade rural cadastrada.
* **`src/extracao_substituicao.py`:** Detecção de menções a falecimento ou substituição de titular nas observações, extração do CPF/nome do substituto e inclusão automática da linha auditada na mesma UC.
* **`src/auditoria.py`:** Orquestração da esteira completa por registro e em lote, incluindo deduplicação de Unidade Familiar (`CADASTRO UNIDADE FAMILIAR`) para beneficiários com múltiplas UCs.
* **`src/planilhas.py`:** Leitura e escrita no layout oficial de **37 colunas** (meses de `2024-01` a `2026-12`), aplicando formatação visual automática (fonte vermelha em células inconsistentes e azul em UCs secundárias do mesmo CPF) e roteando registros entre `VALIDADOS` e `REVISÃO_MANUAL`.
* **`scripts/coletar_escritorios_sigater.py`:** Extrator automatizado via **Playwright** para coleta das coordenadas dos escritórios locais e regionais ativos no SIGATER (com paginação PrimeFaces) para atualização de `data/referencia/escritorios_empaer.json`.

## Estrutura de Diretórios

```text
Automacao_GOPAS-EMPAER/
├── data/
│   ├── input/                  # Planilhas brutas (ignorado pelo Git)
│   ├── output/                 # Planilhas auditadas geradas (ignorado pelo Git)
│   └── referencia/             # Tabelas estáticas (culturas_elegiveis.json, escritorios_empaer.json)
├── docs/
│   └── REGRAS_NEGOCIO.md       # Especificação detalhada das regras de auditoria
├── scripts/
│   └── coletar_escritorios_sigater.py
├── src/                        # Lógica principal de higienização, auditoria e planilhas
└── tests/                      # Suíte de testes unitários e de integração (pytest)
```

## Segurança e Privacidade (LGPD)

Por tratar dados pessoais e fiscais de produtores rurais, este repositório versiona **exclusivamente código-fonte, bases públicas de referência e testes sintéticos**. Planilhas reais (`data/input/`, `data/output/`) e credenciais de acesso (`.env`) são bloqueadas pelo `.gitignore` e processadas apenas localmente.

## Como Executar

1. Crie e ative o ambiente virtual:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

2. Instale as dependências do projeto:
   ```bash
   pip install -r requirements.txt
   ```

3. *(Opcional — necessário apenas para rodar scripts de coleta web em `scripts/`)* Instale o navegador do Playwright e configure as credenciais no `.env`:
   ```bash
   playwright install chromium
   ```

4. Execute a suíte de testes automatizados para validar o ambiente:
   ```bash
   python -m pytest -v
   ```