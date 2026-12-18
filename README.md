# Jarbas 0.7

Abra **Jarbas Conversa.bat** para iniciar com a conversa ativa. O botão **Organizador e contas** abre os controles manuais. Use uma única instância.

Na tela principal, a onda circular fica compacta em repouso e se expande com o volume e as frequências da voz do Jarbas, inclusive o vocoder. No painel **Microfone**, um círculo violeta pulsa ao detectar fala. A barra de nível continua mostrando a intensidade da entrada, incluindo ruídos.

Escreva na caixa de mensagem e pressione **Enter** para enviar ou **Shift+Enter** para quebrar a linha. As últimas 25 interações ficam na conversa. Abra **Histórico** para ler a sessão completa. Em **Estúdio de voz**, **Ouvir frase** e **Salvar WAV** usam o rascunho, a última resposta ou uma frase de exemplo, nessa ordem.

## Comandos do Jarbas

Abra **Comandos** ou pressione **F1**. Use **Esc** para interromper e **Ctrl+M** na janela principal para pausar ou reativar a entrada. Os comandos diretos escritos são tratados localmente. Por voz o Gemini transcreve o pedido e o aplicativo reconhece a frase completa.

- **Modo conversa** ou **Contínua** mantém a escuta entre respostas sem exigir o nome, inclusive na bandeja. A fala detectada no ambiente pode ir ao Gemini. A reprodução e os alarmes ainda suspendem a captura. Use **Conversa curta** para voltar à janela de 15 segundos.
- **Modo espera** ou **Desligar microfone** aguarda a palavra Jarbas localmente. **Modo privacidade** interrompe a captura totalmente. Para reativar, use o botão da janela ou o menu da bandeja.
- **Pare de escutar**, **desligue** e **pode parar de me ouvir, por favor?** também pausam totalmente a entrada. Para manter a ativação pelo nome, diga **só me ouça quando eu chamar** ou **modo espera**. Os pedidos mais livres usam interpretação do Gemini na mesma consulta da conversa.
- **Fique em segundo plano** oculta a janela e preserva o modo. **Apareça** restaura a janela. **Fechar o programa** encerra apenas o Jarbas e pede confirmação se houver alarmes pendentes.
- **Voz clássica**, **Voz Neon**, **Repita**, **Abrir alarmes**, **Abrir histórico** e **Abrir integrações** controlam a interface. **Iniciar Pomodoro** agenda um aviso para daqui a 25 minutos.

## Alarmes, tarefas e memórias

- Em **Alarmes**, informe título e data no formato DD/MM/AAAA HH:MM. Escolha uma vez, diário, dias úteis ou semanal. Dias úteis considera segunda a sexta, inclusive feriados. O horário segue o Windows. Os botões de 5 e 25 minutos criam timers avulsos.
- Deixe o Jarbas aberto e o PC acordado. **Bandeja** oculta a janela sem encerrar o programa ou mudar a escuta. Use o ícone para voltar ou sair. Fechar a janela principal encerra o assistente. Ao reabrir, os alarmes vencidos aparecem um por vez. Adiar soma cinco minutos sem alterar o horário base da série. A reprodução usa o som de aviso do Windows. Confira volume e esquema de sons antes de depender dele.
- Em **Memórias**, guarde notas, tarefas, preferências, objetivos, projetos, hábitos ou pessoas. Ao excluir um registro, a conversa original continua no Histórico. Até 20 registros recentes, excluindo notas, são incluídos no contexto enviado ao Gemini. Para dados que devem permanecer locais, use o painel de notas e evite pedir o conteúdo pela conversa.
- Em **Rotinas**, ligue as sugestões se quiser um resumo local, acompanhamento de projetos e pausas. São avisos visuais. Padrão de 8h às 23h, no máximo cinco por dia, com intervalo mínimo de 45 minutos. O Jarbas respeita o estado de notificações informado pelo Windows. Em reuniões, selecione **trabalho**. A detecção automática de reuniões não é garantida. **Silêncio** também silencia a leitura de respostas. Os dois modos preservam alarmes e não desligam o microfone. Use **Pausar escuta** para isso.

## Conectar serviços

Em **Organizador e contas → Contas e tarefas**, conecte cada serviço separadamente. Nenhuma conta do ChatGPT é transferida ao Jarbas. As credenciais são protegidas pela DPAPI do usuário do Windows. **Desconectar** remove o acesso salvo no aplicativo. Para revogá-lo no provedor, use as configurações de segurança da conta.

### ClickUp

1. Confira se a empresa permite a integração. Obtenha um [token pessoal do ClickUp](https://developer.clickup.com/docs/authentication). Ele tem os privilégios do seu usuário. Nunca o cole na conversa, em um comando de voz ou no código.
2. Clique em **Conectar ClickUp**, cole o token no campo protegido e escolha o número do Workspace. Para consulta, deixe o ID da lista vazio. Para criar tarefas, informe o ID numérico da lista de destino. É possível reconectar depois.
3. Use **Minhas tarefas** para ver até 15 tarefas abertas atribuídas a você, incluindo subtarefas. **Prazos do dia** filtra pela data selecionada. Em **Criar tarefa com prazo**, confira a lista, a data e o título antes de confirmar. A tarefa será atribuída a você. Na conversa também é possível criar sem prazo. A empresa pode exigir campos adicionais.

Na conversa, **Minhas tarefas** lê as primeiras três tarefas abertas. **Quais são minhas tarefas programadas para amanhã?** considera tanto a data de início quanto a de vencimento. Sem data, **tarefas programadas** considera hoje em diante. Diga **leia todas** para ouvir a lista completa ou **mostre todas** para abrir o painel. **E amanhã?** mantém o tipo de consulta e troca a data.

### Corte de cabelo no Loreto Barber Club

Execute **instalar.ps1** para instalar o Playwright no ambiente do Jarbas. A integração usa o Edge ou o Chrome instalado no Windows. Em **Organizador e contas → Contas e tarefas → Barbearia**, informe o nome e o celular com DDD. Os dados ficam protegidos pelo Windows no banco local e podem ser removidos em **Desconectar**. Evite ditar o celular na conversa.

1. Diga **Jarbas, quero marcar um corte de cabelo no sábado**. Ele consulta o [Loreto Barber Club](https://agendeonline.salonsoft.com.br/loretobarberclub) e lê os horários disponíveis. Você também pode pedir diretamente **Marque um corte de cabelo amanhã às 15h30**.
2. Escolha um horário, por exemplo **às quinze e meia**. Confira a data, o profissional, o intervalo e o preço informado pela barbearia.
3. Diga **confirmo** para reservar ou **não** para desistir. A proposta expira em 150 segundos. Só depois da confirmação o Jarbas confere novamente a oferta e preenche os dados no site. Se não conseguir verificar o resultado, consulte **Meus agendamentos** no site antes de repetir.

O serviço é **Corte de cabelo** simples. A reserva não cria uma cópia no Google Agenda. Para remarcar, cancelar ou escolher outro serviço, use o site da barbearia.

### Gmail e Google Agenda

1. Crie ou selecione um projeto no [Google Cloud](https://console.cloud.google.com/). Ative as APIs do Gmail e do Google Calendar que pretende usar. Configure o consentimento OAuth e inclua sua conta como usuário de teste se necessário.
2. Crie um cliente OAuth do tipo **Aplicativo para computador** seguindo o [guia do Google](https://developers.google.com/workspace/gmail/api/quickstart/python). Baixe o JSON e guarde fora do repositório.
3. Escolha **Conectar Gmail** ou **Conectar Agenda**, selecione o JSON e conclua a autorização no navegador. Repita para a segunda integração. O administrador do Workspace pode limitar permissões.
4. Gmail usa gmail.readonly. A tela mostra remetente e assunto de até cinco mensagens, sem marcar como lidas. Em branco, a busca lista não lidas da caixa de entrada. Exemplo de filtro: from:cliente@example.com newer_than:7d. Não há envio de mensagens.
5. Agenda usa calendar.events.owned e acessa o calendário principal. **Ver dia** consulta até 30 eventos. **Criar evento** pede confirmação e usa a duração em minutos. Sem convites automáticos. **Resumo do dia** reúne compromissos, prazos do ClickUp e alarmes locais, conforme as contas conectadas.

Pergunte **Quais são meus compromissos de hoje?** para ouvir os alarmes locais pendentes do dia, até três compromissos com horário e até três eventos de dia inteiro, como aniversários. Os alarmes ficam fora da contagem de eventos. **Leia todos** inclui também os compromissos encerrados, sem abrir a janela. **Liste todos** lê e abre a lista da agenda. **Mostre todos** abre o painel. Para incluir prazos do ClickUp, peça **Resumo do dia**. No modo silêncio, o resumo aparece apenas na conversa.

Para agendar na conversa, diga **Jarbas, marque dentista nesse sábado às 14 horas**. Confira o título, dia da semana, data, horário e duração. Responda **sim**, **confirmo** ou **pode marcar** para criar no calendário principal sem clicar. Diga **não** para cancelar ou **mude para as 16 horas** para receber outra proposta. Após um pedido por voz, a escuta abre para a resposta sem repetir “Jarbas”, inclusive em **Falar uma vez**. Também é possível confirmar digitando.

O Jarbas usa a data e o horário locais do Windows. **Nessa sexta** inclui hoje se for sexta. **Sexta da semana que vem** indica a semana seguinte. Se o horário já passou, o Jarbas não avança automaticamente para outra semana. A proposta vale por 90 segundos, fica apenas na memória da conversa atual e não sobrevive a uma reinicialização. O botão **Criar evento** do painel continua com confirmação por clique.

Para consultar conteúdo empresarial sem enviar um pedido ao Gemini, use diretamente o painel. O Jarbas gera o resumo localmente e mantém os resultados externos fora do histórico. Pedidos por voz ou texto livre podem incluir dados no envio ao Gemini. Confirme a política da empresa antes de usá-los. Uma falha de rede após confirmar criação pode deixar o resultado incerto. Confira o serviço antes de repetir.

## Comandos para experimentar

- “Jarbas, me lembre de revisar a apresentação amanhã às nove.”
- “Programe um alarme para as sete e meia nos dias úteis.”
- “Guarde como preferência que eu trabalho melhor de manhã.”
- “Abra a calculadora”, “aumente o volume” ou “inicie a rotina de trabalho”.
- “O que tenho para hoje?”, “quais tarefas vencem hoje no ClickUp?” ou “mostre meus e-mails não lidos”.
- “Crie no ClickUp uma tarefa para revisar o orçamento amanhã às dez.”

Os comandos de voz usam Gemini. Pelo botão de texto, “timer de 10 minutos”, “meus alarmes”, “status do computador”, “modo trabalho” e “resumo do dia” dispensam o modelo. O painel local funciona sem chave. Serviços conectados exigem rede.

## Memória e personalidade

O Jarbas retoma a conversa selecionada ao abrir. **Nova conversa** começa outro assunto e mantém os anteriores disponíveis para consulta. Em **Histórico**, selecione uma conversa pela data e primeira pergunta. Clique em **Retomar conversa** para continuar ou **Excluir conversa** para remover esse registro da base e da busca local. A exclusão não remove informações repetidas em outras conversas nem consultas já enviadas ao Google.

O arquivo local `dados/jarbas.sqlite3` guarda em texto sem criptografia os pedidos transcritos ou digitados e as respostas. Ele fica fora do Git. A gravação começa com esta versão. O aplicativo não consegue importar sessões anteriores que só existiam na RAM. Evite sincronizar a pasta de dados se quiser manter a base apenas no computador.

O Gemini recebe o contexto atual. Se pedir uma lembrança, o modelo pode solicitar uma busca por palavras no SQLite. Nesse caso uma segunda consulta recebe até cinco trechos e o pedido em texto. Essa etapa pode aumentar a latência e o consumo da cota. Para referências vagas, mencionar o tema facilita a busca.

Edite `personalidade.md` para ajustar o tom. Opcionalmente, acrescente `JARBAS_NOME=Seu apelido` no arquivo `.env` e reinicie. Sem esse ajuste ele usa o tratamento estabelecido na conversa.

Abra **Jarbas Conversa.bat** ou marque **Conversa ativa** no estúdio. Diga “Jarbas” no primeiro pedido. Depois de cada resposta, espere a mensagem “Conversa ativa” e fale normalmente. Se passar 15 segundos sem falar, chame pelo nome novamente. Isso preserva o assunto. Para voltar ao modo normal, desmarque a opção. Para desligar o microfone, use **Pausar escuta**.

Durante essa janela, outras pessoas ou uma TV podem gerar pedidos ao Gemini. A escuta sem o nome é opcional. Enquanto o Jarbas fala, use **Interromper** para parar a voz e voltar a esperar o nome.

Para iniciar com o microfone desligado ou ver erros no console, execute `.\.venv\Scripts\python.exe main.py` no PowerShell na pasta do projeto. Acrescente `--escutar` para exigir o nome a cada pedido ou `--conversa` para reproduzir o comportamento do atalho.

## Controles

- **Pausar escuta** desliga o modo contínuo e descarta o áudio pendente. É possível abrir o organizador, trocar de janela, usar o histórico ou digitar uma pergunta sem desligar a escuta.
- **Interromper** descarta a resposta pendente ou para a fala. No modo contínuo, volta a aguardar o próximo chamado. Uma consulta já enviada pode consumir cota.
- Acima de aproximadamente 64 mil caracteres, o Gemini recebe a primeira troca e as mais recentes. O histórico local continua completo.
- **Neon** é o padrão com acorde maior com sétima maior, 147 Hz e 93% de efeito. **Clássica** usa o eSpeak NG brasileiro com pouca variação de tom. Os controles de vocoder ficam desabilitados nessa voz.
- Para experimentar vozes, digite uma frase, selecione o preset e clique em **Ouvir frase**. Salvar WAV exporta o texto do campo com os ajustes atuais. A última síntese fica em memória.
- Para encerrar, feche a janela. Não abra duas instâncias usando o mesmo microfone.

## Áudio e privacidade

O seletor de entrada fica ao lado da barra de nível. A escolha é salva ao trocar de microfone. Se conectar um novo dispositivo, reabra o Jarbas. O programa tenta 16 kHz e, se necessário, converte a taxa nativa para mono a 16 kHz. A saída usa o dispositivo padrão a 22.050 Hz.

**Testar microfone** usa a entrada por até oito segundos para verificar se o Vosk reconhece “Jarbas”. Não grava arquivos nem envia a amostra à API. Se a escuta estava ligada, ela volta automaticamente ao final. Se a barra se mover mas o nome não for reconhecido, tente **Falar uma vez** para enviar uma pergunta diretamente ao Gemini. Para o Echo Dot, use a saída Bluetooth e um microfone separado.

Se o sinal aparecer sem ativação, escolha **Calibrar Jarbas → Sim**. Aguarde cada aviso “diga Jarbas agora”, fale só o nome e faça silêncio até o próximo aviso. Use a mesma distância e entonação de uma conversa normal. Ao terminar, use **Testar microfone** para validar. Na escuta normal, “Estou ouvindo • reconheci Jarbas” indica que a palavra foi aceita antes de qualquer consulta ao Gemini.

A calibração complementa o reconhecimento em português com três padrões acústicos locais em `dados/chamado.npz`. O teste e a calibração não enviam voz ao Gemini nem salvam o áudio bruto. Os padrões são dados pessoais, não uma autenticação de identidade. Palavras muito próximas, como “jardas”, podem disparar a escuta. Para apagar o perfil e voltar ao Vosk sozinho, clique em **Calibrar Jarbas → Não**.

O WebRTC VAD identifica fala em blocos de 30 ms. O Vosk procura “Jarbas” localmente com vocabulário em português. Pode confundir palavras ou perder chamados. Após detectar o nome, o aplicativo envia ao Gemini o áudio do pedido, incluindo até 1,26 s anteriores à detecção para preservar o começo da frase. Em geral, 960 ms de silêncio após a fala encerram o pedido. Se ouviu só o chamado, espera até cerca de dois segundos de silêncio. Limite de 36 s após ativação. Em **Falar uma vez**, a gravação começa sem palavra de ativação.

Durante consultas demoradas, o detector local volta a ouvir “Jarbas” e pode aguardar com um pedido adicional na memória. Nesse caso, a primeira resposta aparece na tela sem interromper o novo pedido. A reprodução da voz e o alarme suspendem a escuta para evitar eco. Após um erro de captura, o programa tenta reabrir a entrada selecionada. Uma pausa manual continua valendo até você reativar.

Os pedidos anteriores e respostas recentes vão como texto para contextualizar a consulta. O aplicativo não grava o áudio do microfone em disco. Limpar a conversa não apaga dados já enviados ao Google. Confira as [condições da API](https://ai.google.dev/gemini-api/docs/pricing). Para usar outra chave, ajuste GEMINI_API_KEY no .env e reinicie. Não compartilhe o arquivo.

## Instalação e testes no Windows

Use Python 3.11 com Tk. Em uma instalação nova, execute no PowerShell da pasta do projeto.

```powershell
.\instalar.ps1
.\.venv\Scripts\python.exe voz.py
.\.venv\Scripts\python.exe -m unittest -v
```

O instalador preserva o .env existente. Modelos locais disponíveis em [Piper Faber](https://huggingface.co/rhasspy/piper-voices/tree/main/pt/pt_BR/faber/medium) e [Vosk português](https://alphacephei.com/vosk/models). Os testes usam voz sintetizada e simulam a API e os dispositivos.

