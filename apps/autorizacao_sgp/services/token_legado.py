"""Serviços compartilhados de emissão dos JWTs legados."""

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import jwt
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

_CLAIM_NOME_IDENTIDADE = (
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name"
)

_VALIDADE_TOKEN_MINUTOS = 180
_HEADERS_API_KEY = settings.API_KEY_GATEWAY_MS_HEADER
_API_KEY_GATEWAY_MS = settings.API_KEY_GATEWAY_MS


class ContaInvalidaError(Exception):
    """Indica que o provedor não confirmou uma conta ativa."""


class ConfirmacaoContaIndisponivelError(Exception):
    """Indica que o gateway não forneceu uma confirmação válida."""


def confirmar_conta(id_conta: str, login: str) -> None:
    """Confirma a identidade da conta antes da emissão do JWT.

    Args:
        id_conta: Identificador da conta no provedor de identidade.
        login: Login associado à conta consultada.

    Raises:
        ContaInvalidaError: Se o gateway indicar conta inválida.
        ConfirmacaoContaIndisponivelError: Se a integração falhar
            ou retornar uma resposta incompatível.
        ImproperlyConfigured: Se faltar configuração do gateway.
    """
    base = settings.GATEWAY_MS_URL.rstrip("/")

    if not base or not settings.API_KEY_GATEWAY_MS:
        raise ImproperlyConfigured("Configure a integração com o gateway.")

    try:
        if not urlsplit(base).path:
            base += "/identidade-gateway"

        resposta = httpx.post(
            f"{base}/api/v1/eol-autenticacao/conta/validar/",
            json={
                "id_conta": id_conta,
                "login": login,
            },
            headers={
                _HEADERS_API_KEY: _API_KEY_GATEWAY_MS,
            },
            timeout=settings.GATEWAY_MS_TIMEOUT,
        )

        resposta.raise_for_status()
        dados = resposta.json()

    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as erro:
        raise ConfirmacaoContaIndisponivelError from erro

    if resposta.status_code != 200 or not isinstance(dados, dict):
        raise ConfirmacaoContaIndisponivelError

    if dados.get("valida") is False:
        raise ContaInvalidaError

    if dados.get("valida") is not True:
        raise ConfirmacaoContaIndisponivelError


def obter_configuracao_jwt() -> tuple[str, str, str]:
    """Obtém as configurações de assinatura do JWT legado.

    Returns:
        Emissor, audiência e chave de assinatura, respectivamente.

    Raises:
        ImproperlyConfigured: Se alguma configuração estiver ausente.
    """
    emissor = settings.EOL_JWT_ISSUER
    audiencia = settings.EOL_JWT_AUDIENCE
    chave = settings.EOL_JWT_SIGNING_KEY

    if not emissor or not audiencia or not chave:
        raise ImproperlyConfigured("Configure a assinatura do JWT legado.")

    return emissor, audiencia, chave


def gerar_token_legado(
    *,
    login: str,
    nome: str,
    rf: str,
    perfil: UUID,
    permissoes: list[int],
    configuracao: tuple[str, str, str],
    login_adm: str | None = None,
    nome_adm: str | None = None,
) -> dict[str, Any]:
    """Gera um JWT compatível com os serviços legados do EOL.

    Args:
        login: Login do usuário principal.
        nome: Nome completo do usuário principal.
        rf: Identificador utilizado na claim legada de RF.
        perfil: Identificador do perfil solicitado.
        permissoes: Códigos legados de permissão.
        configuracao: Emissor, audiência e chave de assinatura.
        login_adm: Login opcional do administrador de suporte.
        nome_adm: Nome opcional do administrador de suporte.

    Returns:
        Token assinado, data de expiração em UTC e lista de
        códigos de permissão.

    Raises:
        ValueError: Se houver login administrativo sem nome
            administrativo resolvido.
        jwt.PyJWTError: Se a assinatura do JWT falhar.
    """
    emissor, audiencia, chave = configuracao

    inicio = datetime.now(UTC).replace(microsecond=0)
    expiracao = inicio + timedelta(minutes=_VALIDADE_TOKEN_MINUTOS)

    claims: dict[str, Any] = {
        _CLAIM_NOME_IDENTIDADE: login,
        "login": login,
        "nome": nome,
        "rf": rf,
        "perfil": str(perfil),
        "iss": emissor,
        "aud": audiencia,
        "nbf": inicio,
        "exp": expiracao,
    }

    roles = [str(codigo) for codigo in permissoes]

    if roles:
        claims["roles"] = roles[0] if len(roles) == 1 else roles

    if login_adm:
        if nome_adm is None:
            raise ValueError("Nome do administrador não resolvido.")

        claims["login_adm_suporte"] = login_adm
        claims["nome_adm_suporte"] = nome_adm

    return {
        "token": jwt.encode(
            claims,
            chave,
            algorithm="HS256",
        ),
        "dataExpiracaoToken": expiracao,
        "permissoes": permissoes,
    }
