"""Emissão do JWT legado da Sondagem."""

from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import jwt
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.autorizacao_sgp.services.grupos_e_permissoes import (
    traduzir_permissoes_sondagem,
)

_CLAIM_NOME_IDENTIDADE = (
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name"  # NOSONAR
)


class ContaInvalidaError(Exception):
    """O provedor não confirmou uma conta ativa para o ID e o login."""


class ConfirmacaoContaIndisponivelError(Exception):
    """O gateway não forneceu uma confirmação válida."""


def _confirmar_conta(id_conta: str, login: str) -> None:
    """Exige confirmação atual do provedor antes de cada emissão."""
    base = settings.GATEWAY_MS_URL.rstrip("/")
    if not base or not settings.API_KEY_GATEWAY_MS:
        raise ImproperlyConfigured("Configure a integração com o gateway.")
    try:
        if not urlsplit(base).path:
            base += "/identidade-gateway"
        resposta = httpx.post(
            f"{base}/api/v1/eol-autenticacao/conta/validar/",
            json={"id_conta": id_conta, "login": login},
            headers={
                settings.API_KEY_GATEWAY_MS_HEADER: settings.API_KEY_GATEWAY_MS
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


def emitir_token_sondagem(
    *,
    id_conta: str,
    login: str,
    nome: str,
    rf: str,
    perfil: UUID,
    acessos: list[dict[str, Any]],
) -> dict[str, Any]:
    """Confirma a conta e assina as permissões do perfil no formato legado."""
    _confirmar_conta(id_conta, login)
    emissor = settings.EOL_JWT_ISSUER
    audiencia = settings.EOL_JWT_AUDIENCE
    chave = settings.EOL_JWT_SIGNING_KEY
    if not emissor or not audiencia or not chave:
        raise ImproperlyConfigured(
            "Configure a assinatura do JWT da Sondagem."
        )
    permissoes = traduzir_permissoes_sondagem(acessos)
    inicio = datetime.now(UTC).replace(microsecond=0)
    expiracao = inicio + timedelta(minutes=180)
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
    return {
        "token": jwt.encode(claims, chave, algorithm="HS256"),
        "dataExpiracaoToken": expiracao,
        "permissoes": permissoes,
    }
