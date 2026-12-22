import os
import re
from dataclasses import dataclass
from playwright.sync_api import Locator, Page, TimeoutError as PlaywrightTimeoutError, sync_playwright
from src.higienizacao import limpar_cpf_cnpj, limpar_id, normalizar_texto
from src.validacao_atendimento import eh_metodo_sefaz, eh_metodo_simplificado

SIGATER_URL_PADRAO = os.getenv("SIGATER_URL", "https://sigater.empaer.pb.gov.br")


class SigaterAutenticacaoError(Exception):
    """Lançada quando CPF ou senha do SIGATER são inválidos."""


@dataclass
class CredenciaisSigater:
    cpf: str
    senha: str

    @classmethod
    def from_env(cls) -> "CredenciaisSigater":
        return cls(
            cpf=os.environ["SIGATER_USUARIO"],
            senha=os.environ["SIGATER_SENHA"],
        )


def _parse_coordenada_decimal(valor: str | None) -> float | None:
    """Converte strings como '-6,9633917' ou '-6.9633917' para float."""
    if not valor:
        return None
    texto = str(valor).strip().replace(",", ".")
    match = re.search(r"-?\d+(?:\.\d+)?", texto)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _extrair_coords_de_url(url: str) -> tuple[float, float] | None:
    """Extrai (latitude, longitude) de URLs do Google Maps (?q=lat,lon, /@lat,lon ou /place/lat,lon)."""
    if not url:
        return None
    match = re.search(r"(?:[?&](?:q|ll|query|destination)=|/@|/place/)(-?\d+\.\d+),\s*(-?\d+\.\d+)", url)
    if not match:
        return None
    try:
        return (float(match.group(1)), float(match.group(2)))
    except ValueError:
        return None


def _formatar_cpf_mascara(cpf_limpo: str) -> str:
    """Formata 11 dígitos para '000.000.000-00'."""
    digitos = limpar_cpf_cnpj(cpf_limpo)
    if len(digitos) != 11:
        return digitos
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


class SigaterScraper:
    """
    Cliente Playwright em aba única para consulta e extração de dados do SIGATER.
    Retorna exatamente os dicionários esperados por `src.auditoria.auditar_registro`.
    """

    def __init__(
        self,
        credenciais: CredenciaisSigater,
        base_url: str = SIGATER_URL_PADRAO,
        headless: bool = True,
        timeout_ms: int = 15000,
    ):
        self.credenciais = credenciais
        self.base_url = base_url.rstrip("/")
        self.headless = headless
        self.timeout_ms = timeout_ms
        self._playwright = None
        self._browser = None
        self._context = None
        self.page: Page | None = None

    def __enter__(self) -> "SigaterScraper":
        self.iniciar()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.fechar()

    def iniciar(self) -> None:
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=self.headless)
        self._context = self._browser.new_context(viewport={"width": 1366, "height": 768})
        self.page = self._context.new_page()
        self.page.set_default_timeout(self.timeout_ms)
        self.autenticar()

    def fechar(self) -> None:
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()

    def autenticar(self) -> bool:
        """Realiza login no SIGATER e valida se entrou no painel principal."""
        assert self.page is not None
        self.page.goto(self.base_url, wait_until="networkidle")

        campo_login = self.page.locator("input[placeholder*='login' i], input[name*='login' i], input[type='text']").first
        campo_senha = self.page.locator("input[type='password']").first
        botao_entrar = self.page.get_by_role("button", name=re.compile(r"login|entrar", re.I)).first

        campo_login.fill(limpar_cpf_cnpj(self.credenciais.cpf))
        campo_senha.fill(self.credenciais.senha)
        botao_entrar.click()

        try:
            self.page.wait_for_selector("text=/Unidades Familiares|Atendimentos assistidos/i", timeout=self.timeout_ms)
            return True
        except PlaywrightTimeoutError as exc:
            raise SigaterAutenticacaoError("Falha ao autenticar no SIGATER: verifique CPF e senha.") from exc

    def _ir_para_menu(self, nome_modulo: str) -> None:
        """Navega diretamente para as rotas .xhtml do JSF/PrimeFaces no SIGATER."""
        assert self.page is not None
        if nome_modulo == "uf":
            url_uf = f"{self.base_url}/ui/cadastro/unidade-familiar/consulta/consulta-grid.xhtml"
            if url_uf not in self.page.url:
                self.page.goto(url_uf, wait_until="networkidle")
            self.page.locator(".ui-datatable thead input").first.wait_for(state="visible", timeout=self.timeout_ms)
        elif nome_modulo == "beneficiario":
            url_benef = f"{self.base_url}/ui/beneficiario/beneficiario-grid.xhtml"
            if url_benef not in self.page.url:
                self.page.goto(url_benef, wait_until="networkidle")
            self.page.locator(".ui-datatable thead input").first.wait_for(state="visible", timeout=self.timeout_ms)

    def _filtrar_tabela_cpf(self, campo_cpf: Locator, cpf_limpo: str) -> bool:
        """Digita o CPF disparando eventos de teclado do PrimeFaces e aguarda a tabela filtrar."""
        assert self.page is not None
        cpf_mascara = _formatar_cpf_mascara(cpf_limpo)

        campo_cpf.wait_for(state="visible", timeout=10000)
        self.page.wait_for_timeout(400)
        campo_cpf.click()
        campo_cpf.fill("")
        campo_cpf.press_sequentially(cpf_mascara, delay=40)

        try:
            self.page.wait_for_function(
                """([cpfMasc, cpfRaw]) => {
                    const rows = document.querySelectorAll('.ui-datatable tbody tr');
                    if (rows.length === 0) return false;
                    const txt = rows[0].innerText || '';
                    return txt.includes(cpfMasc) || txt.includes(cpfRaw) || txt.toLowerCase().includes('nenhum registro');
                }""",
                arg=[cpf_mascara, cpf_limpo],
                timeout=10000,
            )
        except PlaywrightTimeoutError:
            return False

        self.page.wait_for_timeout(400)
        linhas = self.page.locator(".ui-datatable tbody tr")
        return linhas.count() > 0 and "nenhum registro" not in normalizar_texto(linhas.first.inner_text())

    def _abrir_linha_grid_beneficiario(self, linha: Locator) -> None:
        """Na grid principal de beneficiários (beneficiario-grid.xhtml), abre a ficha via dblclick."""
        assert self.page is not None
        url_antes = self.page.url

        celula = linha.locator("td").first
        celula.click()
        self.page.wait_for_timeout(450)

        celula_atualizada = linha.locator("td").first
        box = celula_atualizada.bounding_box()
        if box:
            self.page.mouse.dblclick(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        else:
            celula_atualizada.dblclick()

        try:
            self.page.wait_for_function(
                "(urlAntiga) => window.location.href !== urlAntiga",
                arg=url_antes,
                timeout=12000,
            )
        except PlaywrightTimeoutError:
            celula_retry = linha.locator("td").first
            box_retry = celula_retry.bounding_box()
            if box_retry:
                self.page.mouse.dblclick(
                    box_retry["x"] + box_retry["width"] / 2,
                    box_retry["y"] + box_retry["height"] / 2,
                )
            self.page.wait_for_function(
                "(urlAntiga) => window.location.href !== urlAntiga",
                arg=url_antes,
                timeout=12000,
            )

    def _abrir_linha_clique_simples(self, linha: Locator) -> None:
        """Dentro da ficha do beneficiário (Propriedade / Atendimento), abre com um clique simples."""
        assert self.page is not None
        url_antes = self.page.url
        linha.scroll_into_view_if_needed()
        linha.locator("td").first.click()

        self.page.wait_for_function(
            "(urlAntiga) => window.location.href !== urlAntiga",
            arg=url_antes,
            timeout=12000,
        )

    def _aguardar_ficha_beneficiario(self) -> None:
        """Aguarda a página beneficiario-crud.xhtml carregar com o formulário visível."""
        assert self.page is not None
        self.page.wait_for_function(
            "() => window.location.href.includes('beneficiario-crud.xhtml')",
            timeout=12000,
        )
        self.page.locator("label:has-text('Nome do Beneficiário')").first.wait_for(state="visible", timeout=12000)

    def _alterar_ano_uf(self, ano: str) -> bool:
        """Seleciona o ano/exercício (ex.: '2025') nos controles acima da tabela de UF."""
        assert self.page is not None
        dropdowns = self.page.locator("form .ui-selectonemenu").filter(has_text=re.compile(r"202\d"))
        if dropdowns.count() > 0:
            dropdowns.first.click()
            self.page.wait_for_timeout(300)
            opcao = self.page.locator(".ui-selectonemenu-panel:visible li").filter(has_text=ano).first
            if opcao.count() > 0:
                opcao.click()
                self.page.wait_for_timeout(600)
                return True

        select_nativo = self.page.locator("form select").filter(has_text=re.compile(r"202\d")).first
        if select_nativo.count() > 0:
            select_nativo.select_option(label=ano)
            self.page.wait_for_timeout(600)
            return True

        return False

    def consultar_unidade_familiar(self, cpf: str) -> dict:
        """
        Consulta 'Consultar Unidade Familiar' pelo CPF (tenta 2026; se não achar, tenta 2025)
        e retorna {'existe': True, 'extensionista': '...', 'ano_uf': '...'} ou {'existe': False}.
        """
        assert self.page is not None
        cpf_limpo = limpar_cpf_cnpj(cpf)
        if not cpf_limpo:
            return {"existe": False}

        self._ir_para_menu("uf")

        filtros_tabela = self.page.locator(".ui-datatable thead input")
        campo_cpf = filtros_tabela.nth(2) if filtros_tabela.count() >= 3 else self.page.locator("input[placeholder*='CPF' i]").first

        ano_encontrado = "2026"
        encontrou = self._filtrar_tabela_cpf(campo_cpf, cpf_limpo)

        if not encontrou and self._alterar_ano_uf("2025"):
            ano_encontrado = "2025"
            campo_cpf = self.page.locator(".ui-datatable thead input").nth(2)
            encontrou = self._filtrar_tabela_cpf(campo_cpf, cpf_limpo)

        if not encontrou:
            return {"existe": False}

        linhas = self.page.locator(".ui-datatable tbody tr")
        colunas = linhas.first.locator("td")
        extensionista = colunas.nth(0).inner_text().strip() if colunas.count() > 0 else ""

        return {
            "existe": True,
            "extensionista": extensionista,
            "ano_uf": ano_encontrado,
        }

    def _ler_lat_lon_visivel(self) -> tuple[float, float] | None:
        """Lê campos Latitude e Longitude visíveis na tela atual."""
        assert self.page is not None
        lat_input = self.page.locator("label:has-text('Latitude')").locator("..").locator("input").first
        lon_input = self.page.locator("label:has-text('Longitude')").locator("..").locator("input").first
        if lat_input.count() > 0 and lon_input.count() > 0:
            lat = _parse_coordenada_decimal(lat_input.input_value())
            lon = _parse_coordenada_decimal(lon_input.input_value())
            if lat is not None and lon is not None:
                return (lat, lon)
        return None

    def _extrair_coordenadas_propriedade(self) -> tuple[float, float] | None:
        """
        Abre a propriedade listada na seção 'Propriedades' na ficha do beneficiário
        (DataTable com coluna 'Última Atualização' e ícone de casa na última coluna)
        e extrai (Latitude, Longitude).
        """
        assert self.page is not None
        tabela_prop = self.page.locator(".ui-datatable").filter(has_text="Última Atualização").first
        if tabela_prop.count() == 0:
            return None

        linhas_prop = tabela_prop.locator("tbody tr")
        if linhas_prop.count() == 0 or "nenhum registro" in normalizar_texto(linhas_prop.first.inner_text()):
            return None

        url_ficha = self.page.url
        linha_alvo = linhas_prop.first
        linha_alvo.scroll_into_view_if_needed()

        icone_casa = linha_alvo.locator("td").last.locator("button, a, i, span").first
        if icone_casa.count() > 0:
            icone_casa.click()
        else:
            linha_alvo.locator("td").first.click()

        try:
            self.page.wait_for_function(
                "(urlAntiga) => window.location.href !== urlAntiga",
                arg=url_ficha,
                timeout=8000,
            )
        except PlaywrightTimeoutError:
            linha_alvo.locator("td").first.click()
            self.page.wait_for_function(
                "(urlAntiga) => window.location.href !== urlAntiga",
                arg=url_ficha,
                timeout=10000,
            )

        self.page.wait_for_load_state("networkidle")
        self.page.locator("label:has-text('Latitude')").first.wait_for(state="visible", timeout=10000)
        coords = self._ler_lat_lon_visivel()

        self.page.go_back(wait_until="networkidle")
        self._aguardar_ficha_beneficiario()
        return coords

    def _extrair_coordenadas_atendimento_atual(self) -> tuple[float, float] | None:
        """
        Clica no botão com ícone `.pi-map-marker` (`formulario:j_idt51`), aguarda o Google Maps
        resolver a URL com as coordenadas decimais e extrai (lat, lon).
        """
        assert self.page is not None
        assert self._context is not None

        btn_mapa = self.page.locator("button:has(.pi-map-marker):not([disabled])").first
        if btn_mapa.count() > 0:
            aba_maps = None
            try:
                with self._context.expect_page(timeout=8000) as nova_aba_info:
                    btn_mapa.click()
                aba_maps = nova_aba_info.value

                try:
                    aba_maps.wait_for_url(re.compile(r"-?\d+\.\d+,\s*-?\d+\.\d+"), timeout=8000)
                except PlaywrightTimeoutError:
                    aba_maps.wait_for_load_state("networkidle", timeout=5000)

                coords = _extrair_coords_de_url(aba_maps.url)
                if not coords:
                    coords = _extrair_coords_de_url(aba_maps.content())

                aba_maps.close()
                self.page.evaluate("() => { const f = document.querySelector('#formulario'); if (f) f.target = ''; }")
                if coords:
                    return coords
            except Exception:
                if aba_maps and not aba_maps.is_closed():
                    aba_maps.close()
                self.page.evaluate("() => { const f = document.querySelector('#formulario'); if (f) f.target = ''; }")

        return self._ler_lat_lon_visivel()

    def _extrair_detalhes_atendimento_aberto(self, metodo_linha: str, data_linha: str, id_linha: str) -> dict:
        """Extrai todos os campos auditáveis de um Atendimento aberto na tela."""
        assert self.page is not None
        self.page.wait_for_selector("text=/Atividades Cadastradas|Orientação Técnica|Observação/i", timeout=10000)

        coordenadas = self._extrair_coordenadas_atendimento_atual()

        observacao = ""
        obs_locator = self.page.locator("label:has-text('Observação')").locator("..").locator("textarea, input").first
        if obs_locator.count() > 0:
            observacao = obs_locator.input_value().strip()

        dados = {
            "codigo_atendimento": limpar_id(id_linha),
            "metodo": metodo_linha.strip(),
            "data_atendimento": data_linha.strip(),
            "codigo_cliente": "",
            "atividade_produtiva": "",
            "tem_isencao_icms": "",
            "licenciamento_ambiental": "",
            "outorga_agua": "",
            "tarifa_verde": "",
            "quantidade_medidores": "",
            "tem_foto_medidor": False,
            "tem_foto_conta": False,
            "coordenadas": coordenadas,
            "observacao": observacao,
        }

        tabela_atividades = self.page.locator(".ui-datatable").filter(has_text="Orientação Técnica").first
        if tabela_atividades.count() > 0:
            tabela_atividades.scroll_into_view_if_needed()
            linhas_ativ = tabela_atividades.locator("tbody tr")
            for i in range(linhas_ativ.count()):
                cols = linhas_ativ.nth(i).locator("td")
                if cols.count() < 4:
                    continue
                nome_atividade = normalizar_texto(cols.nth(2).inner_text())
                valor_orientacao = cols.nth(3).inner_text().strip()

                if "atividade produtiva" in nome_atividade:
                    dados["atividade_produtiva"] = valor_orientacao
                elif "codigo do cliente" in nome_atividade or "codigo de cliente" in nome_atividade:
                    dados["codigo_cliente"] = valor_orientacao
                elif "isencao de icms" in nome_atividade:
                    dados["tem_isencao_icms"] = valor_orientacao
                elif "licenciamento ambiental" in nome_atividade:
                    dados["licenciamento_ambiental"] = valor_orientacao
                elif "outorga" in nome_atividade:
                    dados["outorga_agua"] = valor_orientacao
                elif "tarifa verde" in nome_atividade:
                    dados["tarifa_verde"] = valor_orientacao
                elif "quantidade de medidores" in nome_atividade:
                    dados["quantidade_medidores"] = valor_orientacao

        # Rola até a parte inferior da página para ler a tabela de documentos anexados
        self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        self.page.wait_for_timeout(300)

        if not eh_metodo_simplificado(metodo_linha):
            tabela_docs = self.page.locator(".ui-datatable").filter(has_text="Nome do arquivo").first
            if tabela_docs.count() > 0:
                tabela_docs.scroll_into_view_if_needed()
                linhas_docs = tabela_docs.locator("tbody tr")
                qtd_arquivos = 0
                for i in range(linhas_docs.count()):
                    texto_doc = normalizar_texto(linhas_docs.nth(i).inner_text())
                    if texto_doc and "nenhum registro" not in texto_doc:
                        qtd_arquivos += 1
                dados["tem_foto_medidor"] = qtd_arquivos >= 1
                dados["tem_foto_conta"] = qtd_arquivos >= 2

        return dados

    def consultar_beneficiario_completo(self, cpf: str) -> tuple[dict, list[dict]]:
        """
        Busca o beneficiário pelo CPF, abre sua ficha, coleta coordenadas da propriedade
        (se houver) e extrai os atendimentos da whitelist SEFAZ.
        """
        assert self.page is not None
        cpf_limpo = limpar_cpf_cnpj(cpf)
        if not cpf_limpo:
            return {}, []

        self._ir_para_menu("beneficiario")

        campo_cpf = self.page.locator(".ui-datatable thead input").nth(1)
        if not self._filtrar_tabela_cpf(campo_cpf, cpf_limpo):
            return {}, []

        linhas = self.page.locator(".ui-datatable tbody tr")
        self._abrir_linha_grid_beneficiario(linhas.first)
        self._aguardar_ficha_beneficiario()

        nome_input = self.page.locator("label:has-text('Nome do Beneficiário')").locator("..").locator("input").first
        nome_benef = nome_input.input_value().strip() if nome_input.count() > 0 else ""

        coord_propriedade = self._extrair_coordenadas_propriedade()

        dados_beneficiario = {
            "nome": nome_benef,
            "coordenadas": coord_propriedade,
        }

        atendimentos_sefaz: list[dict] = []
        tabela_atend = self.page.locator(".ui-datatable").filter(has_text="Método").first
        if tabela_atend.count() > 0:
            linhas_atend = tabela_atend.locator("tbody tr")
            total_atend = linhas_atend.count()

            indices_sefaz: list[tuple[int, str, str, str]] = []
            for idx in range(total_atend):
                texto_linha = normalizar_texto(linhas_atend.nth(idx).inner_text())
                if not texto_linha or "nenhum registro" in texto_linha:
                    continue
                cols = linhas_atend.nth(idx).locator("td")
                if cols.count() < 4:
                    continue
                id_atend = cols.nth(0).inner_text().strip()
                data_atend = cols.nth(1).inner_text().strip()
                metodo_atend = cols.nth(3).inner_text().strip()
                if eh_metodo_sefaz(metodo_atend):
                    indices_sefaz.append((idx, id_atend, data_atend, metodo_atend))

            for idx, id_atend, data_atend, metodo_atend in indices_sefaz:
                tabela_atual = self.page.locator(".ui-datatable").filter(has_text="Método").first
                self._abrir_linha_clique_simples(tabela_atual.locator("tbody tr").nth(idx))
                detalhes = self._extrair_detalhes_atendimento_aberto(metodo_atend, data_atend, id_atend)
                atendimentos_sefaz.append(detalhes)
                self.page.go_back(wait_until="networkidle")
                self._aguardar_ficha_beneficiario()

        return dados_beneficiario, atendimentos_sefaz

    def consultar_contexto_cpf(self, cpf: str) -> tuple[dict, dict, list[dict]]:
        """Consulta completa (UF + Beneficiário + Atendimentos SEFAZ) para um CPF."""
        dados_uf = self.consultar_unidade_familiar(cpf)
        dados_beneficiario, atendimentos = self.consultar_beneficiario_completo(cpf)
        return dados_uf, dados_beneficiario, atendimentos