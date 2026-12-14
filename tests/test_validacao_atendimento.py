from src.validacao_atendimento import (
    auditar_atividade_produtiva,
    auditar_campos_obrigatorios,
    auditar_campos_sim_nao,
    auditar_evidencias,
    eh_metodo_sefaz,
    eh_metodo_simplificado,
)


def test_eh_metodo_sefaz():
    assert eh_metodo_sefaz("Acessou a propriedade (SEFAZ)") is True
    assert eh_metodo_sefaz("BENEFICIÁRIO NÃO ENCONTRADO (SEFAZ)") is True
    assert eh_metodo_sefaz("Sem acesso à propriedade (SEFAZ)") is True
    assert eh_metodo_sefaz("Visita Técnica Rotineira") is False
    assert eh_metodo_sefaz("") is False

def test_eh_metodo_simplificado():
    assert eh_metodo_simplificado("Beneficiário não encontrado (SEFAZ)") is True
    assert eh_metodo_simplificado("BENEFICIARIO NAO ENCONTRADO (SEFAZ)") is True
    assert eh_metodo_simplificado("Acessou a propriedade (SEFAZ)") is False
    assert eh_metodo_simplificado("Sem acesso a propriedade (SEFAZ)") is False

def test_auditar_campos_obrigatorios():
    atendimento_completo = {
        "metodo": "Acessou a propriedade (SEFAZ)",
        "atividade_produtiva": "297",
        "codigo_cliente": "1/123456-7",
        "tem_isencao_icms": "Sim",
        "licenciamento_ambiental": "Não",
        "outorga_agua": "Não",
        "tarifa_verde": "Não",
        "quantidade_medidores": 1,
    }
    assert auditar_campos_obrigatorios(atendimento_completo) == []

    incompleto = dict(atendimento_completo, outorga_agua="", tarifa_verde=None)
    erros = auditar_campos_obrigatorios(incompleto)
    assert len(erros) == 2
    assert "Campo obrigatório 'outorga_agua' em branco" in erros
    assert "Campo obrigatório 'tarifa_verde' em branco" in erros

def test_auditar_atendimento_simplificado_regras_reduzidas():
    simplificado_valido = {
        "metodo": "Beneficiário não encontrado (SEFAZ)",
        "codigo_cliente": "584588",
        "data_atendimento": "15/03/2026",
        "tem_foto_medidor": False,
        "tem_foto_conta": False,
    }
    assert auditar_campos_obrigatorios(simplificado_valido) == []
    assert auditar_campos_sim_nao(simplificado_valido) == []
    assert auditar_atividade_produtiva(simplificado_valido) == []
    assert auditar_evidencias(simplificado_valido) == []

    simplificado_sem_uc = dict(simplificado_valido, codigo_cliente="")
    erros = auditar_campos_obrigatorios(simplificado_sem_uc)
    assert erros == ["Campo obrigatório 'codigo_cliente' em branco"]

def test_auditar_campos_sim_nao():
    # Variações aceitas de Sim/Não (com ou sem acento e caixa alta/baixa)
    validos = {
        "tem_isencao_icms": "Sim",
        "licenciamento_ambiental": "não",
        "outorga_agua": "NAO",
        "tarifa_verde": "NÃO",
    }
    assert auditar_campos_sim_nao(validos) == []

    # Campos vazios não duplicam erro dos campos obrigatórios
    com_vazios = {
        "tem_isencao_icms": "",
        "licenciamento_ambiental": None,
        "outorga_agua": "sim",
        "tarifa_verde": "Nao",
    }
    assert auditar_campos_sim_nao(com_vazios) == []

    # Rejeita abreviações isoladas ('S', 'N') ou texto inválido
    invalidos = {
        "tem_isencao_icms": "S",
        "licenciamento_ambiental": "N",
        "outorga_agua": "talvez",
        "tarifa_verde": "Sim",
    }
    erros = auditar_campos_sim_nao(invalidos)
    assert len(erros) == 3
    assert "Valor inválido no campo 'tem_isencao_icms' (S); esperado Sim ou Não" in erros
    assert "Valor inválido no campo 'licenciamento_ambiental' (N); esperado Sim ou Não" in erros
    assert "Valor inválido no campo 'outorga_agua' (talvez); esperado Sim ou Não" in erros

def test_auditar_atividade_produtiva():
    # ID '1' (Abacaxi) consta no JSON oficial
    assert auditar_atividade_produtiva({"atividade_produtiva": "1"}) == []
    assert auditar_atividade_produtiva({"atividade_produtiva": 1.0}) == []
    assert auditar_atividade_produtiva({"atividade_produtiva": "297"}) == []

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