# Robô de eventos das prefeituras (MA e PI)

Todo dia o robô lê as legendas dos últimos posts do Instagram oficial de cada prefeitura do
Maranhão (217) e do Piauí (224). Ele separa os posts que anunciam evento (show, festival,
aniversário da cidade, réveillon, carnaval, festejo, vaquejada, feira etc.) e gera uma planilha
`eventos.xlsx` com cidade, data do post, datas citadas, palavras-chave e link do post.

Ele usa a API oficial da Meta (Business Discovery): sem navegador, sem login em conta pessoal,
sem risco de bloqueio.

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `descobrir_perfis.py` | Roda **uma vez**. Acha o @ de cada prefeitura (pelo site oficial e pelos nomes mais comuns) e confirma na API. Gera `perfis.csv`. |
| `perfis_semente.csv` | 29 @ já confirmados das maiores cidades. |
| `coletar.py` | Roda **todo dia**. Lê os posts novos, filtra os eventos e gera `eventos.xlsx` / `eventos.csv`. |
| `dados.db` | Histórico de todos os posts lidos (criado sozinho). |
| `.github/workflows/coleta-diaria.yml` | Agendamento diário no GitHub (opcional). |

## 1. Preparar a conta na Meta (uma vez, cerca de 30 min)

1. **Instagram profissional.** No app do Instagram da empresa: Configurações → Tipo de conta →
   mudar para conta **profissional (Empresa)**.
2. **Página do Facebook.** Crie uma página (pode ser simples) e ligue o Instagram a ela:
   Página → Configurações → Contas vinculadas → Instagram.
3. **App de desenvolvedor.** Em <https://developers.facebook.com> → Meus apps → Criar app.
   Escolha o tipo **Empresa** e adicione o produto **Instagram** (configuração da
   *API com Login do Facebook*). Você é o administrador do app, então em geral não precisa
   enviar o app para revisão da Meta para ler dados públicos com a sua própria conta.
4. **Token.** Abra o *Graph API Explorer* (<https://developers.facebook.com/tools/explorer>).
   Selecione o app e clique em *Generate Access Token* com as permissões
   `instagram_basic`, `instagram_manage_insights`, `pages_show_list`, `pages_read_engagement`,
   `business_management` e `ads_read`. As duas últimas são exigidas quando a página foi
   recebida pelo Gerenciador de Negócios. Na janela de autorização, confira se todas ficaram
   ligadas.
5. **ID da conta do Instagram.** Ainda no Explorer, rode
   `me/accounts?fields=name,instagram_business_account`. O número em
   `instagram_business_account.id` é o seu **IG_USER_ID**.
6. **Token de 60 dias.** Cole o token no *Access Token Debugger*
   (<https://developers.facebook.com/tools/debug/accesstoken>) e clique em
   **Extend Access Token**. Esse token longo é o seu **IG_TOKEN**.
   Ele vale cerca de 60 dias: deixe um lembrete para gerar outro. Quando vencer, o robô avisa
   ("Token expirado") e para sem perder nada.

Para testar, abra no navegador o endereço abaixo, trocando os dois valores:

```
https://graph.facebook.com/v27.0/IG_USER_ID?fields=business_discovery.username(prefeituradeteresina){followers_count,media.limit(2){caption,timestamp}}&access_token=IG_TOKEN
```

Se aparecerem as legendas da Prefeitura de Teresina, está tudo certo.

## 2a. Rodar no GitHub, sozinho todo dia (recomendado)

1. Crie um repositório no GitHub e suba todos estes arquivos, inclusive a pasta `.github`.
2. Em *Settings → Secrets and variables → Actions*, crie os segredos `IG_USER_ID` e
   `IG_TOKEN` (e, se quiser a leitura por IA, `ANTHROPIC_API_KEY`).
3. Em *Actions → Coleta diária de eventos → Run workflow*, escolha **descobrir_perfis** e rode
   uma vez. Pode levar algumas horas; se parar no meio, rode de novo e ele continua.
4. Se muitas prefeituras ficarem como `nao_encontrado` ou `parado`, rode **revisar_perfis**: ele tenta
   só essas de novo, com cerca de 40 variações de nome cada (ex.: `prefamarantemaranhao`, `prefdeamapadoma`).
5. Pronto: a partir daí ele roda **todo dia às 6h17** e atualiza `eventos.xlsx` no
   repositório. Para baixar, clique no arquivo e depois em *Download*.

Sobre o custo: em repositório **público**, o GitHub Actions é gratuito sem limite. Em
repositório **privado**, o plano gratuito tem uma cota de minutos por mês. Uma coleta diária
das 441 prefeituras leva perto de 30 minutos, o que pode encostar nessa cota. Se for o caso,
deixe o repositório público (os segredos continuam protegidos) ou rode a cada 2 dias.

## 2b. Rodar no próprio computador

```bash
pip install -r requirements.txt
export IG_USER_ID=...  IG_TOKEN=...      # no Windows: set IG_USER_ID=...
python descobrir_perfis.py               # uma vez
python coletar.py                        # todo dia (agende no cron ou no Agendador de Tarefas)
```

## Ajustes

Todos são variáveis de ambiente, sem precisar mexer no código.

| Variável | Padrão | O que faz |
|---|---|---|
| `DIAS_JANELA` | 30 | Posts publicados há até X dias entram na planilha |
| `POSTS_POR_PERFIL` | 12 | Quantos posts recentes ler de cada prefeitura |
| `NOTA_MINIMA` | 4 | Quanto maior, mais rigoroso o filtro (menos posts, menos falsos positivos) |
| `INTERVALO_SEGUNDOS` | 8 (4 no GitHub) | Pausa entre consultas à API; o robô também desacelera sozinho se a Meta avisar que está perto do limite |
| `ANTHROPIC_API_KEY` | vazio | Se preenchida, uma IA lê só os posts que passaram no filtro. Ela descarta coberturas de eventos que já passaram e preenche nome, datas, local, tipo e atrações |

## Corrigir ou acrescentar perfis

- **@ errado ou faltando de uma prefeitura:** edite `perfis.csv`. Coloque o @ (sem o "@") na coluna
  `instagram` e escreva `manual` na coluna `status`. Linhas `manual` nunca são alteradas pelo robô.
- **Perfis a mais** (secretaria de cultura, fundação, festival da cidade): acrescente uma linha em
  `perfis_extras.csv` com `uf,municipio,instagram`. Não use o `perfis.csv` para isso, porque a descoberta
  o regrava com uma linha por município.

## Limitações

- **Contas pessoais:** só funcionam perfis **profissionais** (Empresa ou Criador). A maioria das
  prefeituras usa esse tipo de conta; as que não usam aparecem como `nao_encontrado` em
  `perfis.csv`.
- **Só legenda:** se a prefeitura colocar o evento apenas na arte, sem texto na legenda, ele não
  é pego.
- **Troca de @:** quando a gestão muda, muitas vezes a prefeitura cria um @ novo. Se um perfil
  parar de responder, o robô avisa no log. Corrija o @ em `perfis.csv` com status `manual`.
- **Revisão manual:** vale conferir os itens `nao_encontrado` e `parado` em `perfis.csv` depois
  da primeira descoberta.
