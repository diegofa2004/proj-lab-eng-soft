# Imagens de produção no GHCR

O workflow **Publish container images** compila cinco imagens ARM64 e as publica
no GHCR. O PostgreSQL usa sua própria imagem e serviço, separados do backend.
O build não acessa o banco local nem o servidor antigo e não incorpora conteúdo,
contas, senhas ou credenciais do banco às imagens.

## Publicar as imagens

Execute manualmente o workflow no GitHub Actions na branch ou commit desejado.
Para `OWNER/REPO` em minúsculas e o SHA completo selecionado, ele publica:

```text
ghcr.io/owner/repo-postgres:sha-SHA
ghcr.io/owner/repo-backend:sha-SHA
ghcr.io/owner/repo-frontend:sha-SHA
ghcr.io/owner/repo-recommender:sha-SHA
ghcr.io/owner/repo-model-downloader:sha-SHA
```

A publicação exige permissão `packages: write`. Verifique a visibilidade e as
permissões dos cinco pacotes no GHCR. A publicação não faz deploy automático.
O frontend executa Next.js no servidor; ele não é um site estático.

## Exportar os dados locais

As imagens não contêm os 299 livros, capas, embeddings ou contas da instalação
local. Para levá-los ao servidor, com a stack `dev-up-local` funcionando e sem
usuários alterando dados durante a cópia, execute na máquina de origem:

```sh
./scripts/export-local-data.sh /caminho/privado/novo-backup-livrusp
```

O diretório indicado não pode existir previamente. O script cria
`database.dump` e `books.tar.gz`, com permissões restritas. O primeiro contém
**todos** os dados do banco local, inclusive contas, hashes de senha, notas e
outras informações pessoais; o segundo contém os EPUBs locais. Trate ambos como
arquivos privados, transfira-os ao servidor por um canal seguro e não os adicione
ao Git nem à imagem. O modelo de IA não está nesses arquivos e é baixado na
primeira inicialização pelo serviço `model-downloader`.

## Configurar o servidor

Instale Docker e o plugin Docker Compose e autentique o servidor no GHCR com uma
credencial que possa ler os cinco pacotes. Por exemplo:

```sh
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin
```

Copie `infra/docker-compose.prod.yml` ao servidor. Defina as variáveis abaixo
em um ambiente protegido, substituindo os exemplos. `POSTGRES_PASSWORD` e
`JWT_SECRET_KEY` devem ser segredos privados; mantenha a mesma chave JWT entre
reinícios. `DEMO_BILLING=false` desabilita o checkout simulado; não há pagamento
real integrado.

```sh
export IMAGE_PREFIX=ghcr.io/owner/repo
export IMAGE_TAG=sha-SHA
export POSTGRES_USER=livrusp
export POSTGRES_DB=livrusp
export POSTGRES_PASSWORD='substitua-por-uma-senha-privada'
export JWT_SECRET_KEY='substitua-por-uma-chave-privada-com-pelo-menos-32-bytes'
export DEMO_BILLING=false
unset DATABASE_URL

docker compose -f infra/docker-compose.prod.yml pull
```

Por padrão, o backend monta sua URL na inicialização e se conecta ao serviço
`db` na rede interna. A senha é codificada para uso na URL. O PostgreSQL não
abre porta no host; seu volume `postgres-data` é persistente e separado do
volume `books`. Para uma instalação que ainda use um PostgreSQL externo,
`DATABASE_URL` pode ser definido explicitamente; ele tem precedência. Nesse
caso, a conexão antiga continua suportada, embora o serviço local `db` também
seja iniciado por esse Compose.

## Restaurar a cópia local em uma instalação nova

Transfira os arquivos exportados e faça os passos abaixo **antes de iniciar o
backend**. A restauração se destina a um banco e volume de livros novos e
vazios. Não use este procedimento sobre dados existentes: preserve-os e planeje
uma migração separada. Defina `BACKUP_DIR` para o diretório recebido:

```sh
export BACKUP_DIR=/caminho/privado/novo-backup-livrusp
docker compose -f infra/docker-compose.prod.yml up -d db
until docker compose -f infra/docker-compose.prod.yml exec -T db \
  pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" >/dev/null; do sleep 2; done

# Interrompa se o banco já possuir o esquema do LivrUSP.
if [ "$(docker compose -f infra/docker-compose.prod.yml exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc \
  "SELECT count(*) FROM pg_namespace WHERE nspname='plataforma'")" != 0 ]; then
  echo 'O banco não está vazio; restauração cancelada.' >&2
else
  cat "$BACKUP_DIR/database.dump" | docker compose -f infra/docker-compose.prod.yml exec -T db \
    pg_restore --exit-on-error --no-owner --no-privileges \
    -U "$POSTGRES_USER" -d "$POSTGRES_DB"
fi
```

Só prossiga após a restauração do banco terminar sem erro. Restaure os livros
em um volume vazio e inicie os serviços:

```sh
cat "$BACKUP_DIR/books.tar.gz" | docker compose -f infra/docker-compose.prod.yml run --rm -T --no-deps \
  --entrypoint sh backend -c \
  'test -z "$(find /app/content -mindepth 1 -maxdepth 1 ! -name lost+found -print -quit)" || { echo "Volume de livros não está vazio" >&2; exit 1; }; tar -xzf - -C /app/content'

docker compose -f infra/docker-compose.prod.yml up -d
docker compose -f infra/docker-compose.prod.yml logs -f
```

O backend aplica as migrações pendentes ao iniciar. Em uma instalação sem
restauração ele cria um banco vazio; os dados não aparecem apenas por baixar as
imagens. Os volumes `postgres-data`, `books` e `recommender-models` devem ser
incluídos na estratégia de backup do servidor. `docker compose down -v` remove
os volumes nomeados deste Compose e seus dados.

O frontend é exposto apenas em `127.0.0.1:3000`. Configure um proxy HTTPS para
essa porta, encaminhando todas as rotas, inclusive `/api/*`, ao Next.js. O cookie
de sessão de produção exige HTTPS. O proxy e os certificados dependem do domínio
e da infraestrutura e não são configurados por esse Compose.

Para um cluster Kubernetes, use os manifests e o procedimento de restauração
em [k8s/README.md](../k8s/README.md), em vez do Compose de produção.
