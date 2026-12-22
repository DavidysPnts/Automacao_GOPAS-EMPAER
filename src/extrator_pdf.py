import json
import re
from pathlib import Path
import pdfplumber

IDX_ID = 7
IDX_LAT = 11
IDX_LON = 12
CACHE_PADRAO = Path("data/referencia/cache_coords.json")

def _limpar_id_atendimento(valor: str | None) -> str:
    if not valor:
        return ""
    return re.sub(r"\D", "", str(valor))

def _converter_coord(valor: str | None) -> float | None:
    if not valor:
        return None
    limpo = str(valor).strip().replace("\n", "").replace(",", ".")
    if not limpo:
        return None
    try:
        return float(limpo)
    except ValueError:
        return None

def extrair_coordenadas_pdf(caminho_pdf: str | Path) -> dict[str, tuple[float, float]]:
    """
    Lê um relatório rpt-00023.pdf do SIGATER e retorna um dicionário
    mapeando {codigo_atendimento: (latitude, longitude)}, liberando memória por página.
    """
    mapa_coords: dict[str, tuple[float, float]] = {}
    caminho = Path(caminho_pdf)

    with pdfplumber.open(caminho) as pdf:
        total = len(pdf.pages)
        for i, pagina in enumerate(pdf.pages, start=1):
            tabelas = pagina.extract_tables()
            for tabela in tabelas:
                for linha in tabela:
                    if not linha or len(linha) <= IDX_LON:
                        continue

                    # Ignora cabeçalhos e linhas de "Município: ..."
                    atend_id = _limpar_id_atendimento(linha[IDX_ID])
                    if not atend_id:
                        continue

                    lat = _converter_coord(linha[IDX_LAT])
                    lon = _converter_coord(linha[IDX_LON])
                    if lat is not None and lon is not None:
                        mapa_coords[atend_id] = (lat, lon)

            # Libera os objetos da página da RAM imediatamente
            pagina.flush_cache()
            if i % 100 == 0 or i == total:
                print(f"Progresso: {i}/{total} páginas ({len(mapa_coords)} coordenadas)")

    return mapa_coords

def carregar_coordenadas_pasta(pasta_pdfs: str | Path) -> dict[str, tuple[float, float]]:
    """
    Lê todos os arquivos .pdf de uma pasta (útil para juntar relatórios de anos diferentes)
    e consolida em um único dicionário {codigo_atendimento: (lat, lon)}.
    """
    pasta = Path(pasta_pdfs)
    consolidado: dict[str, tuple[float, float]] = {}

    if not pasta.exists():
        return consolidado

    for pdf_path in sorted(pasta.glob("*.pdf")):
        print(f"Processando {pdf_path.name}...")
        consolidado.update(extrair_coordenadas_pdf(pdf_path))

    return consolidado

def carregar_coordenadas_com_cache(
    pasta_pdfs: str | Path = "data/relatorios_pdf",
    caminho_cache: str | Path = CACHE_PADRAO,
    forcar_atualizacao: bool = False,
) -> dict[str, tuple[float, float]]:
    """
    Carrega as coordenadas dos PDFs da pasta usando um cache em JSON.
    Reprocessa os PDFs apenas se o cache não existir, se `forcar_atualizacao=True`
    ou se algum PDF da pasta for mais recente que o arquivo de cache.
    """
    pasta = Path(pasta_pdfs)
    cache_path = Path(caminho_cache)
    pdfs = sorted(pasta.glob("*.pdf")) if pasta.exists() else []

    if not forcar_atualizacao and cache_path.exists():
        mtime_cache = cache_path.stat().st_mtime
        pdfs_mais_novos = [p for p in pdfs if p.stat().st_mtime > mtime_cache]
        if not pdfs_mais_novos:
            with cache_path.open("r", encoding="utf-8") as f:
                dados = json.load(f)
            return {k: (v[0], v[1]) for k, v in dados.items()}

    consolidado = carregar_coordenadas_pasta(pasta)

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("w", encoding="utf-8") as f:
        json.dump(
            {k: [v[0], v[1]] for k, v in consolidado.items()},
            f,
            ensure_ascii=False,
        )

    return consolidado

def preencher_coordenadas_atendimentos(
    atendimentos: list[dict],
    mapa_coords: dict[str, tuple[float, float]],
) -> int:
    """
    Preenche `atendimento['coordenadas']` usando o mapa extraído dos PDFs
    quando o campo estiver ausente/None. Retorna a quantidade preenchida.
    """
    preenchidos = 0
    for atend in atendimentos:
        if atend.get("coordenadas") is not None:
            continue
        cod = _limpar_id_atendimento(atend.get("codigo_atendimento"))
        coords = mapa_coords.get(cod)
        if coords is not None:
            atend["coordenadas"] = coords
            preenchidos += 1
    return preenchidos