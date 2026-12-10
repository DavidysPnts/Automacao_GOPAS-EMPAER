from src.auditoria import (
    aplicar_regra_duplicidade_uf,
    auditar_registro,
    processar_lote_auditoria,
)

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
    linha = {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344", "NOME/RAZÃO SOCIAL": "João Silva"}
    uf = {"existe": True, "extensionista": "Maria Técnica"}
    benef = {"coordenadas": (-7.1195, -34.8450)}

    res = auditar_registro(linha, uf, benef, [_atendimento_base_valido()])

    assert res["aprovado"] is True
    assert res["CADASTRO UNIDADE FAMILIAR"] == 1
    assert res["_tem_uf"] is True
    assert res["_pintar_uf_azul"] is False
    assert res["EXTENSIONISTA"] == "Maria Técnica"
    assert res["ATENDIMENTO"] == "489210"
    assert res["_mes_atendimento"] == "2026-03"
    assert res["OBSERVAÇÃO"] == "Produtor regularizado."
    assert res["MOTIVO_QUARENTENA"] == ""

def test_auditar_registro_sem_atendimento_sefaz():
    linha = {"UC DO CLIENTE": "123456", "CPF/CNPJ": "11122233344"}
    atendimento_nao_sefaz = dict(_atendimento_base_valido(), metodo="Atendimento Comum")

    res = auditar_registro(linha, {"existe": False}, {}, [atendimento_nao_sefaz])

    assert res["aprovado"] is False
    assert res["CADASTRO UNIDADE FAMILIAR"] == 0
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
    assert res_auto["CADASTRO UNIDADE FAMILIAR"] == 0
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
        {"CPF/CNPJ": "111.222.333-44", "CADASTRO UNIDADE FAMILIAR": 1, "_tem_uf": True, "_pintar_uf_azul": False},
        {"CPF/CNPJ": "11122233344", "CADASTRO UNIDADE FAMILIAR": 1, "_tem_uf": True, "_pintar_uf_azul": False},
        {"CPF/CNPJ": "999.888.777-66", "CADASTRO UNIDADE FAMILIAR": 0, "_tem_uf": False, "_pintar_uf_azul": False},
        {"CPF/CNPJ": "99988877766", "CADASTRO UNIDADE FAMILIAR": 0, "_tem_uf": False, "_pintar_uf_azul": False},
    ]

    processados = aplicar_regra_duplicidade_uf(registros)

    # 1ª ocorrência com UF: mantém 1 e sem azul
    assert processados[0]["CADASTRO UNIDADE FAMILIAR"] == 1
    assert processados[0]["_pintar_uf_azul"] is False

    # 2ª ocorrência com UF: vira 0 e marca pintura azul
    assert processados[1]["CADASTRO UNIDADE FAMILIAR"] == 0
    assert processados[1]["_pintar_uf_azul"] is True

    # Ocorrências sem UF: todas 0 e sem pintura azul
    assert processados[2]["CADASTRO UNIDADE FAMILIAR"] == 0
    assert processados[2]["_pintar_uf_azul"] is False
    assert processados[3]["CADASTRO UNIDADE FAMILIAR"] == 0
    assert processados[3]["_pintar_uf_azul"] is False

def test_processar_lote_auditoria_insere_substituto_na_mesma_uc():
    linha_titular = {
        "UC DO CLIENTE": "1019114",
        "NOME/RAZÃO SOCIAL": "TITULAR FALECIDO EXEMPLO",
        "TIPO PESSOA": "FÍSICA",
        "CPF/CNPJ": "11122233396",
        "REGIONAL": "JOAO PESSOA",
        "MUNICÍPIO": "CABEDELO",
    }
    atend_titular = dict(
        _atendimento_base_valido(),
        codigo_cliente="1/1019114-0",
        observacao="Falecido. Quem assumiu a propriedade foi o filho Joao Carlos Silva CPF - 444.555.666-19.",
    )

    def consultar_substituto(cpf: str):
        assert cpf == "44455566619"
        uf_sub = {"existe": True, "extensionista": "Carlos Extensionista"}
        benef_sub = {"nome": "JOAO CARLOS SILVA", "coordenadas": (-7.1195, -34.8450)}
        atend_sub = [
            dict(
                _atendimento_base_valido(),
                codigo_atendimento="500111",
                codigo_cliente="1/1019114-0",
                observacao="Substituindo TITULAR FALECIDO EXEMPLO (11122233396).",
            )
        ]
        return uf_sub, benef_sub, atend_sub

    saida = processar_lote_auditoria(
        itens_lote=[
            {
                "linha_planilha": linha_titular,
                "dados_uf": {"existe": False},
                "dados_beneficiario": {"coordenadas": (-7.1195, -34.8450)},
                "atendimentos": [atend_titular],
            }
        ],
        consultar_substituto_fn=consultar_substituto,
    )

    assert len(saida) == 2

    # Linha 0: titular falecido preservado com UF=0
    assert saida[0]["CPF/CNPJ"] == "11122233396"
    assert saida[0]["CADASTRO UNIDADE FAMILIAR"] == 0
    assert "Falecido." in saida[0]["OBSERVAÇÃO"]

    # Linha 1: substituto inserido logo abaixo com mesma UC, Regional e Município
    assert saida[1]["_eh_substituto"] is True
    assert saida[1]["UC DO CLIENTE"] == "1019114"
    assert saida[1]["NOME/RAZÃO SOCIAL"] == "JOAO CARLOS SILVA"
    assert saida[1]["TIPO PESSOA"] == "FÍSICA"
    assert saida[1]["CPF/CNPJ"] == "44455566619"
    assert saida[1]["REGIONAL"] == "JOAO PESSOA"
    assert saida[1]["MUNICÍPIO"] == "CABEDELO"
    assert saida[1]["CADASTRO UNIDADE FAMILIAR"] == 1
    assert saida[1]["EXTENSIONISTA"] == "Carlos Extensionista"
    assert saida[1]["ATENDIMENTO"] == "500111"

def test_processar_lote_auditoria_ignora_substituto_de_outra_uc():
    linha_titular = {
        "UC DO CLIENTE": "1019114",
        "NOME/RAZÃO SOCIAL": "TITULAR FALECIDO EXEMPLO",
        "TIPO PESSOA": "FÍSICA",
        "CPF/CNPJ": "11122233396",
        "REGIONAL": "JOAO PESSOA",
        "MUNICÍPIO": "CABEDELO",
    }
    atend_titular = dict(
        _atendimento_base_valido(),
        codigo_cliente="1/1019114-0",
        observacao="Falecido. Quem assumiu a propriedade foi o filho Joao Carlos Silva CPF - 444.555.666-19.",
    )

    def consultar_substituto_outra_uc(cpf: str):
        uf_sub = {"existe": True, "extensionista": "Carlos Extensionista"}
        benef_sub = {"nome": "JOAO CARLOS SILVA", "coordenadas": (-7.1195, -34.8450)}
        atend_sub = [
            dict(
                _atendimento_base_valido(),
                codigo_cliente="9999999",  # UC diferente da 1019114
            )
        ]
        return uf_sub, benef_sub, atend_sub

    saida = processar_lote_auditoria(
        itens_lote=[
            {
                "linha_planilha": linha_titular,
                "dados_uf": {"existe": False},
                "dados_beneficiario": {"coordenadas": (-7.1195, -34.8450)},
                "atendimentos": [atend_titular],
            }
        ],
        consultar_substituto_fn=consultar_substituto_outra_uc,
    )

    assert len(saida) == 1
    assert saida[0]["CPF/CNPJ"] == "11122233396"
    assert "Falecido." in saida[0]["OBSERVAÇÃO"]