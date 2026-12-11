import json
import os
import re
from pathlib import Path
from dotenv import load_dotenv
from playwright.sync_api import Page, sync_playwright

CAMINHO_SAIDA_PADRAO = Path("data/referencia/escritorios_empaer.json")

def _ler_campo_primefaces(page: Page, rotulo: str) -> str:
    """Lê o valor do <input> associado a um rótulo float-label do PrimeFaces."""
    bloco = page.locator("span.ui-float-label", has_text=rotulo).first
    if bloco.count() == 0:
        bloco = page.locator("span", has_text=rotulo).filter(has=page.locator("input")).first
    campo = bloco.locator("input").first
    return campo.input_value().strip() if campo.count() > 0 else ""

def _parse_coordenada(valor: str) -> float | None:
    """Converte string de coordenada (com ponto ou vírgula) para float."""
    limpo = valor.strip().replace(",", ".")
    if not limpo:
        return None
    try:
        return float(limpo)
    except ValueError:
        return None

def _fazer_login(page: Page, url: str, usuario: str, senha: str) -> None:
    page.goto(url, wait_until="networkidle")
    page.get_by_role("textbox", name="login").fill(usuario)
    page.get_by_role("textbox", name="senha").fill(senha)
    page.get_by_role("button", name=re.compile("LOGIN", re.IGNORECASE)).click()
    page.wait_for_load_state("networkidle")

def _navegar_submenu_unidades(page: Page, submenu: str) -> None:
    """Abre Tabelas -> Unidades Empresa -> <submenu> ('Escritórios' ou 'Regionais')."""
    page.get_by_role("link").filter(has_text="Tabelas").click()
    link_unidades = page.get_by_role("link", name=re.compile("Unidades Empresa"))
    if not link_unidades.is_visible():
        page.get_by_role("link").filter(has_text="Tabelas").click()
    link_unidades.click()
    page.get_by_role("link", name=submenu, exact=True).click()
    page.wait_for_selector("tbody.ui-datatable-data tr", timeout=15000)

def _obter_botao_proxima(page: Page):
    """Retorna o botão '>' habilitado do paginador PrimeFaces, ou None se estiver na última página."""
    botao = page.locator(".ui-paginator-next:not(.ui-state-disabled)").first
    return botao if botao.count() > 0 else None

def _avancar_para_pagina(page: Page, pagina_alvo: int) -> bool:
    """Avança da página 1 até pagina_alvo clicando no '>' e aguardando a atualização da tabela."""
    for _ in range(pagina_alvo - 1):
        botao_proxima = _obter_botao_proxima(page)
        if botao_proxima is None:
            return False

        texto_antes = page.locator(".ui-paginator-current").first.inner_text()
        botao_proxima.click()
        page.wait_for_function(
            """(textoAnterior) => {
                const el = document.querySelector('.ui-paginator-current');
                return el && el.innerText !== textoAnterior;
            }""",
            arg=texto_antes,
            timeout=15000,
        )
        page.wait_for_selector("tbody.ui-datatable-data tr", timeout=15000)
    return True

def _extrair_ficha(page: Page, tipo: str) -> dict:
    """Extrai dados cadastrais e coordenadas da ficha aberta (Escritório ou Regional)."""
    page.wait_for_selector("button:has-text('Voltar para pesquisa')", timeout=15000)

    nome = (
        _ler_campo_primefaces(page, "Nome do Escritório")
        or _ler_campo_primefaces(page, "Nome da Regional")
        or _ler_campo_primefaces(page, "Nome")
    )
    regiao = _ler_campo_primefaces(page, "Região")
    municipio = _ler_campo_primefaces(page, "Município")
    lat_str = _ler_campo_primefaces(page, "Latitude (Graus Decimais)")
    lon_str = _ler_campo_primefaces(page, "Longitude (Graus Decimais)")

    return {
        "tipo": tipo,
        "nome_escritorio": nome,
        "regiao": regiao,
        "municipio": municipio,
        "latitude": _parse_coordenada(lat_str),
        "longitude": _parse_coordenada(lon_str),
    }

def _coletar_listagem(
    page: Page,
    submenu: str,
    tipo: str,
    registros: list[dict],
    ja_coletados: set[tuple[str, str]],
    caminho_saida: Path,
) -> None:
    """Percorre todas as páginas de um submenu ('Escritórios' ou 'Regionais')."""
    _navegar_submenu_unidades(page, submenu)

    pagina_atual = 1
    while True:
        if not _avancar_para_pagina(page, pagina_atual):
            break

        linhas = page.locator("tbody.ui-datatable-data tr")
        total_linhas = linhas.count()
        if total_linhas == 0:
            break

        paginador_texto = page.locator(".ui-paginator-current").first.inner_text()
        print(f"[{submenu} | Página {pagina_atual} ({paginador_texto})] {total_linhas} linhas...")

        for idx in range(total_linhas):
            # Garante que estamos na página certa caso 'Voltar para pesquisa' tenha resetado para a página 1
            if pagina_atual > 1:
                texto_atual = page.locator(".ui-paginator-current").first.inner_text()
                if texto_atual != paginador_texto:
                    _avancar_para_pagina(page, pagina_atual)

            linha = page.locator("tbody.ui-datatable-data tr").nth(idx)
            nome_tabela = linha.locator("td").nth(0).inner_text().strip()

            if (tipo, nome_tabela) in ja_coletados:
                print(f"  [pulando já coletado] {nome_tabela}")
                continue

            linha.locator("td").nth(0).click()
            dados = _extrair_ficha(page, tipo=tipo)
            if not dados["nome_escritorio"]:
                dados["nome_escritorio"] = nome_tabela

            registros.append(dados)
            ja_coletados.add((tipo, dados["nome_escritorio"]))
            print(
                f"  -> [{tipo}] {dados['nome_escritorio']} ({dados['municipio']}): "
                f"{dados['latitude']}, {dados['longitude']}"
            )

            page.get_by_role("button", name=re.compile("Voltar para pesquisa")).click()
            page.wait_for_selector("tbody.ui-datatable-data tr", timeout=15000)

        caminho_saida.write_text(
            json.dumps(registros, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Verifica se existe próxima página a partir da página atual
        texto_atual = page.locator(".ui-paginator-current").first.inner_text()
        if texto_atual != paginador_texto:
            _avancar_para_pagina(page, pagina_atual)

        if _obter_botao_proxima(page) is None:
            break

        pagina_atual += 1

def coletar_escritorios_sigater(
    caminho_saida: str | Path = CAMINHO_SAIDA_PADRAO,
    headless: bool = False,
) -> list[dict]:
    """Coleta todos os Escritórios e Regionais ativos no SIGATER e salva em JSON."""
    load_dotenv()
    url = os.getenv("SIGATER_URL", "https://sigater.empaer.pb.gov.br/")
    usuario = os.getenv("SIGATER_USUARIO", "")
    senha = os.getenv("SIGATER_SENHA", "")

    if not usuario or not senha:
        raise RuntimeError("Defina SIGATER_USUARIO e SIGATER_SENHA no arquivo .env.")

    caminho_saida = Path(caminho_saida)
    caminho_saida.parent.mkdir(parents=True, exist_ok=True)

    registros: list[dict] = []
    if caminho_saida.exists():
        try:
            registros = json.loads(caminho_saida.read_text(encoding="utf-8"))
            for item in registros:
                item.setdefault("tipo", "escritorio")
        except json.JSONDecodeError:
            registros = []

    ja_coletados = {(r.get("tipo", "escritorio"), r["nome_escritorio"]) for r in registros}
    print(f"Iniciando com {len(registros)} registros já salvos em {caminho_saida}.")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=headless)
        context = browser.new_context()
        page = context.new_page()

        _fazer_login(page, url, usuario, senha)

        _coletar_listagem(
            page=page,
            submenu="Escritórios",
            tipo="escritorio",
            registros=registros,
            ja_coletados=ja_coletados,
            caminho_saida=caminho_saida,
        )

        _coletar_listagem(
            page=page,
            submenu="Regionais",
            tipo="regional",
            registros=registros,
            ja_coletados=ja_coletados,
            caminho_saida=caminho_saida,
        )

        context.close()
        browser.close()

    print(f"Concluído! Total de {len(registros)} unidades salvas em {caminho_saida}.")
    return registros

if __name__ == "__main__":
    coletar_escritorios_sigater(headless=False)