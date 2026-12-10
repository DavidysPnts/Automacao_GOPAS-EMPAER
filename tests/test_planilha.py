from openpyxl import load_workbook
import pandas as pd
from src.planilhas import (
    CABECALHOS_OFICIAIS_COM_MOTIVO,
    CABECALHOS_OFICIAIS_SEM_MOTIVO,
    carregar_planilha_sefaz,
    exportar_resultado_auditoria,
)

def test_carregar_e_exportar_planilha_sefaz(tmp_path):
    arquivo_entrada = tmp_path / "entrada_sefaz.xlsx"
    df_inicial = pd.DataFrame([
        {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344", "NOME/RAZÃO SOCIAL": "Produtor A"},
        {"UC DO CLIENTE": "123457", "CPF/CNPJ": "11122233344", "NOME/RAZÃO SOCIAL": "Produtor A"},
        {"UC DO CLIENTE": "654321", "CPF/CNPJ": "55566677788", "NOME/RAZÃO SOCIAL": "Produtor B"},
        {"UC DO CLIENTE": "987654", "CPF/CNPJ": "99988877766", "NOME/RAZÃO SOCIAL": "Produtor C"},
    ])
    df_inicial.to_excel(arquivo_entrada, index=False)

    linhas = carregar_planilha_sefaz(arquivo_entrada)
    assert len(linhas) == 4
    assert linhas[0]["UC DO CLIENTE"] == "123456"

    registros_auditados = [
        # 1. Aprovado com UF (1ª ocorrência)
        {
            **linhas[0],
            "CADASTRO UNIDADE FAMILIAR": 1,
            "ATENDIMENTO": "1001",
            "_mes_atendimento": "2024-11",
            "_tem_uf": True,
            "_pintar_uf_azul": False,
            "aprovado": True,
            "MOTIVO_QUARENTENA": "",
            "OBSERVAÇÃO": "",
        },
        # 2. Aprovado com UF duplicada (2ª ocorrência -> UF=0 e célula azul claro)
        {
            **linhas[1],
            "CADASTRO UNIDADE FAMILIAR": 0,
            "ATENDIMENTO": "1002",
            "_mes_atendimento": "2025-11",
            "_tem_uf": True,
            "_pintar_uf_azul": True,
            "aprovado": True,
            "MOTIVO_QUARENTENA": "",
            "OBSERVAÇÃO": "",
        },
        # 3. Sem UF aprovado (vai para PLANILHA_COMPLETA e SEM_UF, mas não para VALIDADOS)
        {
            **linhas[2],
            "CADASTRO UNIDADE FAMILIAR": 0,
            "ATENDIMENTO": "1003",
            "_mes_atendimento": "2026-03",
            "_tem_uf": False,
            "_pintar_uf_azul": False,
            "aprovado": True,
            "MOTIVO_QUARENTENA": "",
            "OBSERVAÇÃO": "Falta UF.",
        },
        # 4. Com erro técnico e com UF (vai para PLANILHA_COMPLETA e REVISAO_MANUAL em vermelho)
        {
            **linhas[3],
            "CADASTRO UNIDADE FAMILIAR": 1,
            "ATENDIMENTO": "1004",
            "_mes_atendimento": "2026-02",
            "_tem_uf": True,
            "_pintar_uf_azul": False,
            "aprovado": False,
            "MOTIVO_QUARENTENA": "Ausência da foto do medidor",
            "OBSERVAÇÃO": "Erro",
        },
    ]

    arquivo_saida = tmp_path / "saida_auditoria.xlsx"
    exportar_resultado_auditoria(registros_auditados, arquivo_saida)

    wb = load_workbook(arquivo_saida)
    assert wb.sheetnames == ["PLANILHA_COMPLETA", "VALIDADOS", "SEM_UF", "REVISAO_MANUAL"]

    ws_completa = wb["PLANILHA_COMPLETA"]
    cabecalho_gerado = [cell.value for cell in ws_completa[1]]
    assert cabecalho_gerado == CABECALHOS_OFICIAIS_SEM_MOTIVO

    # Coluna 10 = NOVEMBRO (2024); Coluna 22 = NOVEMBRO (2025); Coluna 26 = março 2026
    assert ws_completa.cell(row=1, column=10).value == "NOVEMBRO"
    assert ws_completa.cell(row=2, column=10).value == 1
    assert ws_completa.cell(row=2, column=22).value is None

    assert ws_completa.cell(row=1, column=22).value == "NOVEMBRO"
    assert ws_completa.cell(row=3, column=22).value == 1
    assert ws_completa.cell(row=3, column=10).value is None

    assert ws_completa.cell(row=1, column=26).value == "março 2026"
    assert ws_completa.cell(row=4, column=26).value == 1

    # Fonte vermelha no cabeçalho OBSERVAÇÃO (coluna 36)
    col_obs = 36
    assert ws_completa.cell(row=1, column=col_obs).value == "OBSERVAÇÃO"
    assert ws_completa.cell(row=1, column=col_obs).font.color.rgb == "FFFF0000"

    # CADASTRO UNIDADE FAMILIAR (coluna 8): azul claro na linha 3 (UF duplicada)
    col_uf = 8
    col_nome = 2
    assert ws_completa.cell(row=3, column=col_uf).fill.start_color.rgb == "00BDD7EE"
    assert ws_completa.cell(row=3, column=col_nome).fill.fill_type is None

    # Linha 5 (erro técnico): linha inteira vermelho claro
    assert ws_completa.cell(row=5, column=col_uf).fill.start_color.rgb == "00FFC7CE"
    assert ws_completa.cell(row=5, column=col_nome).fill.start_color.rgb == "00FFC7CE"

    # Conferência de quantidade de linhas nas abas secundárias
    assert wb["VALIDADOS"].max_row == 3  # cabeçalho + 2 aprovados com UF
    assert wb["SEM_UF"].max_row == 2     # cabeçalho + 1 sem UF
    assert wb["REVISAO_MANUAL"].max_row == 2  # cabeçalho + 1 com erro

def test_exportar_preserva_cabecalho_em_abas_vazias_e_linha_substituto(tmp_path):
    registros_auditados = [
        {
            "UC DO CLIENTE": "1019114",
            "CPF/CNPJ": "11122233396",
            "NOME/RAZÃO SOCIAL": "TITULAR FALECIDO",
            "CADASTRO UNIDADE FAMILIAR": 0,
            "_tem_uf": False,
            "_pintar_uf_azul": False,
            "aprovado": True,
            "OBSERVAÇÃO": "Falecido. Substituto CPF 44455566619.",
        },
        {
            "UC DO CLIENTE": "1019114",
            "CPF/CNPJ": "44455566619",
            "NOME/RAZÃO SOCIAL": "JOAO CARLOS SILVA",
            "CADASTRO UNIDADE FAMILIAR": 1,
            "_tem_uf": True,
            "_pintar_uf_azul": False,
            "_eh_substituto": True,
            "aprovado": True,
            "OBSERVAÇÃO": "Substituindo titular.",
        },
    ]

    arquivo_saida = tmp_path / "saida_sem_erros.xlsx"
    exportar_resultado_auditoria(registros_auditados, arquivo_saida)

    wb = load_workbook(arquivo_saida)
    ws_revisao = wb["REVISAO_MANUAL"]

    assert [cell.value for cell in ws_revisao[1]] == CABECALHOS_OFICIAIS_COM_MOTIVO
    assert ws_revisao.max_row == 1

    # Linha do substituto na PLANILHA_COMPLETA não recebe pintura extra
    ws_completa = wb["PLANILHA_COMPLETA"]
    for col_idx in range(1, ws_completa.max_column + 1):
        assert ws_completa.cell(row=3, column=col_idx).fill.fill_type is None