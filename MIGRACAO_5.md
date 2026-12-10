# AutoTEC Plus 5.0.0 — desenvolvimento

Esta branch contém a atualização Python. C#, C++ e Rust ainda não são versões implementadas nem publicadas.

- Seleção explícita de perfil antes de executar as ações principais.
- Etapas 2–4 iniciam em paralelo; a instalação de updates aguarda a fila de instaladores.
- A etapa 2 do script completo verifica e solicita ativação oficial da licença instalada; não executa ativadores externos.
- Downloads oficiais disponíveis em paralelo, com instalação direta do Chrome (MSI) e Firefox (EXE) elegível para sobreposição; gerenciadores e atualizações mantêm exclusão para evitar conflitos. Assinatura Authenticode exigida para downloads diretos.
- Windows Update inclui software, drivers e opcionais oferecidos pela origem configurada. Não ignora política corporativa, não instala updates ocultos e não reinicia automaticamente.
- O Windows Update permanece habilitado.
- Deduplicação de atalhos conhecidos por destino, sem remover atalhos com argumentos.
- Pular durante um grupo paralelo pula o grupo; cancelar solicita a interrupção do grupo inteiro.
- Build Python usa o workflow existente, com nomes de artefatos 5.0.0. O push na branch executa os builds e testes. A release deve aguardar validação em Windows e Linux. O modo Automático estima o limite de concorrência no início da fila a partir de recursos disponíveis; ainda não ajusta tarefas que já estão em andamento.
