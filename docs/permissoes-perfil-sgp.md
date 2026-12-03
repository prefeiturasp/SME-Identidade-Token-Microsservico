# Permissões por perfil SGP

## Objetivo

Traduzir os acessos consultados pelo Gateway para os códigos do contrato
legado. O MS-Token mantém o catálogo do EOL DB APOIO; as concessões por
perfil ficam no provedor de autorização, consultado pelo Gateway.

O catálogo é persistido em `autorizacao_sgp.CodigoPermissaoSGP`.
A associação `PermissaoGrupoSGP`, correspondente a `public.permissoes`
de APOIO, é reservada para compatibilidade e não é usada na tradução nem
na decisão de acesso.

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

O catálogo também preserva códigos de APOIO com módulo CoreSSO nulo para
manter suas associações com grupos. Esses registros não participam da
tradução de acessos.

| HTTP | Comportamento |
| --- | --- |
| `200` | Lista de códigos inteiros, únicos e ordenados; pode ser vazia. |
| `400` | Corpo ou ação inválidos. |
| `401` | API Key ausente ou inválida. |

Exemplo de resposta:

```json
[101, 104]
```

## Consulta dos códigos cadastrados

O catálogo também pode ser consultado diretamente, com o ID local que
identifica o código nas associações de grupo. Essa consulta retorna os dados
persistidos; a tradução de pares de módulo e ação continua disponível
no endpoint existente. Nenhuma dessas operações concede acesso ao usuário.

## Carga pelo ETL

O catálogo entra pelo `POST /identidade-token/api/v1/autorizacao-sgp/push-batch/`,
na seção opcional `codigos_permissoes_sgp`:

```json
{
  "codigos_permissoes_sgp": [
    {"codigo": 101, "modulo_id": 10, "acao": 1},
    {"codigo": 104, "modulo_id": 10, "acao": 4}
  ]
}
```

Essa seção representa o catálogo completo do sistema 1000, obtido de
`public.modulos`: `id` é o código legado, `idmodcoresso` identifica o módulo
e `idacao` identifica a ação. O modelo `CodigoPermissaoSGP` mantém
esses dados separados das projeções de usuários existentes.

- Códigos repetidos no lote são rejeitados antes da gravação.
- Códigos omitidos de uma seção enviada são removidos do catálogo SGP.
- Uma seção vazia limpa o catálogo SGP, preservando outros sistemas.
- Omitir a seção preserva o catálogo e a resposta dos lotes anteriores.
- Todas as seções são validadas e gravadas na mesma transação.

O retorno apresenta `processados`, `criados`, `atualizados` e `removidos` dentro de
`codigos_permissoes_sgp`, somente quando a seção é enviada.

A rota de autorização recebe as tabelas em campos separados, sem atributos
de usuários. A persistência usa operações em lote de até 500 registros e
uma única transação. IDs locais são preservados nas reexecuções.

O campo `codigos_permissoes_sgp` continua aceito no `etl/push-batch` anterior
para compatibilidade. As demais tabelas SGP devem usar a rota dedicada.
