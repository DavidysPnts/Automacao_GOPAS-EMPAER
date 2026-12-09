from openpyxl import load_workbook
import pandas as pd
from src.planilhas import carregar_planilha_sefaz, exportar_resultado_auditoria

def test_carregar_e_exportar_planilha_sefaz(tmp_path):
    arquivo_entrada = tmp_path / "entrada_sefaz.xlsx"
    df_inicial = pd.DataFrame([
        {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344", "NOME": "Produtor A"},
        {"UC DO CLIENTE": "123457", "CPF/CNPJ": "11122233344", "NOME": "Produtor A"},
        {"UC DO CLIENTE": "654321", "CPF/CNPJ": "55566677788", "NOME": "Produtor B"},
        {"UC DO CLIENTE": "987654", "CPF/CNPJ": "99988877766", "NOME": "Produtor C"},
    ])
    df_inicial.to_excel(arquivo_entrada, index=False)

    linhas = carregar_planilha_sefaz(arquivo_entrada)
    assert len(linhas) == 4
    assert linhas[0]["UC DO CLIENTE"] == "123456"

    registros_auditados = [
        # 1. Aprovado com UF (1ª ocorrência)
        {
            **linhas[0],
            "UNIDADE_FAMILIAR": 1,
            "_tem_uf": True,
            "_pintar_uf_azul": False,
            "aprovado": True,
            "MOTIVO_QUARENTENA": "",
            "OBSERVAÇÃO": "",
        },
        # 2. Aprovado com UF duplicada (2ª ocorrência -> UF=0 e célula azul claro)
        {
            **linhas[1],
            "UNIDADE_FAMILIAR": 0,
            "_tem_uf": True,
            "_pintar_uf_azul": True,
            "aprovado": True,
            "MOTIVO_QUARENTENA": "",
            "OBSERVAÇÃO": "",
        },
        # 3. Sem UF aprovado (vai para PLANILHA_COMPLETA e SEM_UF, mas não para VALIDADOS)
        {
            **linhas[2],
            "UNIDADE_FAMILIAR": 0,
            "_tem_uf": False,
            "_pintar_uf_azul": False,
            "aprovado": True,
            "MOTIVO_QUARENTENA": "",
            "OBSERVAÇÃO": "Falta UF.",
        },
        # 4. Com erro técnico e com UF (vai para PLANILHA_COMPLETA e REVISAO_MANUAL em vermelho)
        {
            **linhas[3],
            "UNIDADE_FAMILIAR": 1,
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

    df_completa = pd.read_excel(arquivo_saida, sheet_name="PLANILHA_COMPLETA")
    df_validados = pd.read_excel(arquivo_saida, sheet_name="VALIDADOS")
    df_sem_uf = pd.read_excel(arquivo_saida, sheet_name="SEM_UF")
    df_revisao = pd.read_excel(arquivo_saida, sheet_name="REVISAO_MANUAL")

    # PLANILHA_COMPLETA tem todos os 4 registros e nenhuma coluna interna
    assert len(df_completa) == 4
    assert "MOTIVO_QUARENTENA" not in df_completa.columns
    assert "CORREÇÃO REGIONAL" in df_completa.columns
    assert not any(col.startswith("_") for col in df_completa.columns)

    # VALIDADOS tem os 2 aprovados com UF
    assert len(df_validados) == 2

    # SEM_UF tem o registro sem UF
    assert len(df_sem_uf) == 1
    assert df_sem_uf.loc[0, "OBSERVAÇÃO"] == "Falta UF."

    # REVISAO_MANUAL tem o registro com erro técnico
    assert len(df_revisao) == 1
    assert df_revisao.loc[0, "MOTIVO_QUARENTENA"] == "Ausência da foto do medidor"

    # Verifica estilos na aba PLANILHA_COMPLETA
    ws_completa = wb["PLANILHA_COMPLETA"]
    headers = {cell.value: idx for idx, cell in enumerate(ws_completa[1], start=1)}
    col_uf = headers["UNIDADE_FAMILIAR"]
    col_nome = headers["NOME"]

    # Linha 3 do Excel (2º registro -> UF duplicada): UF azul claro, outras células sem preenchimento
    assert ws_completa.cell(row=3, column=col_uf).fill.start_color.rgb == "00BDD7EE"
    assert ws_completa.cell(row=3, column=col_nome).fill.fill_type is None

    # Linha 5 do Excel (4º registro -> erro técnico): linha inteira vermelho claro
    assert ws_completa.cell(row=5, column=col_uf).fill.start_color.rgb == "00FFC7CE"
    assert ws_completa.cell(row=5, column=col_nome).fill.start_color.rgb == "00FFC7CE"

def test_exportar_preserva_cabecalho_em_abas_vazias_e_linha_substituto(tmp_path):
    registros_auditados = [
        {
            "UC DO CLIENTE": "1019114",
            "CPF/CNPJ": "11122233396",
            "NOME/RAZÃO SOCIAL": "TITULAR FALECIDO",
            "UNIDADE_FAMILIAR": 0,
            "_tem_uf": False,
            "_pintar_uf_azul": False,
            "aprovado": True,
            "OBSERVAÇÃO": "Falecido. Substituto CPF 44455566619.",
        },
        {
            "UC DO CLIENTE": "1019114",
            "CPF/CNPJ": "44455566619",
            "NOME/RAZÃO SOCIAL": "JOAO CARLOS SILVA",
            "UNIDADE_FAMILIAR": 1,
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

    # Mesmo sem registros com erro, REVISAO_MANUAL mantém o cabeçalho completo
    cabecalho_revisao = [cell.value for cell in ws_revisao[1]]
    assert "UC DO CLIENTE" in cabecalho_revisao
    assert "MOTIVO_QUARENTENA" in cabecalho_revisao
    assert ws_revisao.max_row == 1

    # Linha do substituto na PLANILHA_COMPLETA não recebe pintura extra
    ws_completa = wb["PLANILHA_COMPLETA"]
    for col_idx in range(1, ws_completa.max_column + 1):
        assert ws_completa.cell(row=3, column=col_idx).fill.fill_type is None