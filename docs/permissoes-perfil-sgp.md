# Permissões por perfil SGP

## Objetivo

Traduzir os acessos consultados pelo Gateway para os códigos do contrato
legado. O MS-Token mantém o catálogo do EOL DB APOIO; as concessões por
perfil ficam no provedor de autorização, consultado pelo Gateway.

## Endpoint `POST /identidade-token/api/v1/perfis/sgp/permissoes/traduzir/`

A chamada exige a API Key do MS-Token, no cabeçalho definido por `API_KEY_HEADER`.

```json
{
  "acessos": [
    {"modulo_id": 10, "acao": 1},
    {"modulo_id": 10, "acao": 4}
  ]
}
```

As ações são `1` consultar, `2` inserir, `3` excluir e `4` alterar.
Cada par de módulo e ação é traduzido exatamente, sem combinar ações
de módulos diferentes. Pares sem código correspondente são ignorados.

| HTTP | Comportamento |
| --- | --- |
| `200` | Lista de códigos inteiros, únicos e ordenados; pode ser vazia. |
| `400` | Corpo ou ação inválidos. |
| `401` | API Key ausente ou inválida. |

Exemplo de resposta:

```json
[101, 104]
```

## Carga pelo ETL

O catálogo entra pelo `POST /identidade-token/api/v1/etl/push-batch`,
na seção opcional `codigos_permissoes_sgp`:

```json
{
  "usuarios": [],
  "codigos_permissoes_sgp": [
    {"codigo": 101, "modulo_id": 10, "acao": 1},
    {"codigo": 104, "modulo_id": 10, "acao": 4}
  ]
}
```

Essa seção representa o catálogo completo do sistema 1000, obtido de
`public.modulos`: `id` é o código legado, `idmodcoresso` identifica o módulo
e `idacao` identifica a ação. O modelo `CodigoPermissaoLegado` mantém
esses dados separados das projeções de usuários existentes.

- Códigos repetidos no lote são rejeitados antes da gravação.
- Códigos omitidos de uma seção enviada são removidos do catálogo SGP.
- Uma seção vazia limpa o catálogo SGP, preservando outros sistemas.
- Omitir a seção preserva o catálogo e a resposta dos lotes anteriores.
- Todas as seções são validadas e gravadas na mesma transação.

O retorno mantém os totais de usuários no primeiro nível e acrescenta
`processados`, `criados`, `atualizados` e `removidos` dentro de
`codigos_permissoes_sgp`, somente quando a seção é enviada.
