# Imagens de produção no GHCR

O LivrUSP usa FastAPI e Next.js com renderização no servidor. A imagem do frontend executa o servidor Next.js; não é uma aplicação estática para servir diretamente pelo NGINX. As requisições do navegador usam rotas relativas `/api/*` do Next.js, que encaminham as chamadas ao backend pela rede interna usando `BACKEND_URL`.

## Publicar

Execute manualmente a workflow **Publish container images** no GitHub Actions, escolhendo a branch ou commit desejado. Ela publica imagens ARM64 no GHCR com os nomes abaixo, onde `OWNER/REPO` é o nome do repositório em minúsculas e `SHA` é o SHA completo do commit selecionado:

```text
ghcr.io/owner/repo-backend:sha-SHA
ghcr.io/owner/repo-frontend:sha-SHA
ghcr.io/owner/repo-recommender:sha-SHA
ghcr.io/owner/repo-model-downloader:sha-SHA
```

A workflow precisa de permissão `packages: write`. Confira a visibilidade e as permissões de acesso de **cada pacote** no GitHub: novos pacotes podem ser privados, mas não presuma que um pacote existente tenha essa visibilidade. Para AMD64, altere `platforms` na workflow para `linux/amd64` e publique novamente. A publicação não faz deploy no servidor.

## Servidor

Instale Docker e o plugin Docker Compose. Autentique o servidor no GHCR com uma credencial com acesso de leitura aos quatro pacotes privados (por exemplo, um token classic com `read:packages` e acesso aos pacotes):

```sh
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin
```

Não coloque o token em arquivos versionados. Disponibilize `infra/docker-compose.prod.yml` no servidor e configure as variáveis abaixo no ambiente, com valores próprios e protegidos. `DATABASE_URL` deve apontar para o PostgreSQL de produção; codifique caracteres especiais da senha como URL. Gere uma chave JWT privada de pelo menos 32 bytes e mantenha a mesma chave entre reinícios. `DEMO_BILLING=false` desabilita o checkout simulado; não há integração de pagamento real.

```sh
export IMAGE_PREFIX=ghcr.io/owner/repo
export IMAGE_TAG=sha-SHA
export DATABASE_URL='postgresql+psycopg2://usuario:senha@host:5432/banco'
export JWT_SECRET_KEY='substitua-por-um-segredo-privado-longo'
export DEMO_BILLING=false

docker compose -f infra/docker-compose.prod.yml pull
docker compose -f infra/docker-compose.prod.yml up -d
docker compose -f infra/docker-compose.prod.yml logs -f
```

O backend executa `alembic upgrade head` ao iniciar: faça backup e confira as migrações antes de apontá-lo para um banco existente. O volume `books` guarda os EPUBs; migre o conteúdo existente para esse volume antes de trocar de servidor. Capas armazenadas no banco continuam no banco. Preserve também o volume `recommender-models`, que guarda os modelos baixados no primeiro início. Se o download falhar, consulte os logs de `model-downloader` e recrie esse serviço; a busca semântica depende dos modelos. O banco precisa estar acessível ao container.

O Compose expõe o frontend apenas em `127.0.0.1:3000`. Configure no servidor um proxy HTTPS para essa porta, encaminhando o host e os cabeçalhos de proxy. O cookie de sessão de produção exige HTTPS. O NGINX, se usado, deve encaminhar todas as rotas ao Next.js, inclusive `/api/*`, e não diretamente ao FastAPI. O proxy e os certificados dependem do domínio e da infraestrutura do servidor e não são configurados por este Compose.
