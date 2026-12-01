# LivrUSP no Kubernetes

Os manifests usam cinco imagens ARM64 publicadas pelo workflow `Publish container
images`. O PostgreSQL é um `StatefulSet` separado, acessado pelo `ClusterIP`
`postgres-service:5432`; seus dados ficam no PVC `livrusp-postgres-data`. Ele não
é embutido na imagem do backend nem exposto por NodePort. O backend usa o Service
interno e aguarda o PostgreSQL aceitar conexões antes de aplicar as migrações.

O frontend fica no NodePort 30080 e encaminha `/api/*` ao backend. O PVC
`livrusp-books` contém os EPUBs, e `livrusp-models` guarda os modelos de IA.
Os três PVCs são distintos e persistem quando seus Pods são recriados.

## Antes de implantar

- Publique as cinco imagens ARM64 para o mesmo commit e aguarde o workflow
  terminar. `deploy.sh` usa a tag `sha-<commit>`; não há tag `latest`.
- O cluster deve ter nós ARM64 e uma StorageClass capaz de provisionar os três
  PVCs `ReadWriteOnce`. Ajuste os tamanhos e recursos do PostgreSQL, backend e
  recomendador ao servidor. O PostgreSQL tem uma única réplica; isso não é alta
  disponibilidade e não substitui backups.
- Configure proxy/Ingress HTTPS para o frontend e restrinja o NodePort conforme
  o firewall. O cookie de sessão exige HTTPS. Encaminhe todas as rotas, inclusive
  `/api/*`, ao Next.js.
- A imagem PostgreSQL inicia com um banco **vazio**. O banco local e os EPUBs
  não entram nas imagens publicadas: para copiá-los, exporte e restaure os dois
  arquivos conforme a seção abaixo. A restauração é para uma instalação nova,
  antes de iniciar o backend; nunca restaure sobre um banco ou PVC existente.

## Secrets

```sh
kubectl apply -f k8s/namespace.yaml
```

Crie `ghcr-secret` no namespace `meuapp` com uma credencial que possa ler os
cinco pacotes. O exemplo solicita o token sem exibi-lo:

```sh
read -r -p 'Usuário GitHub: ' GHCR_USER
read -r -s -p 'Token GHCR: ' GHCR_TOKEN; echo
kubectl -n meuapp create secret docker-registry ghcr-secret \
  --docker-server=ghcr.io --docker-username="$GHCR_USER" --docker-password="$GHCR_TOKEN"
unset GHCR_TOKEN
```

Crie `livrusp-postgres` com `POSTGRES_USER`, `POSTGRES_DB` e
`POSTGRES_PASSWORD`, e `livrusp-backend` com `JWT_SECRET_KEY`. Por exemplo, use
arquivos protegidos fora do repositório, sem quebra de linha final:

```sh
kubectl -n meuapp create secret generic livrusp-postgres \
  --from-file=POSTGRES_USER=/caminho/protegido/postgres-user \
  --from-file=POSTGRES_DB=/caminho/protegido/postgres-db \
  --from-file=POSTGRES_PASSWORD=/caminho/protegido/postgres-password
kubectl -n meuapp create secret generic livrusp-backend \
  --from-file=JWT_SECRET_KEY=/caminho/protegido/jwt-secret
```

Use senha própria e uma chave JWT privada de pelo menos 32 bytes. O backend
codifica os componentes da URL automaticamente. Guarde os valores e preserve a
chave JWT entre reinícios. Alterar a senha do Secret após a inicialização não
altera automaticamente a senha já gravada no PostgreSQL: uma rotação exige
alterar a senha no banco e no Secret de forma coordenada. O checkout de
demonstração está ativado: ele concede Premium sem cobrança real. Não há
provedor de pagamento integrado; defina `DEMO_BILLING` como `false` para
desativar esse checkout.

## Restaurar o catálogo local em um cluster novo

Na máquina que possui o banco local, execute com a aplicação sem alterações de
usuários durante a cópia:

```sh
./scripts/export-local-data.sh /caminho/privado/novo-backup-livrusp
```

Transfira `database.dump` e `books.tar.gz` ao computador de onde você usa
`kubectl`. O dump inclui contas, hashes de senha e outros dados pessoais: mantenha
os dois arquivos privados. Para preparar somente o banco e os PVCs, antes do
backend, informe o SHA completo da imagem publicada e execute:

```sh
export IMAGE_SHA=$(git rev-parse HEAD) # ou o SHA completo já publicado no GHCR
export BACKUP_DIR=/caminho/privado/novo-backup-livrusp
kubectl -n meuapp apply -f k8s/storage.yaml
sed "s|image: ghcr.io/diegofa2004/proj-lab-eng-soft-postgres$|image: ghcr.io/diegofa2004/proj-lab-eng-soft-postgres:sha-${IMAGE_SHA}|" \
  k8s/postgres.yaml | kubectl -n meuapp apply -f -
kubectl -n meuapp rollout status statefulset/postgres
```

Confirme que é um PostgreSQL novo e vazio. O comando abaixo verifica se o esquema
`plataforma` já existe: se retornar algo, **pare**, pois pode haver dados nesse
banco. Não execute o `pg_restore` sobre uma instalação existente.

```sh
kubectl -n meuapp exec postgres-0 -- sh -c \
  'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "\\dn plataforma"'
```

Quando não houver esquema, restaure o dump. O Pod do PostgreSQL deve estar
pronto e o comando deve terminar sem erro antes de continuar:

```sh
cat "$BACKUP_DIR/database.dump" | kubectl -n meuapp exec -i postgres-0 -- sh -c \
  'pg_restore --exit-on-error --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Para restaurar os EPUBs em um PVC de livros novo e vazio, use o Pod auxiliar,
que não faz parte da instalação normal. Faça isso antes de iniciar o backend,
pois um PVC `ReadWriteOnce` pode não ser montável simultaneamente em nós
independentes:

```sh
kubectl apply -f k8s/restore-books.yaml
kubectl -n meuapp wait --for=condition=Ready pod/livrusp-books-restore --timeout=180s
cat "$BACKUP_DIR/books.tar.gz" | kubectl -n meuapp exec -i livrusp-books-restore -- sh -c \
  'test -z "$(find /app/content -mindepth 1 -maxdepth 1 ! -name lost+found -print -quit)" || { echo "PVC de livros não está vazio" >&2; exit 1; }; tar -xzf - -C /app/content'
kubectl -n meuapp delete pod livrusp-books-restore
```

A remoção do Pod auxiliar não apaga o PVC. Só prossiga se a restauração tiver
terminado sem erro. O dump e os EPUBs devem ser cópias do mesmo ambiente.

## Implantar a aplicação

```sh
./k8s/deploy.sh "$IMAGE_SHA"
kubectl -n meuapp get pods,pvc,services
kubectl -n meuapp rollout status statefulset/postgres
kubectl -n meuapp rollout status deployment/backend
kubectl -n meuapp rollout status deployment/frontend
kubectl -n meuapp rollout status deployment/recommender
kubectl -n meuapp logs deployment/recommender -c model-downloader
```

Sem restauração prévia, o backend executará as migrações e criará as tabelas em
um banco vazio. O downloader obtém os modelos no primeiro início; se ele falhar,
verifique os logs e reinicie o deployment após corrigir o acesso à rede. A busca
semântica depende do recomendador pronto.

`deploy.sh` seleciona as cinco imagens do commit informado, sem modificar os
manifests versionados. Em um checkout Git, aceita `HEAD`, branches e outras
referências. Fora de um repositório, informe o SHA completo de 40 caracteres
das imagens já publicadas: `./k8s/deploy.sh <sha-completo>`. Copie a pasta
`k8s/` inteira para o servidor. O script não publica imagens, não cria Secrets
nem restaura dados. Mantenha backups regulares do PostgreSQL e dos EPUBs antes
de alterar o cluster. Estes manifests precisam ser validados no cluster de
destino.
