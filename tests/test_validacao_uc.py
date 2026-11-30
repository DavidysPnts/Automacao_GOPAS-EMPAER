from src.validacao_uc import extrair_nucleo_uc, validar_uc


def test_extrair_nucleo_uc_formato_valido():
    assert extrair_nucleo_uc("1/123456-7") == ("123456", "1234567")
    assert extrair_nucleo_uc("  2 / 987654 - 0 ") == ("987654", "9876540")


def test_extrair_nucleo_uc_invalido():
    assert extrair_nucleo_uc("") is None
    assert extrair_nucleo_uc(None) is None
    assert extrair_nucleo_uc("123456-7") is None


def test_validar_uc_com_e_sem_dv():
    assert validar_uc("123456", "1/123456-7") is True
    assert validar_uc("1234567", "1/123456-7") is True
    assert validar_uc(123456.0, "1/123456-7") is True
    assert validar_uc("999999", "1/123456-7") is False
    assert validar_uc("", "1/123456-7") is False