"""Emissão do JWT legado do SGP."""

from typing import Any
from uuid import UUID

from apps.autorizacao_sgp.services.grupos_e_permissoes import (
    traduzir_permissoes_sgp,
)
from apps.autorizacao_sgp.services.token_legado import (
    confirmar_conta,
    gerar_token_legado,
    obter_configuracao_jwt,
)


def emitir_token_sgp(
    *,
    id_conta: str,
    login: str,
    nome: str,
    rf: str,
    perfil: UUID,
    acessos: list[dict[str, Any]],
    login_adm: str | None = None,
    nome_adm: str | None = None,
) -> dict[str, Any]:
    """Confirma a conta e emite o JWT legado do SGP.

    Args:
        id_conta: Identificador da conta no provedor de identidade.
        login: Login do usuário principal.
        nome: Nome completo do usuário principal.
        rf: Identificador utilizado na claim legada de RF.
        perfil: GUID do perfil solicitado.
        acessos: Recursos e ações concedidas ao perfil.
        login_adm: Login opcional do administrador de suporte.
        nome_adm: Nome opcional do administrador de suporte,
            previamente resolvido pelo gateway.

    Returns:
        Token assinado, data de expiração em UTC e códigos
        de permissão do SGP.

    Raises:
        ContaInvalidaError: Se o gateway indicar conta inválida.
        ConfirmacaoContaIndisponivelError: Se a confirmação falhar.
        ImproperlyConfigured: Se faltar configuração de integração
            ou assinatura.
        ValueError: Se não houver acessos elegíveis, ocorrer erro
            na tradução ou faltar o nome do administrador.
        jwt.PyJWTError: Se a assinatura do token falhar.
    """
    confirmar_conta(id_conta, login)

    configuracao = obter_configuracao_jwt()

    permissoes = traduzir_permissoes_sgp(
        acessos,
        exigir_acessos=True,
    )

    return gerar_token_legado(
        login=login,
        nome=nome,
        rf=rf,
        perfil=perfil,
        permissoes=permissoes,
        configuracao=configuracao,
        login_adm=login_adm,
        nome_adm=nome_adm,
    )
