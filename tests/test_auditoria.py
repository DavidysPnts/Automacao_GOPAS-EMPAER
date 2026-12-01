from src.auditoria import auditar_registro


def _atendimento_base_valido() -> dict:
    return {
        "codigo_atendimento": "489210.0",
        "metodo": "Acessou a propriedade (SEFAZ)",
        "codigo_cliente": "1/123456-7",
        "data_atendimento": "10/03/2026",
        "atividade_produtiva": "297",
        "tem_isencao_icms": "Sim",
        "licenciamento_ambiental": "Não",
        "outorga_agua": "não",
        "tarifa_verde": "NAO",
        "quantidade_medidores": 1,
        "tem_foto_medidor": True,
        "tem_foto_conta": True,
        "coordenadas": (-7.1196, -34.8451),
        "observacao": "Produtor regularizado.",
    }


def test_auditar_registro_aprovado():
    linha = {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344", "NOME": "João Silva"}
    uf = {"existe": True, "extensionista": "Maria Técnica"}
    benef = {"coordenadas": (-7.1195, -34.8450)}

    res = auditar_registro(linha, uf, benef, [_atendimento_base_valido()])

    assert res["aprovado"] is True
    assert res["UNIDADE_FAMILIAR"] == 1
    assert res["EXTENSIONISTA"] == "Maria Técnica"
    assert res["COD_ATENDIMENTO"] == "489210"
    assert res["MES_03"] == 1
    assert res["OBSERVAÇÃO"] == "Produtor regularizado."
    assert res["MOTIVO_QUARENTENA"] == ""


def test_auditar_registro_sem_atendimento_sefaz():
    linha = {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344"}
    atendimento_nao_sefaz = dict(_atendimento_base_valido(), metodo="Atendimento Comum")

    res = auditar_registro(linha, {"existe": False}, {}, [atendimento_nao_sefaz])

    assert res["aprovado"] is False
    assert res["UNIDADE_FAMILIAR"] == 0
    assert "Nenhum atendimento (SEFAZ) encontrado" in res["MOTIVO_QUARENTENA"]


def test_auditar_registro_quarentena_preserva_observacao_original():
    linha = {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344"}
    atendimento_com_erro = dict(
        _atendimento_base_valido(),
        atividade_produtiva="99999",
        outorga_agua="talvez",
        tem_foto_conta=False,
        observacao="Observação original do técnico",
    )

    res = auditar_registro(linha, {"existe": True}, {}, [atendimento_com_erro])

    assert res["aprovado"] is False
    assert "Observação original do técnico -" in res["OBSERVAÇÃO"]
    assert "Valor inválido no campo 'outorga_agua' (talvez); esperado Sim ou Não" in res["MOTIVO_QUARENTENA"]
    assert "ID de cultura inexistente ou não elegível (99999)" in res["MOTIVO_QUARENTENA"]
    assert "Atendimento a partir de fev/2026 sem foto da conta de energia" in res["MOTIVO_QUARENTENA"]