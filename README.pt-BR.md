# Hemomnesis

**Memória compacta e canônica para agentes de IA — escrita em [Blood](https://github.com/anomalyco/blood).**

O Hemomnesis dá a qualquer agente uma memória persistente para salvar e buscar em
milissegundos, sem servidor, sem conta e sem chave de API. As memórias são
comprimidas em códigos Base62 curtos; segredos (chaves de API, e-mails, URLs,
UUIDs) são isolados automaticamente num banco-cofre separado e nunca entram
no vocabulário pesquisável.

O nome: *hemo* (sangue) + *anamnesis* — a resposta de memória amplificada
na segunda exposição, quando o corpo lembra e reage mais forte. Escrito em
Blood, o Hemomnesis dá aos agentes essa mesma recordação de segunda exposição.
(Antes Marrow, renomeado em 2027-01-01 por colisão de nome com MCPs de
memória existentes.)

- **Um binário, zero serviços.** CLI + servidor MCP (JSON-RPC 2.0 via stdio).
- **Payloads ~67% menores** em benchmark: cada palavra distinta vira um código
  Base62 curto (`0`, `1`, …, `9`, `a`–`z`, `A`–`Z`, `10`, …).
- **Busca que perdoa:** ignora acentos (`memoria` acha `memória`), ranqueia
  por quantos termos da query casam e tem fallback fuzzy para erros de
  digitação e prefixos — tudo local e determinístico, sem embeddings e sem
  rede.
- **Segredo fora da busca:** tokens sensíveis vão para `vault.db` e aparecem
  só como `{{v:<id>}}` até serem revelados explicitamente.
- **Domínio público.** [Unlicense](LICENSE) — faça fork, venda, embuta, sem
  restrições.

> ⚠️ **Pré-alfa.** O Hemomnesis é construído sobre a Blood, linguagem em pré-alfa
> inicial, sem garantia de compatibilidade antes da 1.0. Criptografia e TLS
> da Blood não foram auditados — não dependa deles em produção. O sync
> opcional com Firebase compila, mas ainda não foi exercitado de ponta a
> ponta (veja [Limitações](#limitações)).

## Início rápido (< 1 minuto)

Requisitos: Linux x86-64/arm64 ou macOS em Apple Silicon, Clang 16+.

```sh
# 1. Instale a toolchain da Blood
curl -fsSL https://blood-lang.org/install.sh | sh
export PATH="$HOME/.blood/bin:$PATH"

# 2. Clone e compile o Hemomnesis
git clone https://github.com/HerreraCarlos81/hemomnesis.git
cd hemomnesis
./install.sh
```

O `install.sh` trava as dependências, checa, testa, gera o binário release e
imprime uma config MCP pronta para colar, com caminhos absolutos. Manualmente,
o equivalente é:

```sh
blood pkg lock && blood check && blood test && blood build --release
```

Primeira memória:

```sh
./hemomnesis save "O agente prefere Blood com a chave sk-proj-1234567890" --ns teste
./hemomnesis search "blood"
./hemomnesis list --ns teste
./hemomnesis stats
```

Stopwords são removidas, a chave vai para o cofre e o resto vira códigos
Base62. Os dados ficam em `~/.hemomnesis` (`memory.db` + `vault.db`); use
`HEMOMNESIS_DIR` para mudar.

## Conecte seu agente (MCP)

O Hemomnesis fala MCP via stdio: `hemomnesis mcp`. Todo agente com MCP usa o mesmo
formato — comando, args `["mcp"]` e, opcionalmente, `HEMOMNESIS_DIR`. Use
caminhos absolutos (rode `./install.sh` e copie a saída). Ferramentas:
`memory_save`, `memory_search`, `memory_list`, `memory_delete`,
`memory_stats`, `vault_reveal`, `memory_sync`.

### Claude Code

```sh
claude mcp add hemomnesis -- /caminho/absoluto/hemomnesis mcp
```

Ou em `.mcp.json` na raiz do projeto:

```json
{
  "mcpServers": {
    "hemomnesis": {
      "command": "/caminho/absoluto/hemomnesis",
      "args": ["mcp"],
      "env": { "HEMOMNESIS_DIR": "/caminho/absoluto/.hemomnesis" }
    }
  }
}
```

### Codex

Em `~/.codex/config.toml`:

```toml
[mcp_servers.hemomnesis]
command = "/caminho/absoluto/hemomnesis"
args = ["mcp"]
env = { HEMOMNESIS_DIR = "/caminho/absoluto/.hemomnesis" }
```

### OpenCode

Em `opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "hemomnesis": {
      "type": "local",
      "command": ["/caminho/absoluto/hemomnesis", "mcp"],
      "environment": { "HEMOMNESIS_DIR": "/caminho/absoluto/.hemomnesis" },
      "enabled": true
    }
  }
}
```

### Cursor / VS Code / Hermes / MCP genérico

Cursor (`.cursor/mcp.json`), Hermes e a maioria dos clientes aceitam o
formato genérico; o VS Code usa os mesmos campos sob `"servers"` em
`.vscode/mcp.json`:

```json
{
  "mcpServers": {
    "hemomnesis": {
      "command": "/caminho/absoluto/hemomnesis",
      "args": ["mcp"],
      "env": { "HEMOMNESIS_DIR": "/caminho/absoluto/.hemomnesis" }
    }
  }
}
```

Compartilhar um `HEMOMNESIS_DIR` entre agentes compartilha a memória (vale o
locking do SQLite); um diretório por agente isola, e namespaces separam
projetos dentro do mesmo banco.

### Sem MCP? Use a CLI

```sh
hemomnesis save "Carlos prefere etanol: mediu 11,8 km/l contra 12,5 gasolina" --ns global
hemomnesis search "etanol consumo"               # ranqueado (BM25 + MMR), sem acento, com fuzzy
hemomnesis search "notebook orcameto"            # erro de digitação? o fuzzy acha
hemomnesis search "deploy" --lambda 1.0          # desliga MMR para ordem BM25 pura
hemomnesis list --ns global --limit 20
hemomnesis delete m_xxxxxxxx
hemomnesis vault-reveal '{{v:a_xxxxxxxx}}'       # só quando precisar do segredo
hemomnesis stats
hemomnesis sync setup                            # wizard guiado BYO Firebase (~5 min)
hemomnesis sync status                           # testa auth + regras do Firestore (sem segredos)
hemomnesis sync                                  # sincroniza deltas (renova ID token automaticamente)
```

## Como funciona

**Salvar** roda um pipeline de 3 estágios: (1) extração de segredos para o
`vault.db` como `{{v:<id>}}`; (2) normalização — minúsculas, pontuação das
pontas removida, **acentos dobrados** (`memória` → `memoria`, `ç` → `c`) e
stopwords EN/PT removidas (negações ficam); (3) codificação Base62 pelo
dicionário palavra→código, alocando o próximo código para palavra nova.

**Buscar** converte a query do mesmo jeito e ranqueia as memórias via índice
invertido de postings com BM25 (`k1=1.2`, `b=0.75`, IDF não-negativo)
multiplicado por pesos de match: match exato vale **1,0**; variante morfológica
conhecida (singular/plural) vale **0,7**; termo desconhecido expande fuzzy
sobre o vocabulário — prefixo direto **0,5**, distância de edição 1 vale
**0,4**, distância 2 vale **0,3**. Em seguida, **MMR (Maximal Marginal
Relevance)** seleciona os top-`k` resultados iterativamente usando
`lambda * bm25_norm - (1 - lambda) * max_jaccard`, onde a similaridade é a
**sobreposição de Jaccard sobre os conjuntos de códigos Base62** (evitando que
quase-duplicatas dominem o topo quando existem alternativas diversas
relevantes). O `lambda` padrão é **0,7** (configurável via argumento `lambda`
em `memory_search` no MCP ou flag `--lambda` na CLI); `lambda = 1.0` reproduz a
ordem BM25 pura. Acento nunca importa; sinônimo não casa — busque com as
palavras da própria memória.

**Limite de saída no MCP:** `memory_search` e `memory_list` retornam um objeto
JSON `{"results": [...], "returned": N, "total": M, "truncated": bool}`
limitado por `max_chars` (caracteres UTF-8 do JSON serializado como proxy de
tokens, ~4 chars/token; padrão **8000** caracteres ≈ **2000** tokens).
Resultados inteiros além do limite são descartados — o texto nunca é cortado no
meio e o JSON é sempre válido. O primeiro resultado é sempre incluído mesmo que
sozinho ultrapasse `max_chars`, sinalizando `"truncated": true`.

**Armazenamento**: dois arquivos SQLite comuns (driver puro em Blood),
`memory.db` e `vault.db`. Faça backup como qualquer arquivo.

**Sync por deltas (opcional)**: com Firebase configurado, `hemomnesis sync`
troca apenas deltas de memórias — nunca tabelas de vocabulário, códigos
Base62 ou segredos do cofre.

### Protocolo de sync (vocabulário estritamente local)

- **O que é trocado**: deltas paginados de memórias no Firestore em
  `users/{uid}/hemomnesis_memories/{memory_id}` (paginação via
  `nextPageToken`). Cada documento contém estritamente:
  `id`, `namespace`, `tags`, `content` fiel sanitizado, `updated_at` (ms) e
  `deleted` (flag booleana de tombstone).
- **Vocabulário estritamente local**: códigos Base62 são um detalhe puramente
  local de indexação/busca em cada dispositivo — nunca sincronizados, nunca
  alocados globalmente e nunca recodificados entre dispositivos. Ao receber
  uma memória remota viva, a réplica guarda `content` como fonte da verdade e
  deriva `encoded` localmente com seu próprio vocabulário.
- **Tombstones e resolução de conflitos**: deletar uma memória localmente
  grava um tombstone (`deleted = 1`, `synced = 0`, conteúdo/encoded limpos)
  para que a deleção se propague.
  - *Viva vs. viva*: `updated_at` estritamente mais novo vence
    (`remote.updated_at > local.updated_at`).
  - *Tombstone vs. viva*: tombstone vence atualizações mais antigas **ou
    iguais** (`tombstone.updated_at >= live.updated_at`), garantindo que uma
    réplica desatualizada nunca ressuscite uma memória deletada.
  - *Revival*: apenas um save vivo **estritamente mais novo** do mesmo ID
    (`live.updated_at > tombstone.updated_at`) pode reviver uma memória em
    tombstone.
  - *Idempotência*: o pull ocorre antes do push (evitando que uma cópia local
    antiga sobrescreva um tombstone remoto), e reaplicar o mesmo delta não
    altera nada.
- **Cofre NUNCA é sincronizado**: `vault.db` permanece estritamente local em
  cada dispositivo (`--sync-vault` / `sync_vault` não existem mais). O campo
  `content` sincronizado carrega apenas placeholders `{{v:<id>}}`.
- **Mudança incompatível (breaking change) vs. protocolo anterior**: este
  redesenho substitui o protocolo experimental anterior de vocabulário
  canônico (`hemomnesis_vocab_words`, `hemomnesis_vocab_codes`,
  `hemomnesis_vault` e campos `encoded`/`vocab_epoch`). Dados antigos no
  Firestore não são compatíveis — limpe as coleções antigas e faça redeploy de
  [`firebase/firestore.rules`](firebase/firestore.rules) antes de
  sincronizar. Bancos SQLite `memory.db` locais migram automaticamente de
  forma idempotente (adicionando a coluna `deleted`).

## Configuração do sync (5 minutos, seu próprio Firebase)

O Hemomnesis é open source no modelo **BYO Firebase (Traga Seu Próprio
Firebase)**: **não existe nenhum servidor do projeto no meio** — o binário
conversa diretamente com o **seu próprio projeto Firebase**, então suas
memórias sincronizadas ficam exclusivamente na sua conta Firebase (enquanto
`vault.db` e o vocabulário Base62 local nunca saem da sua máquina).

- **Custo:** roda no **plano Spark gratuito** do Firebase (sem cartão de
  crédito para Authentication por E-mail/Senha e cota gratuita do Cloud
  Firestore).
- **Wizard nativo na CLI:** `hemomnesis sync setup` roda diretamente no binário
  Blood (usando `StdinLineReader` e `std.sys.Tty.prompt_no_echo` para leitura
  oculta de senha — sem precisar de script acompanhante).
- **Por que E-mail/Senha:** autenticação anônima perde permanentemente o acesso
  às memórias em `users/{uid}/hemomnesis_memories` se o `refresh_token` local
  sumir, e não permite conectar um segundo dispositivo ao mesmo `uid`. Com
  E-mail/Senha você obtém o mesmo `uid` em várias máquinas e recupera o acesso
  facilmente se apagar o `config.toml`, sem servidor de callback OAuth.

Rode o assistente guiado:

```sh
hemomnesis sync setup
```

O wizard exibe os links exatos do Console Firebase, explica onde clicar em cada
etapa e valida imediatamente os valores colados:

1. **Criar projeto Firebase (plano Spark grátis)** em
   `https://console.firebase.google.com/` e colar o **Project ID**.
2. **Ativar Authentication (E-mail/Senha)** em
   `https://console.firebase.google.com/project/<project-id>/authentication/providers`.
3. **Criar banco Cloud Firestore** (modo produção) em
   `https://console.firebase.google.com/project/<project-id>/firestore`.
4. **Registrar um App Web (`</>`)** em
   `https://console.firebase.google.com/project/<project-id>/settings/general`
   e colar a **Web API Key** (`AIza...`).
5. **Criar conta ou entrar** (`[c]` no primeiro dispositivo, `[s]` em novos
   dispositivos para compartilhar o mesmo `uid`) via Firebase Auth REST
   (`identitytoolkit.googleapis.com`). Se o e-mail já existir no modo criação,
   o setup faz login automaticamente.
6. **Publicar [`firebase/firestore.rules`](firebase/firestore.rules)**: se a
   CLI `firebase` estiver no `PATH`, o wizard oferece publicar as regras
   automaticamente; caso contrário, imprime as regras exatas e o link do
   Console (`.../firestore/rules`) para colar e publicar.

### Credencial durável e renovação automática

- O setup grava `project_id`, `api_key`, `uid` e o `refresh_token` durável em
  `$HEMOMNESIS_DIR/config.toml` com permissão estrita **`0600`** (leitura e
  escrita apenas para o dono).
- **Sua senha NUNCA é salva** e tokens/senhas nunca são logados.
- `hemomnesis sync` (e `memory_sync` no MCP) troca o `refresh_token` por um ID
  token novo via `securetoken.googleapis.com` automaticamente quando expirado
  ou em HTTP `401` (e persiste qualquer `refresh_token` rotacionado de volta em
  `config.toml` com `0600`). Você nunca mais precisa colar token de 1 hora.

### Verificar status da conexão

```sh
hemomnesis sync status
```

O `sync status` mostra `project_id`, `uid`, origem da configuração e modo de
autenticação (nunca imprime segredos), testa autenticação + leitura no
Firestore e aponta a causa provável em caso de erro:

- **HTTP `403`** → regras do Firestore (`firebase/firestore.rules`) ainda não publicadas (ou UID divergente)
- **HTTP `404`** → banco Cloud Firestore `(default)` ainda não criado (ou `project_id` incorreto)
- **Erros de auth (`CONFIGURATION_NOT_FOUND` / `OPERATION_NOT_ALLOWED` / `API_KEY_INVALID` / `INVALID_REFRESH_TOKEN`)** → provedor E-mail/Senha desativado, API key inválida ou refresh token revogado

## Configuração

O sync Firebase lê `$HEMOMNESIS_DIR/config.toml` (criado com permissão `0600`
por `hemomnesis sync setup`). Variáveis de ambiente têm precedência sobre o
arquivo (**`env > config.toml`**):

| Variável | Significado |
|---|---|
| `HEMOMNESIS_DIR` | Diretório de dados (padrão `~/.hemomnesis`; guarda `memory.db`, `vault.db`, `config.toml`) |
| `HEMOMNESIS_FIREBASE_PROJECT` | Override do projeto Firestore (só sync) |
| `HEMOMNESIS_FIREBASE_UID` | Override do ID do usuário Firebase (só sync) |
| `HEMOMNESIS_FIREBASE_API_KEY` | Override da Web API Key Firebase (só sync) |
| `HEMOMNESIS_FIREBASE_REFRESH_TOKEN` | Override do refresh token durável (renova ID tokens automaticamente) |
| `HEMOMNESIS_FIREBASE_TOKEN` | Override de ID token estático (opcional; tem precedência sobre refresh) |
| `HEMOMNESIS_FIREBASE_BASE_URL` | Endpoint Firestore alternativo (ex.: proxy TLS auditado) |
| `HEMOMNESIS_FIREBASE_AUTH_BASE_URL` | Endpoint Identity Toolkit alternativo (padrão `https://identitytoolkit.googleapis.com`) |
| `HEMOMNESIS_FIREBASE_TOKEN_BASE_URL` | Endpoint Secure Token alternativo (padrão `https://securetoken.googleapis.com`) |

Regras do Firestore isolando cada usuário em `users/{uid}/…` estão em
[`firebase/firestore.rules`](firebase/firestore.rules).

## Segurança

- O cofre é **isolamento, não criptografia**: `vault.db` é um SQLite local.
  Proteja com permissões de arquivo e nunca commite (o `.gitignore` já exclui
  `*.db`).
- Busca e decodificação sempre mostram segredos como `{{v:<id>}}`;
  `vault_reveal` é o único caminho de volta.
- Offline por padrão: nenhuma chamada de rede sem você configurar e invocar
  o sync. TLS/crypto da Blood não são auditados.

## Limitações

- Blood é pré-alfa; sintaxe e assinaturas podem mudar. Hemomnesis mira Blood
  0.0.27+.
- Sync Firebase implementado e compilando, mas não validado de ponta a ponta.
  Trate como experimental.
- Sem busca semântica/sinônimos, por desenho: exact + fuzzy nas suas palavras.
- O texto decodificado mostra a forma normalizada (minúsculas, sem acentos,
  sem stopwords) — o Hemomnesis guarda palavras-chave, não prosa.
- Um escritor por vez por diretório de dados (SQLite).

## Para agentes compilando do zero

Veja [AGENT_BUILD_GUIDE.md](AGENT_BUILD_GUIDE.md). Agentes que leem skills
podem usar [SKILL.md](SKILL.md) diretamente.

## Licença

[Unlicense](LICENSE) — domínio público. Copie, modifique, publique, venda,
embuta: sem restrições, sem atribuição obrigatória.
