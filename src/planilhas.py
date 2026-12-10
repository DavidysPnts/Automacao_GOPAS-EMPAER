from pathlib import Path
import pandas as pd
from openpyxl.styles import Font, PatternFill

FILL_AZUL_CLARO = PatternFill(start_color="00BDD7EE", end_color="00BDD7EE", fill_type="solid")
FILL_VERMELHO_CLARO = PatternFill(start_color="00FFC7CE", end_color="00FFC7CE", fill_type="solid")
FONT_CABECALHO_OBSERVACAO = Font(color="FFFF0000", bold=True)

ESQUEMA_MESES_OFICIAIS: list[tuple[str, str]] = [
    ("2024-11", "NOVEMBRO"),
    ("2024-12", "DEZEMBRO"),
    ("2025-01", "JANEIRO"),
    ("2025-02", "FEVEREIRO"),
    ("2025-03", "MARÇO"),
    ("2025-04", "ABRIL"),
    ("2025-05", "MAIO"),
    ("2025-06", "JUNHO"),
    ("2025-07", "JULHO"),
    ("2025-08", "AGOSTO"),
    ("2025-09", "SETEMBRO"),
    ("2025-10", "OUTUBRO"),
    ("2025-11", "NOVEMBRO"),
    ("2025-12", "DEZEMBRO"),
    ("2026-01", "janeiro 2026"),
    ("2026-02", "fevereiro 2026"),
    ("2026-03", "março 2026"),
    ("2026-04", "abril 2026"),
    ("2026-05", "maio 2026"),
    ("2026-06", "junho 2026"),
    ("2026-07", "julho 2026"),
    ("2026-08", "agosto 2026"),
    ("2026-09", "setembro 2026"),
    ("2026-10", "outubro 2026"),
    ("2026-11", "novembro 2026"),
    ("2026-12", "dezembro 2026"),
]

COLUNAS_BASE_INICIAIS = [
    "UC DO CLIENTE",
    "NOME/RAZÃO SOCIAL",
    "TIPO PESSOA",
    "CPF/CNPJ",
    "REGIONAL",
    "MUNICÍPIO",
    "EXTENSIONISTA",
    "CADASTRO UNIDADE FAMILIAR",
    "ATENDIMENTO",
]

COLUNAS_BASE_FINAIS = [
    "OBSERVAÇÃO",
    "CORREÇÃO REGIONAL",
]

CABECALHOS_OFICIAIS_SEM_MOTIVO = (
    COLUNAS_BASE_INICIAIS
    + [rotulo for _, rotulo in ESQUEMA_MESES_OFICIAIS]
    + COLUNAS_BASE_FINAIS
)
CABECALHOS_OFICIAIS_COM_MOTIVO = CABECALHOS_OFICIAIS_SEM_MOTIVO + ["MOTIVO_QUARENTENA"]

def carregar_planilha_sefaz(caminho_arquivo: str | Path) -> list[dict]:
    """Lê a planilha Excel da SEFAZ e converte as linhas para uma lista de dicionários."""
    df = pd.read_excel(caminho_arquivo, dtype={"CPF/CNPJ": str, "UC DO CLIENTE": str})
    df = df.fillna("")
    registros = []
    for linha in df.to_dict(orient="records"):
        limpa = {}
        for k, v in linha.items():
            # ignora colunas duplicadas renomeadas pelo pandas (.1) na leitura da base bruta
            if isinstance(k, str) and (k.endswith(".1") or k.startswith("Unnamed")):
                continue
            limpa[k] = v.strip() if isinstance(v, str) else v
        registros.append(limpa)
    return registros

def _montar_linha_oficial(registro: dict, incluir_motivo: bool = False) -> list:
    """Monta a lista posicional exata das colunas oficiais da planilha."""
    mes_alvo = str(registro.get("_mes_atendimento", "")).strip()

    valores_iniciais = [registro.get(col, "") for col in COLUNAS_BASE_INICIAIS]
    valores_meses = [
        1 if chave_ano_mes == mes_alvo else ""
        for chave_ano_mes, _ in ESQUEMA_MESES_OFICIAIS
    ]
    valores_finais = [registro.get(col, "") for col in COLUNAS_BASE_FINAIS]

    linha = valores_iniciais + valores_meses + valores_finais
    if incluir_motivo:
        linha.append(registro.get("MOTIVO_QUARENTENA", ""))
    return linha

def _aplicar_estilos_aba(ws, marcacoes: list[dict]) -> None:
    """
    Aplica formatação condicional por linha no worksheet do openpyxl:
    - Cabeçalho 'OBSERVAÇÃO' (linha 1) com letras em vermelho.
    - Linha inteira vermelho claro se 'erro' for True.
    - Célula 'CADASTRO UNIDADE FAMILIAR' azul claro se 'azul_uf' for True (e sem erro na linha).
    """
    headers = {cell.value: idx for idx, cell in enumerate(ws[1], start=1)}

    col_obs = headers.get("OBSERVAÇÃO")
    if col_obs:
        ws.cell(row=1, column=col_obs).font = FONT_CABECALHO_OBSERVACAO

    if not marcacoes or ws.max_row < 2:
        return
    
    col_uf = headers.get("CADASTRO UNIDADE FAMILIAR")
    max_col = ws.max_column

    for row_idx, info in enumerate(marcacoes, start=2):
        if info["erro"]:
            for col_idx in range(1, max_col + 1):
                ws.cell(row=row_idx, column=col_idx).fill = FILL_VERMELHO_CLARO
        elif info["azul_uf"] and col_uf:
            ws.cell(row=row_idx, column=col_uf).fill = FILL_AZUL_CLARO

def exportar_resultado_auditoria(registros_auditados: list[dict], caminho_saida: str | Path) -> None:
    """
    Exporta o resultado da auditoria em 4 abas:
    - PLANILHA_COMPLETA: todos os registros na ordem original com marcações visuais.
    - VALIDADOS: registros aprovados com UF regularizada.
    - SEM_UF: registros sem UF (para conferência de justificativas).
    - REVISAO_MANUAL: registros com erros técnicos de auditoria.
    """
    completa_rows, completa_marks = [], []
    validados_rows, validados_marks = [], []
    sem_uf_rows, sem_uf_marks = [], []
    revisao_rows, revisao_marks = [], []

    for reg in registros_auditados:
        aprovado = bool(reg.get("aprovado", False))
        tem_uf = bool(reg.get("_tem_uf", reg.get("CADASTRO UNIDADE FAMILIAR") == 1))
        azul_uf = bool(reg.get("_pintar_uf_azul", False))
        mark = {"erro": not aprovado, "azul_uf": azul_uf}

        completa_rows.append(_montar_linha_oficial(reg, incluir_motivo=False))
        completa_marks.append(mark)

        if not tem_uf:
            sem_uf_rows.append(_montar_linha_oficial(reg, incluir_motivo=not aprovado))
            sem_uf_marks.append(mark)

        if not aprovado:
            revisao_rows.append(_montar_linha_oficial(reg, incluir_motivo=True))
            revisao_marks.append(mark)
        elif tem_uf:
            validados_rows.append(_montar_linha_oficial(reg, incluir_motivo=False))
            validados_marks.append(mark)

    abas = [
        ("PLANILHA_COMPLETA", completa_rows, completa_marks, CABECALHOS_OFICIAIS_SEM_MOTIVO),
        ("VALIDADOS", validados_rows, validados_marks, CABECALHOS_OFICIAIS_SEM_MOTIVO),
        ("SEM_UF", sem_uf_rows, sem_uf_marks, CABECALHOS_OFICIAIS_COM_MOTIVO),
        ("REVISAO_MANUAL", revisao_rows, revisao_marks, CABECALHOS_OFICIAIS_COM_MOTIVO),
    ]

    caminho_saida = Path(caminho_saida)
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(caminho_saida, engine="openpyxl") as writer:
        for nome_aba, rows, marks, cabecalhos in abas:
            df_aba = pd.DataFrame(rows, columns=cabecalhos)
            df_aba.to_excel(writer, sheet_name=nome_aba, index=False)
            # Restaura os rótulos exatos dos cabeçalhos (evitando .1 criado pelo pandas)
            ws = writer.sheets[nome_aba]
            for col_idx, titulo in enumerate(cabecalhos, start=1):
                ws.cell(row=1, column=col_idx, value=titulo)
            _aplicar_estilos_aba(ws, marks)