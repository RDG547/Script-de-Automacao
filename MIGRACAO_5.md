# AutoTEC Plus 5.1.3 — abre em Windows recém-formatado

- **DLLs faltando**: as versões Rust e C# (motor embutido) não abriam num Windows sem o "Visual C++ Redistributable" (`VCRUNTIME140.dll`); agora o runtime vai dentro do `.exe`. A versão C++ passa a levar `msvcp140*.dll`/`vcruntime140*.dll` junto do Qt. O build confere as DLLs de todos os `.exe` (`ci/verificar_dlls.py`) e falha se faltar alguma.
- **Python com "tela preta"**: o `.exe` ficou menor (sem o tkinter, ~900 arquivos a menos para extrair), o pywinauto só carrega quando é usado, o terminal mostra o que está acontecendo e, se a janela gráfica não abrir, avisa e deixa seguir pelo modo Terminal com Enter. Ao escolher a Interface Gráfica aparece "Carregando a interface..." em vez de a janela ficar vazia.
- **Janela do terminal escondida na interface gráfica** (Python, C#, C++ e Rust): ela já tem o console dentro. Se precisar mostrar um erro, a janela volta.

# AutoTEC Plus 5.1.2 — ícone, Linux como root e console mais limpo

- **Ícone certo em todas as versões**: janela, barra de tarefas, AppImage e logo da barra lateral usam o ícone do `icon.ico` (`recursos/icone.png`).
- **Linux**: a versão Python voltou a abrir (o cliente gráfico do Flet herdava as bibliotecas empacotadas do AppImage e falhava). C#, C++ e Rust agora pedem a senha de administrador pelo `pkexec` (como a Python), inclusive no AppImage.
- **Instalação de programas sem ruído**: não aparecem mais as linhas cinzas do gerenciador de pacotes nem menções a Chocolatey/Winget/apt; o console mostra só "Instalando <programa>..." e o resultado (a saída completa vai para o arquivo de log). A porcentagem continua na barra de progresso.
- **Sem mensagens repetidas**: verificação do sistema, da ativação do Windows/Office, serviços e aparência aparecem uma única vez (o registro detalhado fica no log).
- **Conexão com a internet**: testada em sites HTTPS e mostrada em uma linha só, com ✓ ou ✗, sem exibir o site.
- **Atalhos**: um atalho por programa (sem duplicados entre a área de trabalho do usuário e a pública) e a ordem Lixeira, Adobe, Edge, Chrome, Firefox, Word, Excel e PowerPoint (os demais ícones vêm depois).
- **Programa "travado até apertar Enter"**: o Modo de Edição Rápida do console do Windows foi desligado; um clique na janela não congela mais a instalação.
- **Terminal**: ao terminar uma tarefa, volta ao MENU PRINCIPAL (também quando a tarefa veio de um submenu) e descarta teclas digitadas durante a execução.
- **Interfaces gráficas**: abrem maximizadas e a barra de progresso fica na área com rolagem, logo acima do Console.

# AutoTEC Plus 5.1.1 — mesmas telas e o mesmo terminal em todas as linguagens

- **Terminal idêntico ao Python** nas versões C#, C++ e Rust: o motor nativo (Rust) agora desenha o mesmo banner, menus, submenus, molduras, cores, ícones (✓ ⚠ ✗ » ■ ♪), escolha do modo de execução, seções `[1/7]`, log `HH:MM:SS - mensagem` e a barra de progresso fixa na última linha com `[P] pular  [ESC] cancelar`. O texto dos menus é byte a byte igual ao do `script.py`.
- **Interfaces C#, C++ e Rust no visual da versão Python/Flet**: mesma paleta, barra lateral com ícones e item selecionado em destaque, cartões de métricas em tempo real (1 leitura por segundo, barras animadas), botões arredondados com animação de hover, painel de progresso com barra animada e "trabalhando", console colorido igual ao do terminal, diálogo do modo de execução e notificações. Os ícones vêm de `recursos/fontes/AutoTEC-Icons.ttf` (subconjunto das Material Icons usadas pelo Flet).
- **Dashboard (todas as versões)**: Painel de Controle, Ações Rápidas, Ativação do Windows e Office e o Console ficam na mesma área com rolagem.
- **Python**: corrigido o erro que impedia a interface de abrir (`botao_acao() got an unexpected keyword argument 'expandir'`).
- **C++**: o modo `--terminal` funciona sem tela gráfica (SSH/TTY) e repassa teclado e saída para o motor.
- No Linux, as ações exclusivas do Windows mostram o mesmo aviso da versão Python nas três interfaces nativas.

# AutoTEC Plus 5.0.1 — arquivo único por linguagem

Quatro edições: Python/Flet, C#/Avalonia, C++/Qt, Rust/Slint. As três edições nativas usam o mesmo executável autotec-engine escrito em Rust, com adaptadores PowerShell/Bash para operações do SO. Não dependem de Python; não são três reescritas independentes do motor. Na 5.0.1 cada download é um único arquivo — .exe compilado no Windows e .AppImage no Linux, sem .zip — com o mesmo nome e ícone da versão Python, mudando só o sufixo final do nome do arquivo para identificar a linguagem; o motor vai embutido no executável.

- Perfis explícitos, sugestão baseada em CPU/RAM, seleção do usuário.
- Windows: etapas 2-4 concorrentes, atualização instala após fila de aplicativos; Chrome MSI e Firefox EXE podem sobrepor-se; gerenciadores ficam serializados.
- Opcionais e drivers: busca via Windows Update; habilita recebimento de opcionais (SetAllowOptionalContent=2) em edições compatíveis de dispositivos não gerenciados, se não houver política configurada. Não ignora políticas existentes ou atualizações ocultas.
- Licenças nativas: ativação oficial da licença instalada. Office nativo usa Winget Microsoft.Office ou instalador autorizado, não necessariamente a edição 2019 existente no Python.
- Atalhos: deduplicação por executável conhecido, atalhos com argumentos preservados. Windows Update permanece habilitado.
- Cancelamento e pulo: em ações completas, pulo encerra a operação. Cancelar interrompe toda a ação.
- Linux: gerenciador disponível; Office equivalente LibreOffice. Funções de licença/serviços/aparência do Windows não são suportadas no Linux.
- As interfaces Windows solicitam elevação pela caixa de diálogo UAC; no Linux execute como root em uma sessão apropriada. Linux Qt requer bibliotecas Qt6 instaladas.
- Os builds nativos são de desenvolvimento até validar visualmente em Windows/Linux, verificar instalações reais, atualizações, atalhos e aparência. Smoke tests não demonstram equivalência completa.
- A release 5.0.1 é publicada automaticamente pelo workflow somente depois que os quatro builds e os smoke tests passam. Não há benchmark real ainda.

O workflow de release por tag chama o workflow nativo e verifica os oito pacotes (quatro linguagens × dois sistemas). Se algum build ou arquivo estiver ausente, a publicação não ocorre. Cada nova execução nas interfaces nativas exige uma seleção de modo.

As interfaces apresentam seletor de modo de inicialização e o núcleo nativo salva logs em arquivo por execução. O som de conclusão no Windows utiliza o WAV original; no Linux é emitido o sinal sonoro do terminal.

O push na main publica automaticamente uma nova versão somente após os builds Python e nativos, a verificação dos oito pacotes e a geração dos checksums. Releases existentes não são sobrescritas. O commit exato compilado é usado como destino da tag. Os testes de CI são de compilação e smoke; não incluem instalação real de drivers/programas nem ensaio visual em todos os sistemas.
