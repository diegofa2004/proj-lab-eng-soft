# LivrUSP no Kubernetes

Estes manifests usam as quatro imagens ARM64 publicadas pela workflow `Publish container images`. O frontend é exposto em NodePort 30080; backend e recomendador ficam internos ao cluster. O servidor Next.js chama o backend em `http://backend-service:8000`. O backend aplica as migrações Alembic ao iniciar.

## Antes de aplicar

- Publique as quatro imagens pela workflow e use `deploy.sh` para selecionar automaticamente a tag do commit. Não existe tag `latest` na workflow atual.
- O cluster precisa ter nós ARM64 e uma StorageClass padrão capaz de provisionar os dois volumes `ReadWriteOnce`. Ajuste os tamanhos e recursos às necessidades do servidor. Os valores são iniciais e não foram medidos em produção.
- Configure um proxy/Ingress HTTPS apontando para o frontend. O NodePort pode ficar acessível pela rede conforme o firewall do cluster; restrinja-o adequadamente. O cookie de login exige HTTPS. O proxy deve encaminhar todas as rotas, inclusive `/api/*`, para o frontend.
- Faça backup do banco antes da primeira implantação: o backend executa migrações na inicialização. Migre os EPUBs e capas locais existentes para o PVC `livrusp-books` em `/app/content`. O PVC `livrusp-models` mantém os modelos baixados. Não remova os PVCs sem antes salvar os dados.

## Secrets e implantação

Crie primeiro o namespace:

```sh
kubectl apply -f k8s/namespace.yaml
```

Crie `ghcr-secret` no namespace `meuapp`, usando uma credencial com acesso de leitura aos quatro pacotes privados no GHCR. Por exemplo, use um token classic com `read:packages`, seguindo as políticas da sua organização. O comando abaixo solicita o token sem exibi-lo; evite registrá-lo no histórico ou em arquivos versionados:

```sh
read -r -p 'Usuário GitHub: ' GHCR_USER
read -r -s -p 'Token GHCR: ' GHCR_TOKEN; echo
kubectl -n meuapp create secret docker-registry ghcr-secret \
  --docker-server=ghcr.io --docker-username="$GHCR_USER" --docker-password="$GHCR_TOKEN"
unset GHCR_TOKEN
```

Crie também o Secret `livrusp-backend` com as chaves `DATABASE_URL` e `JWT_SECRET_KEY`. Uma forma é usar arquivos locais temporários protegidos, criados fora do repositório e sem quebra de linha final:

```sh
kubectl -n meuapp create secret generic livrusp-backend \
  --from-file=DATABASE_URL=/caminho/protegido/database-url \
  --from-file=JWT_SECRET_KEY=/caminho/protegido/jwt-secret
```

Use uma URL PostgreSQL acessível pelo cluster e uma chave JWT privada de pelo menos 32 bytes, mantida estável entre reinícios. O pagamento de demonstração está desativado; não existe integração de cobrança real.

Aplique e acompanhe:

```sh
./k8s/deploy.sh
kubectl -n meuapp get pods,pvc,services
kubectl -n meuapp rollout status deployment/backend
kubectl -n meuapp rollout status deployment/frontend
kubectl -n meuapp rollout status deployment/recommender
kubectl -n meuapp logs deployment/recommender -c model-downloader
```

O downloader tenta obter os modelos ao iniciar e pode encerrar mesmo se o download falhar. Nesse caso, o recomendador permanece sem passar na readiness probe; consulte os logs e reinicie o deployment após resolver o acesso à rede. O backend e o frontend podem funcionar enquanto isso, mas a busca semântica fica indisponível. As imagens e os manifests ainda precisam ser testados no cluster de destino.

O script usa o commit `HEAD` local para selecionar as quatro imagens, sem alterar `kustomization.yaml`. Execute-o a partir de um checkout do mesmo commit que foi publicado pela workflow. Para implantar outro commit já publicado, informe seu SHA ou referência: `./k8s/deploy.sh <commit>`. O script não publica imagens nem verifica se elas já existem no GHCR; aguarde a conclusão bem-sucedida da workflow antes de implantá-las. Alterações locais não commitadas não fazem parte da imagem.
