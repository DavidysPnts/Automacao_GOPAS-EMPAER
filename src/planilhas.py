from pathlib import Path
import pandas as pd
from openpyxl.styles import PatternFill

FILL_AZUL_CLARO = PatternFill(start_color="00BDD7EE", end_color="00BDD7EE", fill_type="solid")
FILL_VERMELHO_CLARO = PatternFill(start_color="00FFC7CE", end_color="00FFC7CE", fill_type="solid")

def carregar_planilha_sefaz(caminho_arquivo: str | Path) -> list[dict]:
    """Lê a planilha Excel da SEFAZ e converte as linhas para uma lista de dicionários."""
    df = pd.read_excel(caminho_arquivo, dtype={"CPF/CNPJ": str, "UC DO CLIENTE": str})
    df = df.fillna("")
    return df.to_dict(orient="records")

def _preparar_linha_exportacao(registro: dict, incluir_motivo: bool = False) -> dict:
    """Remove metadados internos (_*) e ajusta colunas padrão antes de montar o DataFrame."""
    item = {k: v for k, v in registro.items() if not k.startswith("_") and k != "aprovado"}
    if "CORREÇÃO REGIONAL" not in item:
        item["CORREÇÃO REGIONAL"] = ""
    if not incluir_motivo:
        item.pop("MOTIVO_QUARENTENA", None)
    return item

def _aplicar_estilos_aba(ws, marcacoes: list[dict]) -> None:
    """
    Aplica formatação condicional por linha no worksheet do openpyxl:
    - Linha inteira vermelho claro se 'erro' for True.
    - Célula 'UNIDADE_FAMILIAR' azul claro se 'azul_uf' for True (e sem erro na linha).
    """
    headers = {cell.value: idx for idx, cell in enumerate(ws[1], start=1)}
    col_uf = headers.get("UNIDADE_FAMILIAR")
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
        tem_uf = bool(reg.get("_tem_uf", reg.get("UNIDADE_FAMILIAR") == 1))
        azul_uf = bool(reg.get("_pintar_uf_azul", False))
        mark = {"erro": not aprovado, "azul_uf": azul_uf}

        completa_rows.append(_preparar_linha_exportacao(reg, incluir_motivo=False))
        completa_marks.append(mark)

        if not tem_uf:
            sem_uf_rows.append(_preparar_linha_exportacao(reg, incluir_motivo=not aprovado))
            sem_uf_marks.append(mark)

        if not aprovado:
            revisao_rows.append(_preparar_linha_exportacao(reg, incluir_motivo=True))
            revisao_marks.append(mark)
        elif tem_uf:
            validados_rows.append(_preparar_linha_exportacao(reg, incluir_motivo=False))
            validados_marks.append(mark)

    abas = [
        ("PLANILHA_COMPLETA", completa_rows, completa_marks),
        ("VALIDADOS", validados_rows, validados_marks),
        ("SEM_UF", sem_uf_rows, sem_uf_marks),
        ("REVISAO_MANUAL", revisao_rows, revisao_marks),
    ]

    caminho_saida = Path(caminho_saida)
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(caminho_saida, engine="openpyxl") as writer:
        for nome_aba, rows, marks in abas:
            pd.DataFrame(rows).to_excel(writer, sheet_name=nome_aba, index=False)
            _aplicar_estilos_aba(writer.sheets[nome_aba], marks)