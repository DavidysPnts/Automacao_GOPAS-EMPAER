import json
from src.extrator_pdf import (
    _converter_coord,
    _limpar_id_atendimento,
    carregar_coordenadas_com_cache,
    preencher_coordenadas_atendimentos,
)


def test_limpar_id_atendimento():
    assert _limpar_id_atendimento("112656") == "112656"
    assert _limpar_id_atendimento("  489.210\n ") == "489210"
    assert _limpar_id_atendimento(None) == ""
    assert _limpar_id_atendimento("") == ""


def test_converter_coord():
    assert _converter_coord("-7,47214") == -7.47214
    assert _converter_coord(" -37.671463\n ") == -37.671463
    assert _converter_coord("") is None
    assert _converter_coord(None) is None
    assert _converter_coord("invalido") is None


def test_preencher_coordenadas_atendimentos():
    mapa_coords = {
        "112656": (-7.47214, -37.671463),
        "35322": (-7.1195, -34.8450),
    }
    atendimentos = [
        {"codigo_atendimento": "112656", "coordenadas": None},
        {"codigo_atendimento": "35322", "coordenadas": (-7.0, -35.0)},  # já tem coord
        {"codigo_atendimento": "999999", "coordenadas": None},  # não está no mapa
    ]

    preenchidos = preencher_coordenadas_atendimentos(atendimentos, mapa_coords)

    assert preenchidos == 1
    assert atendimentos[0]["coordenadas"] == (-7.47214, -37.671463)
    assert atendimentos[1]["coordenadas"] == (-7.0, -35.0)
    assert atendimentos[2]["coordenadas"] is None


def test_carregar_coordenadas_com_cache_reutiliza_json(tmp_path):
    pasta_pdfs = tmp_path / "relatorios_pdf"
    pasta_pdfs.mkdir()
    cache_path = tmp_path / "cache_coords.json"

    dados_cache = {"112656": [-7.47214, -37.671463]}
    cache_path.write_text(json.dumps(dados_cache), encoding="utf-8")

    resultado = carregar_coordenadas_com_cache(
        pasta_pdfs=pasta_pdfs,
        caminho_cache=cache_path,
    )

    assert resultado == {"112656": (-7.47214, -37.671463)}