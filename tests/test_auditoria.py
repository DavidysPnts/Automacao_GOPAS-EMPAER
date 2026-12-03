from src.auditoria import aplicar_regra_duplicidade_uf, auditar_registro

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
    assert res["_tem_uf"] is True
    assert res["_pintar_uf_azul"] is False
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
    assert res["_tem_uf"] is False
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

def test_auditar_registro_sem_uf_insere_falta_uf_quando_obs_vazia():
    linha = {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344"}
    benef = {"coordenadas": (-7.1195, -34.8450)}

    # Sem UF + Acessou a propriedade (SEFAZ) + observação vazia -> insere "Falta UF."
    atend_sem_obs = dict(_atendimento_base_valido(), observacao="")
    res_auto = auditar_registro(linha, {"existe": False}, benef, [atend_sem_obs])
    assert res_auto["aprovado"] is True
    assert res_auto["UNIDADE_FAMILIAR"] == 0
    assert res_auto["_tem_uf"] is False
    assert res_auto["OBSERVAÇÃO"] == "Falta UF."

    # Sem UF + observação já preenchida pelo extensionista -> mantém original
    atend_com_obs = dict(_atendimento_base_valido(), observacao="Produtor aguardando emissão do CAF.")
    res_mantida = auditar_registro(linha, {"existe": False}, benef, [atend_com_obs])
    assert res_mantida["OBSERVAÇÃO"] == "Produtor aguardando emissão do CAF."

    # Sem UF + outro método SEFAZ -> não insere "Falta UF."
    atend_outro_metodo = dict(
        _atendimento_base_valido(),
        metodo="Beneficiário não encontrado (SEFAZ)",
        observacao="",
    )
    res_outro = auditar_registro(linha, {"existe": False}, benef, [atend_outro_metodo])
    assert res_outro["OBSERVAÇÃO"] == ""

def test_aplicar_regra_duplicidade_uf():
    registros = [
        {"CPF/CNPJ": "111.222.333-44", "UNIDADE_FAMILIAR": 1, "_tem_uf": True, "_pintar_uf_azul": False},
        {"CPF/CNPJ": "11122233344", "UNIDADE_FAMILIAR": 1, "_tem_uf": True, "_pintar_uf_azul": False},
        {"CPF/CNPJ": "999.888.777-66", "UNIDADE_FAMILIAR": 0, "_tem_uf": False, "_pintar_uf_azul": False},
        {"CPF/CNPJ": "99988877766", "UNIDADE_FAMILIAR": 0, "_tem_uf": False, "_pintar_uf_azul": False},
    ]

    processados = aplicar_regra_duplicidade_uf(registros)

    # 1ª ocorrência com UF: mantém 1 e sem azul
    assert processados[0]["UNIDADE_FAMILIAR"] == 1
    assert processados[0]["_pintar_uf_azul"] is False

    # 2ª ocorrência com UF: vira 0 e marca pintura azul
    assert processados[1]["UNIDADE_FAMILIAR"] == 0
    assert processados[1]["_pintar_uf_azul"] is True

    # Ocorrências sem UF: todas 0 e sem pintura azul
    assert processados[2]["UNIDADE_FAMILIAR"] == 0
    assert processados[2]["_pintar_uf_azul"] is False
    assert processados[3]["UNIDADE_FAMILIAR"] == 0
    assert processados[3]["_pintar_uf_azul"] is False