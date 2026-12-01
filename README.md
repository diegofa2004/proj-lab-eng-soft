# LivrUSP

O LivrUSP é uma plataforma para ler e publicar livros. Siga os passos abaixo para abrir o projeto no seu computador.

**Antes de começar:** peça à equipe a **senha do banco de dados** e, para apresentar o painel administrativo, uma **conta de administrador**. Você também precisa de acesso ao repositório e à internet.

## 1. Prepare o computador

Escolha as instruções para seu sistema. Depois, continue em [Baixar e iniciar o projeto](#2-baixar-e-iniciar-o-projeto).

### Windows

1. Abra o **PowerShell como administrador** pelo menu Iniciar. Confirme que o gerenciador de pacotes do Windows está disponível:

   ```powershell
   winget --version
   ```

   Se o comando não existir, instale ou atualize o [App Installer](https://learn.microsoft.com/windows/package-manager/winget/) pela Microsoft Store.

2. Instale o Git e o Docker Desktop:

   ```powershell
   winget install --id Git.Git -e --source winget
   winget install --id Docker.DockerDesktop -e --source winget --interactive
   ```

   Aceite as solicitações de instalação e siga as telas. Na configuração do Docker, escolha **Hyper-V** ou **Docker VMM** se quiser executar sem WSL e se a opção estiver disponível. O instalador pode usar WSL 2 como padrão; a disponibilidade depende da versão do Windows e do computador. Consulte os [requisitos do Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) se necessário.

3. Reinicie o Windows se solicitado. Abra o **Docker Desktop**, conclua sua configuração e aguarde ele iniciar com **Linux containers**.
4. Feche e abra novamente o **PowerShell** pelo menu Iniciar para reconhecer os programas instalados. Os próximos comandos do Windows são executados nessa janela. Não é necessário instalar Python ou Ubuntu para usar o script Windows.

### Linux (Ubuntu)

Se você já tem Docker e Docker Compose funcionando, pule para [Conferir a instalação](#conferir-a-instalação).

1. Abra o **Terminal** e instale Git, Python e as ferramentas necessárias:

   ```bash
   sudo apt update
   sudo apt install -y git python3 ca-certificates curl
   ```

   Se pedir a senha do computador, digite-a e pressione Enter. Ela não aparece enquanto você digita.

2. Adicione o repositório oficial do Docker. Copie e cole o bloco inteiro no terminal:

   ```bash
   sudo install -m 0755 -d /etc/apt/keyrings
   sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
   sudo chmod a+r /etc/apt/keyrings/docker.asc
   sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
   Types: deb
   URIs: https://download.docker.com/linux/ubuntu
   Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
   Components: stable
   Architectures: $(dpkg --print-architecture)
   Signed-By: /etc/apt/keyrings/docker.asc
   EOF
   ```

3. Instale e inicie o Docker:

   ```bash
   sudo apt update
   sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
   sudo systemctl enable --now docker
   ```

4. Permita que seu usuário execute os comandos Docker:

   ```bash
   sudo usermod -aG docker "$USER"
   ```

   **Saia da sessão do Ubuntu e entre novamente**, depois abra outro terminal. Essa permissão dá ao usuário privilégios equivalentes aos de administrador no computador. Se a instalação apresentar conflito com pacotes Docker antigos, consulte as [instruções oficiais](https://docs.docker.com/engine/install/ubuntu/).

### Conferir a instalação

No PowerShell (Windows) ou no terminal (Linux), execute:

```text
git --version
docker compose version
docker info
```

Os dois primeiros comandos devem mostrar versões, incluindo Docker Compose 2.20 ou superior. Se `docker info` mostrar erro, confira se o Docker está aberto. No Linux, confirme também `python3 --version`.

O Docker prepara o Node.js, o Python do backend e as bibliotecas da aplicação. Você não precisa instalá-los separadamente.

## 2. Baixar e iniciar o projeto

1. No PowerShell (Windows) ou terminal (Linux), execute:

   ```bash
   git clone https://github.com/diegofa2004/proj-lab-eng-soft.git
   cd proj-lab-eng-soft
   ```

   Se o GitHub pedir autenticação, use uma conta com acesso ao repositório. Se você já baixou o projeto, não precisa clonar novamente: use `cd` para entrar na pasta `proj-lab-eng-soft`.

2. Inicie a aplicação com o comando do seu sistema:

   **Windows (PowerShell):**

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\prd-up.ps1
   ```

   **Linux:**

   ```bash
   ./scripts/prd-up.sh -d
   ```

3. Quando aparecer `Database password:`, digite ou cole a **senha do banco fornecida pela equipe** e pressione Enter. **A senha aparece no terminal**: evite compartilhar a tela nesse momento. Ela não é salva em arquivo pelo script, mas a conexão fica no ambiente do container Docker.
4. Aguarde o comando terminar. Na primeira vez, ele baixa e constrói as imagens e os modelos de recomendação; isso pode demorar alguns minutos.
5. Abra **[http://localhost:3000](http://localhost:3000)** no navegador. A documentação da API está em [http://localhost:8000/docs](http://localhost:8000/docs).

O programa usa o banco compartilhado da equipe em `64.181.185.118:30432`. Ao iniciar, o backend aplica as migrações pendentes nesse banco. As alterações feitas no site também ficam no banco compartilhado.

## 3. Apresentar as funcionalidades

1. Na página inicial, navegue por **Catalog**, **Popular** e **Top Rated**.
2. Clique em **Sign in** e entre com a conta fornecida pela equipe. Para criar uma conta, use **Sign up**.
3. Explore **For You**, **Library**, **Favorites** e **Friends**. Abra um livro disponível para mostrar o leitor, o progresso, as notas e as avaliações.
4. Use **Write** e **Publish** para mostrar a escrita e a publicação. A publicação depende da permissão da conta e dos requisitos da obra.
5. Pela página de assinatura no perfil, apresente o Premium e, depois, **Discover**. O pagamento é **simulado, sem cobrança real**; o checkout precisa estar habilitado e as recomendações dependem dos modelos. A conta deve ter 18 anos ou mais.
6. Para mostrar a administração, entre com a conta de administrador e abra **[http://localhost:3000/admin](http://localhost:3000/admin)**. Mostre as páginas **Overview**, **Users**, **Books**, **Genres**, **Comments**, **Activity** e **Insights**.

A conta administradora precisa ter pelo menos 18 anos. Cadastros, avaliações, assinaturas e ações administrativas alteram o banco compartilhado. Os arquivos EPUB ficam no computador: livros do servidor podem não abrir em uma instalação nova sem copiar seus arquivos.

## 4. Parar ou iniciar novamente

Para parar a aplicação, no terminal aberto na pasta do projeto:

```bash
docker compose -f infra/docker-compose.prd-local.yml down
```

Para iniciar novamente, execute o comando de inicialização do seu sistema mostrado acima e informe a senha do banco. O comando também reconstrói as imagens para incluir mudanças no código.

## Se algo der errado

- **A senha do banco foi recusada:** confirme-a com a equipe e execute o comando de inicialização novamente.
- **Erro de conexão com o banco:** confira a internet e peça à equipe para verificar se o computador consegue acessar `64.181.185.118` na porta `30432`.
- **Porta 3000 ou 8000 ocupada:** feche o outro programa ou container que usa a porta e inicie novamente.
- **Não consigo entrar em `/admin`:** confirme se a conta tem permissão de administrador e idade cadastrada de pelo menos 18 anos.
- **Premium mostra `Payment provider not configured`:** o checkout simulado está desativado no backend; não há pagamento real integrado.
- **A aplicação não inicia ou as recomendações não carregam:** execute o comando abaixo e encaminhe a mensagem à equipe, sem compartilhar senhas:

  ```bash
  docker compose -f infra/docker-compose.prd-local.yml logs --tail 100
  ```
