from datetime import date, datetime
from src.higienizacao import limpar_cpf_cnpj, limpar_id, normalizar_texto, parse_data


def test_limpar_id_remove_sufixo_decimal_excel_e_caracteres():
    assert limpar_id(123456.0) == "123456"
    assert limpar_id("0.0") == "0"
    assert limpar_id("  16. ") == "16"
    assert limpar_id(None) == ""
    assert limpar_id("Abacaxi") == ""


def test_limpar_cpf_cnpj():
    assert limpar_cpf_cnpj("123.456.789-00") == "12345678900"
    assert limpar_cpf_cnpj("12.345.678/0001-99") == "12345678000199"


def test_normalizar_texto():
    assert normalizar_texto("  Beneficiário   Não Encontrado (SEFAZ) ") == "beneficiario nao encontrado (sefaz)"
    assert normalizar_texto("") == ""
    assert normalizar_texto(None) == ""


def test_parse_data_formatos_suportados():
    assert parse_data("15/03/2026") == date(2026, 3, 15)
    assert parse_data("2026-03-15") == date(2026, 3, 15)
    assert parse_data("15-03-2026") == date(2026, 3, 15)
    assert parse_data(datetime(2026, 3, 15, 14, 30)) == date(2026, 3, 15)
    assert parse_data(date(2026, 3, 15)) == date(2026, 3, 15)
    assert parse_data("data_invalida") is None
    assert parse_data(None) is None