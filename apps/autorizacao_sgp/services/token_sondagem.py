"""Emissão do JWT legado da Sondagem."""

from typing import Any
from uuid import UUID

from apps.autorizacao_sgp.services.grupos_e_permissoes import (
    traduzir_permissoes_sondagem,
)
from apps.autorizacao_sgp.services.token_legado import (
    ConfirmacaoContaIndisponivelError as ConfirmacaoContaIndisponivelError,
)
from apps.autorizacao_sgp.services.token_legado import (
    ContaInvalidaError as ContaInvalidaError,
)
from apps.autorizacao_sgp.services.token_legado import (
    confirmar_conta,
    gerar_token_legado,
    obter_configuracao_jwt,
)


def emitir_token_sondagem(
    *,
    id_conta: str,
    login: str,
    nome: str,
    rf: str,
    perfil: UUID,
    acessos: list[dict[str, Any]],
) -> dict[str, Any]:
    """Confirma a conta e emite o JWT legado da Sondagem.

    Args:
        id_conta: Identificador da conta no provedor de identidade.
        login: Login confirmado junto ao identificador da conta.
        nome: Nome do usuário incluído no token.
        rf: Registro funcional do usuário, quando disponível.
        perfil: UUID do perfil solicitado.
        acessos: Recursos e ações concedidos ao perfil.

    Returns:
        Token assinado, data de expiração em UTC e códigos de
        permissão referentes aos módulos da Sondagem.

    Raises:
        ContaInvalidaError: Se o gateway indicar conta inválida.
        ConfirmacaoContaIndisponivelError: Se a confirmação falhar.
        ImproperlyConfigured: Se faltar configuração de integração
            ou assinatura.
        ValueError: Se os acessos não permitirem tradução válida.
        jwt.PyJWTError: Se a assinatura do token falhar.
    """
    confirmar_conta(id_conta, login)

    configuracao = obter_configuracao_jwt()

    permissoes = traduzir_permissoes_sondagem(acessos)

    return gerar_token_legado(
        login=login,
        nome=nome,
        rf=rf,
        perfil=perfil,
        permissoes=permissoes,
        configuracao=configuracao,
    )
