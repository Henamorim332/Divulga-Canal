# divulga-canal 📢

Bot Telegram para encaminhamento automático de posts de um canal repositório para um canal de destino, em horários fixos, com fila circular persistente.

---

## Como funciona

O bot monitora um **canal repositório** (privado) onde o admin posta as divulgações. A cada horário programado, ele encaminha automaticamente o próximo post da fila para o **canal de destino** (também privado).

A fila é circular: ao chegar no último post, volta ao primeiro e notifica o admin.

### Horários de envio (fuso: America/Sao_Paulo)

`06:00 · 10:00 · 12:00 · 15:00 · 18:00 · 21:00 · 23:00 · 00:30`

---

## Pré-requisitos

1. **Criar o bot** no [@BotFather](https://t.me/BotFather) → anote o `BOT_TOKEN`
2. **Adicionar o bot como administrador** nos dois canais privados (com permissão de postar mensagens)
3. **Obter os IDs dos canais**: encaminhe uma mensagem de cada canal para [@userinfobot](https://t.me/userinfobot) ou use a API do Telegram
4. **Obter seu ADMIN_ID**: envie qualquer mensagem para [@userinfobot](https://t.me/userinfobot)

---

## Deploy no Railway

### 1. Clonar o repositório

Usando o GitHub Desktop:
- `File → Clone repository` → selecione `divulga-canal`

### 2. Conectar ao Railway

1. Acesse [railway.app](https://railway.app) e faça login
2. Clique em **New Project → Deploy from GitHub repo**
3. Selecione o repositório `divulga-canal`
4. O Railway detecta o `Procfile` e configura como **worker** automaticamente

### 3. Criar o Volume persistente

1. No painel do projeto, clique em **+ Add** → **Volume**
2. Defina o **Mount Path** como `/data`
3. Isso garante que o banco de dados `queue.db` sobreviva a restarts e redeploys

### 4. Adicionar variáveis de ambiente

No painel do Railway, vá em **Variables** e adicione:

| Variável | Descrição | Exemplo |
|---|---|---|
| `BOT_TOKEN` | Token do bot gerado pelo @BotFather | `7123456789:AAF...` |
| `SOURCE_CHANNEL_ID` | ID do canal repositório | `-1001234567890` |
| `TARGET_CHANNEL_ID` | ID do canal de destino | `-1009876543210` |
| `ADMIN_ID` | Seu ID numérico do Telegram | `123456789` |

### 5. Deploy

Clique em **Deploy** — o Railway instala as dependências e inicia o bot automaticamente.

---

## Como usar

### Alimentar a fila

Basta postar qualquer mensagem (foto, vídeo, texto, documento, etc.) no **canal repositório**. O bot detecta automaticamente e adiciona ao final da fila.

### Comandos disponíveis (apenas o admin)

Envie no chat privado com o bot:

| Comando | Descrição |
|---|---|
| `/status` | Exibe estado atual, total de posts e próximo horário |
| `/pausar` | Pausa todos os envios agendados |
| `/retomar` | Retoma os envios |

---

## Comportamento da fila

- **Nova mensagem** no canal repositório → adicionada no final da fila
- **Mensagem deletada** → marcada como inativa; se for a próxima na fila, o bot avança para a seguinte no próximo ciclo agendado
- **Fim da fila** → reinicia do post #1 e notifica o admin via DM
- **Fila vazia** → bot aguarda sem fazer nada nos horários agendados
- **Bot pausado** → todos os envios são ignorados até `/retomar`

---

## Estrutura do projeto

```
divulga-canal/
├── bot.py          # Inicialização e configuração do bot
├── database.py     # Banco SQLite — fila e estado
├── scheduler.py    # Agendamento dos envios (APScheduler)
├── handlers.py     # Comandos admin e eventos de canal
├── requirements.txt
├── Procfile
├── railway.toml
└── .gitignore
```

---

## Banco de dados

Arquivo: `/data/queue.db` (Railway Volume)

**Tabela `queue`**
| Coluna | Tipo | Descrição |
|---|---|---|
| `position` | INTEGER PK | Ordem de inserção |
| `message_id` | INTEGER | ID da mensagem no canal repositório |
| `active` | BOOLEAN | `false` se deletada |

**Tabela `state`**
| Coluna | Tipo | Descrição |
|---|---|---|
| `current_index` | INTEGER | Índice atual na fila ativa |
| `paused` | BOOLEAN | Se o bot está pausado |
