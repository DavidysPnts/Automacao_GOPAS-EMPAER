from src.validacao_atendimento import (
    auditar_atividade_produtiva,
    auditar_campos_obrigatorios,
    auditar_evidencias,
    eh_metodo_sefaz,
)


def test_eh_metodo_sefaz():
    assert eh_metodo_sefaz("Acessou a propriedade (SEFAZ)") is True
    assert eh_metodo_sefaz("BENEFICIÁRIO NÃO ENCONTRADO (SEFAZ)") is True
    assert eh_metodo_sefaz("Sem acesso a propriedade (SEFAZ)") is True
    assert eh_metodo_sefaz("Visita Técnica Rotineira") is False


def test_auditar_campos_obrigatorios():
    atendimento_completo = {
        "atividade_produtiva": "1",
        "codigo_cliente": "1/123456-7",
        "tem_isencao_icms": "Sim",
        "licenciamento_ambiental": "Não se aplica",
        "outorga_agua": "Não se aplica",
        "tarifa_verde": "Não",
        "quantidade_medidores": 1,
    }
    assert auditar_campos_obrigatorios(atendimento_completo) == []

    incompleto = dict(atendimento_completo, outorga_agua="", tarifa_verde=None)
    erros = auditar_campos_obrigatorios(incompleto)
    assert len(erros) == 2
    assert "Campo obrigatório 'outorga_agua' em branco" in erros
    assert "Campo obrigatório 'tarifa_verde' em branco" in erros


def test_auditar_atividade_produtiva():
    # ID '1' (Abacaxi) consta no JSON oficial
    assert auditar_atividade_produtiva({"atividade_produtiva": "1"}) == []
    assert auditar_atividade_produtiva({"atividade_produtiva": 1.0}) == []

    # Exceção válida: '0' (aposentado rural / sem atividade)
    assert auditar_atividade_produtiva({"atividade_produtiva": "0"}) == []
    assert auditar_atividade_produtiva({"atividade_produtiva": 0.0}) == []

    # Campo vazio não duplica erro dos campos obrigatórios
    assert auditar_atividade_produtiva({"atividade_produtiva": ""}) == []

    # Texto sem ID numérico
    erros_texto = auditar_atividade_produtiva({"atividade_produtiva": "Abacaxi"})
    assert len(erros_texto) == 1
    assert "Atividade produtiva inválida" in erros_texto[0]

    # ID numérico inexistente na base oficial
    erros_inexistente = auditar_atividade_produtiva({"atividade_produtiva": "99999"})
    assert len(erros_inexistente) == 1
    assert "ID de cultura inexistente ou não elegível (99999)" in erros_inexistente[0]


def test_auditar_evidencias_regra_temporal():
    # Antes de 01/02/2026: exige apenas foto do medidor
    antes_corte_ok = {
        "data_atendimento": "31/01/2026",
        "tem_foto_medidor": True,
        "tem_foto_conta": False,
    }
    assert auditar_evidencias(antes_corte_ok) == []

    # A partir de 01/02/2026: exige foto do medidor + foto da conta
    pos_corte_sem_conta = {
        "data_atendimento": "01/02/2026",
        "tem_foto_medidor": True,
        "tem_foto_conta": False,
    }
    erros = auditar_evidencias(pos_corte_sem_conta)
    assert len(erros) == 1
    assert "sem foto da conta de energia" in erros[0]

    pos_corte_completo = {
        "data_atendimento": "15/03/2026",
        "tem_foto_medidor": True,
        "tem_foto_conta": True,
    }
    assert auditar_evidencias(pos_corte_completo) == []