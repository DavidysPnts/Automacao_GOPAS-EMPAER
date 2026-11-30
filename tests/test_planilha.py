import pandas as pd
from src.planilhas import carregar_planilha_sefaz, exportar_resultado_auditoria


def test_carregar_e_exportar_planilha_sefaz(tmp_path):
    arquivo_entrada = tmp_path / "entrada_sefaz.xlsx"
    df_inicial = pd.DataFrame([
        {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344", "NOME": "Produtor A"},
        {"UC DO CLIENTE": "654321", "CPF/CNPJ": "55566677788", "NOME": "Produtor B"},
    ])
    df_inicial.to_excel(arquivo_entrada, index=False)

    linhas = carregar_planilha_sefaz(arquivo_entrada)
    assert len(linhas) == 2
    assert linhas[0]["UC DO CLIENTE"] == "123456"

    registros_auditados = [
        {**linhas[0], "aprovado": True, "MOTIVO_QUARENTENA": "", "OBSERVAÇÃO": ""},
        {**linhas[1], "aprovado": False, "MOTIVO_QUARENTENA": "Ausência da foto do medidor", "OBSERVAÇÃO": "Erro"},
    ]

    arquivo_saida = tmp_path / "saida_auditoria.xlsx"
    exportar_resultado_auditoria(registros_auditados, arquivo_saida)

    df_validados = pd.read_excel(arquivo_saida, sheet_name="VALIDADOS")
    df_revisao = pd.read_excel(arquivo_saida, sheet_name="REVISÃO_MANUAL")

    assert len(df_validados) == 1
    assert "MOTIVO_QUARENTENA" not in df_validados.columns
    assert "CORREÇÃO REGIONAL" in df_validados.columns

    assert len(df_revisao) == 1
    assert df_revisao.loc[0, "MOTIVO_QUARENTENA"] == "Ausência da foto do medidor"