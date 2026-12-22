# Jarbas 0.8

Abra **Jarbas Conversa.bat** para iniciar com a conversa ativa. O botão **Organizador** abre os controles manuais. Use uma única instância.

Na tela principal, a onda circular fica compacta em repouso e se expande com o volume e as frequências da voz do Jarbas, inclusive o vocoder. O indicador violeta “Você falando” aparece separadamente. Abra **Áudio** para escolher o microfone, acompanhar o nível de entrada, ajustar a voz e escolher o modo de conversa. **Testar toque** reproduz o sinal de ativação mesmo com os sons automáticos desligados.

Clique em **Conversa** ou pressione **Ctrl+T** para abrir ou recolher o painel sem perder o rascunho. O botão fica violeta quando há uma nova resposta com o painel fechado. Escreva na caixa de mensagem e pressione **Enter** para enviar ou **Shift+Enter** para quebrar a linha. As últimas 25 interações ficam na conversa. Abra **Histórico** para ler a sessão completa. Em **Estúdio de voz**, **Ouvir frase** e **Salvar WAV** usam o rascunho, a última resposta ou uma frase de exemplo, nessa ordem.

## Desempenho

Pressione **F2** ou abra **Comandos → Desempenho**. O painel exibe o último pedido concluído nesta execução, sem guardar transcrições ou áudio de diagnóstico. Os tempos de silêncio, reconhecimento, API, ferramentas e síntese são durações. O primeiro trecho recebido, a resposta pronta e o primeiro áudio são marcos desde o fim da fala detectada ou o envio do texto. O áudio usa o horário de saída estimado pelo driver. Há etapas simultâneas, então somar a coluna não dá o total.

- Na inicialização, uma tarefa local prepara Vosk, Piper, filtros da voz Subsolo, algumas respostas fixas e o cliente do Gemini. O aquecimento não envia pedidos à API.
- Pedidos curtos como **que horas são**, **meus alarmes**, **minhas tarefas**, **agenda de hoje** e **me acorde daqui a vinte minutos** têm um atalho de reconhecimento local. Quando a interpretação é incerta, o áudio segue pelo fluxo normal. As consultas a serviços externos continuam dependendo da rede ou do cache.
- O Gemini 4 Hydrogen usa o nível de raciocínio LOW por padrão. Propostas pendentes usam pelo menos MEDIUM. Para ajustar, defina `JARBAS_THINKING=MEDIUM` ou `JARBAS_THINKING=HIGH` no arquivo `.env` e reinicie. Um nível mais alto pode ajudar em problemas complexos e aumentar a espera.
- Na conversa falada, o Jarbas recebe a resposta em partes e pode preparar a primeira frase enquanto o restante chega. Aguarda a validação do resultado antes de tocar. Síntese e vocoder das frases seguintes rodam durante a reprodução. O modo silêncio e as confirmações pendentes dispensam a prévia.
- O cache de consultas fica em RAM. A validade é de 1 minuto para Gmail, 2 para Agenda e INMET, 3 para ClickUp e 5 para previsão. Consultas frequentes a Gmail, Agenda e ClickUp perto da expiração renovam os dados em segundo plano. Pedidos de listagem completa da agenda e das tarefas forçam uma consulta nova. Criar um evento ou tarefa pelo Jarbas e desconectar uma conta invalidam o cache correspondente. Lembretes do calendário e horários da barbearia seguem independentes desse cache.

## Comandos do Jarbas

Abra **Comandos** ou pressione **F1**. Use **Esc** para interromper e **Ctrl+M** na janela principal para pausar ou reativar a entrada. Os comandos diretos escritos são tratados localmente. Por voz o Gemini transcreve o pedido e o aplicativo reconhece a frase completa.

- **Modo conversa** ou **Contínua** mantém a escuta entre respostas sem exigir o nome, inclusive na bandeja. A fala detectada no ambiente pode ir ao Gemini. A reprodução e os alarmes ainda suspendem a captura. Use **Conversa curta** para voltar à janela de 15 segundos.
- **Modo espera** ou **Desligar microfone** aguarda a palavra Jarbas localmente. **Modo privacidade** interrompe a captura totalmente. Para reativar, use o botão da janela ou o menu da bandeja.
- **Pausar conversa**, **desligue a escuta ativa**, **pare de escutar** e **desligue** deixam o detector local aguardando **Jarbas** ou **Jarbar**. O próximo chamado retoma o modo anterior (15 segundos ou contínuo). Você pode fazer o pedido na mesma frase. Para exigir o nome a cada pedido, diga **modo espera**.
- **Fique em segundo plano** oculta a janela e preserva o modo. **Apareça** restaura a janela. **Fechar o programa** encerra apenas o Jarbas e pede confirmação se houver alarmes pendentes.
- **Voz clássica**, **Voz Neon**, **Repita**, **Abrir alarmes**, **Abrir histórico** e **Abrir integrações** controlam a interface. **Iniciar Pomodoro** agenda um aviso para daqui a 25 minutos.

## Tempo em Porto Alegre e sons da escuta

Depois de uma consulta, pergunte diretamente pelo detalhe. Por exemplo, **O aviso de tempestade é para que horas?**, **E a sensação térmica?**, **Quanto dura a segunda reunião?**, **Qual é o prazo da primeira tarefa?** ou **De quem é o primeiro e-mail?**. O Jarbas mantém os dados da última consulta em memória por até dez minutos na conversa atual. Consultas novas substituem esses dados. A agenda, os e-mails e as tarefas são tratados localmente, sem enviar seus resultados ao Gemini. Perguntas faladas ou digitadas podem ser enviadas ao Gemini. Para obter dados novos, peça uma atualização.

Pergunte **Como está o tempo?**, **Vai chover hoje?**, **Tem alerta do INMET?** ou **E amanhã?**. A previsão cobre Porto Alegre, RS, para hoje e os seis dias seguintes. O Jarbas informa a maior chance de chuva por hora no período consultado, excluindo horas já passadas. Os avisos oficiais são verificados separadamente. Uma falha de consulta não significa ausência de risco.

Em **Organizador → Rotinas**, as duas opções abaixo vêm ligadas. Clique em **Salvar preferências** depois de alterá-las.

- **Chuva e INMET • Porto Alegre** consulta a previsão a cada 20 minutos no intervalo configurado (por padrão, das 8h às 23h). O Jarbas anuncia avisos do INMET vigentes ou próximos e uma probabilidade de chuva de pelo menos 60% nas próximas três horas. Cada aviso e o lembrete de chuva são anunciados uma vez por dia. Os modos trabalho e silêncio pausam os avisos automáticos.
- **Sons de escuta** toca duas notas ascendentes ao reconhecer “Jarbas”, inclusive no início de um pedido em conversa ativa ou contínua. O nome é opcional nesses modos. Duas notas descendentes indicam que a conversa curta terminou após 15 segundos sem fala. Funciona na bandeja.
- Em **Áudio → Saída do toque**, escolha o dispositivo em que quer ouvir a confirmação. A seleção fica salva e reproduz uma amostra. O botão **Testar toque** usa a mesma saída. A voz continua na saída padrão. Se a saída padrão estiver ocupada, o Jarbas tenta a seleção automática do Windows.

As consultas usam internet, sem chave adicional. Dados de previsão do [Open-Meteo](https://open-meteo.com/) sob [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), resumidos pelo Jarbas. Avisos do [INMET](https://alertas2.inmet.gov.br/), filtrados pelo município. O Jarbas não substitui os canais oficiais de emergência.

## Alarmes, tarefas e memórias

- Em **Alarmes**, informe título e data no formato DD/MM/AAAA HH:MM. Escolha uma vez, diário, dias úteis ou semanal. Dias úteis considera segunda a sexta, inclusive feriados. O horário segue o Windows. Os botões de 5 e 25 minutos criam timers avulsos.
- Diga **Jarbas, me acorde daqui a 20 minutos** ou **me lembre de tomar água às 15h**. O Jarbas toca um aviso e lê o lembrete com a voz selecionada. Se você definiu **JARBAS_NOME** no arquivo **.env**, ele chama você pelo nome. O aviso se repete até você clicar em **Concluir** ou **Adiar 5 min**. Alarmes locais continuam falados mesmo no modo silêncio.
- Em **Alarmes → Avisar • Google Agenda**, escolha **No início** (padrão), uma antecedência de 5 a 60 minutos ou **Desativado**. Com a Agenda conectada, o Jarbas consulta o calendário principal aproximadamente a cada minuto e anuncia os eventos com horário. Ignora eventos de dia inteiro, cancelados e recusados. No modo silêncio, os avisos do calendário usam apenas o bipe e a janela. Adiar não altera o evento no Google.
- Deixe o Jarbas aberto e o PC acordado, com som audível. **Bandeja** oculta a janela sem encerrar o programa ou mudar a escuta. Use o ícone para voltar ou sair. Fechar a janela principal encerra o assistente. Ao reabrir, os alarmes locais vencidos aparecem um por vez. Adiar soma cinco minutos sem alterar o horário base da série. Para receber novos eventos do Google é preciso conexão. Na inicialização, eventos iniciados há mais de cinco minutos não geram avisos retroativos.
- Em **Memórias**, guarde notas, tarefas, preferências, objetivos, projetos, hábitos ou pessoas. Ao excluir um registro, a conversa original continua no Histórico. Até 20 registros recentes, excluindo notas, são incluídos no contexto enviado ao Gemini. Para dados que devem permanecer locais, use o painel de notas e evite pedir o conteúdo pela conversa.
- Em **Rotinas**, ligue as sugestões se quiser um resumo local, acompanhamento de projetos e pausas. São avisos visuais. Padrão de 8h às 23h, no máximo cinco por dia, com intervalo mínimo de 45 minutos. O Jarbas respeita o estado de notificações informado pelo Windows. Em reuniões, selecione **trabalho**. A detecção automática de reuniões não é garantida. **Silêncio** também silencia a leitura de respostas. Os dois modos preservam alarmes e não desligam o microfone. Use **Ctrl+M** para isso.

## Conectar serviços

Em **Organizador → Contas e tarefas**, conecte cada serviço separadamente. Nenhuma conta do ChatGPT é transferida ao Jarbas. As credenciais são protegidas pela DPAPI do usuário do Windows. **Desconectar** remove o acesso salvo no aplicativo. Para revogá-lo no provedor, use as configurações de segurança da conta.

### ClickUp

1. Confira se a empresa permite a integração. Obtenha um [token pessoal do ClickUp](https://developer.clickup.com/docs/authentication). Ele tem os privilégios do seu usuário. Nunca o cole na conversa, em um comando de voz ou no código.
2. Clique em **Conectar ClickUp**, cole o token no campo protegido e escolha o número do Workspace. Para consulta, deixe o ID da lista vazio. Para criar tarefas, informe o ID numérico da lista de destino. É possível reconectar depois.
3. Use **Minhas tarefas** para ver até 15 tarefas abertas atribuídas a você, incluindo subtarefas. **Prazos do dia** filtra pela data selecionada. Em **Criar tarefa com prazo**, confira a lista, a data e o título antes de confirmar. A tarefa será atribuída a você. Na conversa também é possível criar sem prazo. A empresa pode exigir campos adicionais.

Na conversa, **Minhas tarefas** lê as primeiras três tarefas abertas. **Quais são minhas tarefas programadas para amanhã?** considera tanto a data de início quanto a de vencimento. Sem data, **tarefas programadas** considera hoje em diante. Diga **leia todas** para ouvir a lista completa ou **mostre todas** para abrir o painel. **E amanhã?** mantém o tipo de consulta e troca a data.

### Corte de cabelo no Loreto Barber Club

Execute **instalar.ps1** para instalar o Playwright no ambiente do Jarbas. A integração usa o Edge ou o Chrome instalado no Windows. Em **Organizador → Contas e tarefas → Barbearia**, informe o nome e o celular com DDD. Os dados ficam protegidos pelo Windows no banco local e podem ser removidos em **Desconectar**. Evite ditar o celular na conversa.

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

Abra **Jarbas Conversa.bat** ou marque **Conversa · 15 s** em **Áudio**. Diga “Jarbas” no primeiro pedido. Depois de cada resposta, espere a mensagem “Conversa ativa” e fale normalmente. Se passar 15 segundos sem falar, chame pelo nome novamente. Isso preserva o assunto. Para pausar até o próximo chamado, desmarque a opção. Para desligar o microfone, use **Ctrl+M**.

Durante essa janela, outras pessoas ou uma TV podem gerar pedidos ao Gemini. A escuta sem o nome é opcional. Enquanto o Jarbas fala, use **Interromper** para parar a voz e voltar a esperar o nome.

Para iniciar com o microfone desligado ou ver erros no console, execute `.\.venv\Scripts\python.exe main.py` no PowerShell na pasta do projeto. Acrescente `--escutar` para exigir o nome a cada pedido ou `--conversa` para reproduzir o comportamento do atalho.

## Controles

- **Pausar conversa** encerra a conversa ativa e preserva a detecção do nome. É possível abrir o organizador, trocar de janela, usar o histórico ou digitar uma pergunta sem desligar a escuta.
- **Interromper** descarta a resposta pendente ou para a fala. No modo contínuo, volta a aguardar o próximo chamado. Uma consulta já enviada pode consumir cota.
- O Gemini recebe a abertura e até oito trocas recentes, limitadas a 14 mil caracteres, além de até cinco trechos compactos de contexto anterior. O histórico local continua completo.
- **Subsolo** é a voz padrão, com portadora de 73 Hz e 80% de efeito. **Clássica** usa o eSpeak NG brasileiro com pouca variação de tom. Os controles de vocoder ficam desabilitados nessa voz.
- Para experimentar vozes, digite uma frase, selecione o preset e clique em **Ouvir frase**. Salvar WAV exporta o texto do campo com os ajustes atuais. A última síntese fica em memória.
- Para encerrar, feche a janela. Não abra duas instâncias usando o mesmo microfone.

## Áudio e privacidade

O seletor de entrada fica em **Áudio**, acima da barra de nível. A escolha é salva ao trocar de microfone. Se conectar um novo dispositivo, reabra o Jarbas. O programa tenta 16 kHz e, se necessário, converte a taxa nativa para mono a 16 kHz. A saída usa o dispositivo padrão a 22.050 Hz.

**Testar microfone** usa a entrada por até oito segundos para verificar se o Vosk reconhece “Jarbas”. Não grava arquivos nem envia a amostra à API. Se a escuta estava ligada, ela volta automaticamente ao final. Se a barra se mover mas o nome não for reconhecido, tente **Falar uma vez** para enviar uma pergunta diretamente ao Gemini. Para o Echo Dot, use a saída Bluetooth e um microfone separado.

Se o sinal aparecer sem ativação, escolha **Calibrar Jarbas → Sim**. Aguarde cada aviso “diga Jarbas agora”, fale só o nome e faça silêncio até o próximo aviso. Use a mesma distância e entonação de uma conversa normal. Ao terminar, use **Testar microfone** para validar. Na escuta normal, “Estou ouvindo • reconheci Jarbas” indica que a palavra foi aceita antes de qualquer consulta ao Gemini.

A calibração complementa o reconhecimento em português com três padrões acústicos locais em `dados/chamado.npz`. O teste e a calibração não enviam voz ao Gemini nem salvam o áudio bruto. Os padrões são dados pessoais, não uma autenticação de identidade. Palavras muito próximas, como “jardas”, podem disparar a escuta. Para apagar o perfil e voltar ao Vosk sozinho, clique em **Calibrar Jarbas → Não**.

O Jarbas combina WebRTC VAD e [Silero VAD](https://github.com/snakers4/silero-vad/tree/v6.2) para distinguir fala de ruídos no próprio computador. O medidor de entrada ainda pode reagir a barulho. Sons sem fala reconhecida são ignorados e não renovam a conversa de 15 segundos. Se uma captura passar pelo filtro e o Gemini indicar silêncio ou áudio ininteligível, o Jarbas descarta a resposta sem falar, salvar um turno ou executar uma ação. Fala de outras pessoas e da televisão ainda pode ser reconhecida como voz.

O WebRTC VAD processa blocos de 30 ms. O Vosk procura “Jarbas” localmente com vocabulário em português. Pode confundir palavras ou perder chamados. Quando o comando não é resolvido localmente, o aplicativo envia ao Gemini o áudio do pedido, incluindo até 1,26 s anteriores à detecção para preservar o começo da frase. A espera após a fala é de 390 ms para comandos curtos, 540 ms para frases médias e 780 ms para falas longas ou com hesitação. Se ouviu só o chamado, espera até cerca de dois segundos de silêncio. Limite de 36 s após ativação. Em **Falar uma vez**, a gravação começa sem palavra de ativação.

Durante consultas demoradas, o detector local volta a ouvir “Jarbas” e pode aguardar com um pedido adicional na memória. Nesse caso, a primeira resposta aparece na tela sem interromper o novo pedido. A reprodução da voz e o alarme suspendem a escuta para evitar eco. Após um erro de captura, o programa tenta reabrir a entrada selecionada. Uma pausa manual continua valendo até você reativar.

Os pedidos anteriores e respostas recentes vão como texto para contextualizar a consulta. O aplicativo não grava o áudio do microfone em disco. Limpar a conversa não apaga dados já enviados ao Google. Confira as [condições da API](https://ai.google.dev/gemini-api/docs/pricing). Para usar outra chave, ajuste GEMINI_API_KEY no .env e reinicie. Não compartilhe o arquivo.

## Instalação e testes no Windows

Use Python 3.11 com Tk. Em uma instalação nova, execute no PowerShell da pasta do projeto.

```powershell
.\instalar.ps1
.\.venv\Scripts\python.exe voz.py
.\.venv\Scripts\python.exe -m unittest -v
```

O instalador preserva o .env existente e baixa o detector Silero v6.2 em formato ONNX, verificando o arquivo por SHA-256. Modelos locais disponíveis em [Piper Faber](https://huggingface.co/rhasspy/piper-voices/tree/main/pt/pt_BR/faber/medium) e [Vosk português](https://alphacephei.com/vosk/models). Os testes usam voz sintetizada e simulam a API e os dispositivos.

