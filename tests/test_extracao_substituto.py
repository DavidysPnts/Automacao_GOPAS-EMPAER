from src.extracao_substituicao import extrair_dados_substituto


def test_extrair_dados_substituto_caso_padrao_filho():
    obs = "Falecido. Quem assumiu a propriedade foi o filho Joao Carlos Silva CPF - 444.555.666-19."
    resultado = extrair_dados_substituto(obs, cpf_titular="11122233396")
    assert resultado == {
        "cpf": "44455566619",
        "nome": "JOAO CARLOS SILVA",
    }


def test_extrair_dados_substituto_nome_apos_cpf():
    obs = "Titular faleceu. Substituto: CPF 44455566619 - Maria da Conceicao Santos."
    resultado = extrair_dados_substituto(obs, cpf_titular="11122233396")
    assert resultado == {
        "cpf": "44455566619",
        "nome": "MARIA DA CONCEICAO SANTOS",
    }


def test_extrair_dados_substituto_ignora_cpf_do_proprio_titular():
    obs = "Falecido. Titular anterior CPF 111.222.333-96."
    assert extrair_dados_substituto(obs, cpf_titular="11122233396") is None


def test_extrair_dados_substituto_ignora_sem_contexto_ou_cpf_invalido():
    assert extrair_dados_substituto("Falta UF.") is None
    assert extrair_dados_substituto("Falecido. CPF 111.111.111-11") is None
    assert extrair_dados_substituto("Falecido. Substituto sem documento informado.") is None