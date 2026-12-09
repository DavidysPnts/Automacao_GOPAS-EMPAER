import re
from src.higienizacao import limpar_cpf_cnpj, normalizar_texto

TERMOS_CONTEXTO_SUBSTITUICAO = (
    "falecido",
    "falecida",
    "faleceu",
    "obito",
    "substituto",
    "substituta",
    "substituindo",
    "substituido",
    "assumiu a propriedade",
    "assumiu a titularidade",
)

STOPWORDS_ANTES_NOME = {
    "o", "a", "os", "as", "do", "da", "dos", "das", "de",
    "filho", "filha", "esposo", "esposa", "viuvo", "viuva",
    "herdeiro", "herdeira", "irmao", "irma", "neto", "neta",
    "sobrinho", "sobrinha", "conjuge", "companheiro", "companheira",
    "substituto", "substituta", "titular", "atual", "novo", "nova",
    "sr", "sra", "senhor", "senhora", "foi", "por", "pelo", "pela",
}

REGEX_CPF = re.compile(r"\b(\d{3}\.?\d{3}\.?\d{3}-?\d{2})\b")


def _validar_cpf(cpf_limpo: str) -> bool:
    if len(cpf_limpo) != 11 or not cpf_limpo.isdigit():
        return False
    if cpf_limpo == cpf_limpo[0] * 11:
        return False

    soma1 = sum(int(cpf_limpo[i]) * (10 - i) for i in range(9))
    dv1 = (soma1 * 10 % 11) % 10
    if dv1 != int(cpf_limpo[9]):
        return False

    soma2 = sum(int(cpf_limpo[i]) * (11 - i) for i in range(10))
    dv2 = (soma2 * 10 % 11) % 10
    return dv2 == int(cpf_limpo[10])


def _extrair_nome_proximo(trecho_antes_cpf: str, trecho_depois_cpf: str) -> str:
    # 1. Tenta extrair palavras consecutivas que formam nome próprio imediatamente antes do CPF
    # Ex.: "Quem assumiu a propriedade foi o filho Gutemberg Barreto CPF - "
    limpo_antes = re.sub(
        r"(?:\b(?:cpf|cnpj|n[º°o]?|numero|num)\b[\s:.-]*)+$",
        "",
        trecho_antes_cpf.strip(),
        flags=re.IGNORECASE,
    )
    limpo_antes = re.sub(r"[\s:;\-–—,\.\(\)]+$", "", limpo_antes)

    tokens = [t.strip(".,;:()[]{}-–—") for t in limpo_antes.split() if t.strip(".,;:()[]{}-–—")]
    candidatos = []
    for token in reversed(tokens):
        token_norm = normalizar_texto(token)
        if token_norm in STOPWORDS_ANTES_NOME:
            break
        if any(char.isdigit() for char in token):
            break
        # Aceita conectivos curtos no meio do nome (ex.: "da", "de", "dos") apenas se já houver sobrenome
        if token_norm in {"da", "de", "do", "das", "dos", "e"}:
            if candidatos:
                candidatos.append(token)
                continue
            break
        if len(token) >= 2 and token[0].isalpha():
            candidatos.append(token)
        else:
            break

    while candidatos and normalizar_texto(candidatos[-1]) in {"da", "de", "do", "das", "dos", "e"}:
        candidatos.pop()

    if len(candidatos) >= 2:
        return " ".join(reversed(candidatos)).upper()

    # 2. Caso o nome venha depois do CPF (ex.: "CPF 427.821.804-44 - Gutemberg Barreto")
    limpo_depois = re.sub(r"^[\s:;\-–—,\.\(\)]+", "", trecho_depois_cpf.strip())
    tokens_depois = []
    for token in limpo_depois.split():
        limpo = token.strip(".,;:()[]{}-–—")
        if not limpo or any(c.isdigit() for c in limpo):
            break
        if normalizar_texto(limpo) in STOPWORDS_ANTES_NOME and not tokens_depois:
            continue
        if len(limpo) >= 2 and limpo[0].isalpha():
            tokens_depois.append(limpo)
        elif normalizar_texto(limpo) in {"da", "de", "do", "das", "dos", "e"} and tokens_depois:
            tokens_depois.append(limpo)
        else:
            break

    while tokens_depois and normalizar_texto(tokens_depois[-1]) in {"da", "de", "do", "das", "dos", "e"}:
        tokens_depois.pop()

    if len(tokens_depois) >= 2:
        return " ".join(tokens_depois).upper()

    return ""


def extrair_dados_substituto(observacao: str, cpf_titular: str = "") -> dict | None:
    """
    Analisa a observação de um atendimento em busca de menção a falecimento/substituição
    e extrai o CPF (11 dígitos válidos, distinto do titular) e o nome do substituto.

    Retorna:
        {"cpf": "42782180444", "nome": "GUTEMBERG BARRETO"} ou None se não houver substituto.
    """
    if not observacao or not str(observacao).strip():
        return None

    texto = str(observacao).strip()
    texto_norm = normalizar_texto(texto)

    if not any(termo in texto_norm for termo in TERMOS_CONTEXTO_SUBSTITUICAO):
        return None

    cpf_titular_limpo = limpar_cpf_cnpj(cpf_titular) if cpf_titular else ""

    for match in REGEX_CPF.finditer(texto):
        cpf_limpo = limpar_cpf_cnpj(match.group(1))

        if cpf_titular_limpo and cpf_limpo == cpf_titular_limpo:
            continue

        if not _validar_cpf(cpf_limpo):
            continue

        trecho_antes = texto[:match.start()]
        trecho_depois = texto[match.end():]
        nome = _extrair_nome_proximo(trecho_antes, trecho_depois)

        return {
            "cpf": cpf_limpo,
            "nome": nome,
        }

    return None