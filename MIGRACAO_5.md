# AutoTEC Plus 5.0.0 — desenvolvimento

Esta branch contém a atualização Python. C#, C++ e Rust ainda não são versões implementadas nem publicadas.

- Seleção explícita de perfil antes de executar as ações principais.
- Etapas 2–4 iniciam em paralelo; a instalação de updates aguarda a fila de instaladores.
- A etapa 2 do script completo verifica a licença existente; não executa ativadores externos.
- Downloads oficiais disponíveis em paralelo, com instalações potencialmente conflitantes protegidas por lock.
- Windows Update inclui software, drivers e opcionais oferecidos pela origem configurada. Não ignora política corporativa, não instala updates ocultos e não reinicia automaticamente.
- O Windows Update permanece habilitado.
- Deduplicação de atalhos conhecidos por destino, sem remover atalhos com argumentos.
- Pular durante um grupo paralelo pula o grupo; cancelar solicita a interrupção do grupo inteiro.
- Build Python usa o workflow existente, com nomes de artefatos 5.0.0. A release deve aguardar validação em Windows e Linux.
