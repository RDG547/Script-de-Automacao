// AutoTEC Plus v5.1.3 — versão C++ (interface Qt).
//
// A interface tem o mesmo visual da versão Python/Flet. Todo o trabalho é
// feito pelo motor nativo (autotec-engine, ao lado deste executável): no modo
// Terminal ele mostra exatamente o mesmo terminal da versão Python e, na
// interface gráfica, manda o mesmo texto (com cores) para o console da tela.
#include <QtWidgets>
#include <iostream>
#include "componentes.h"
#ifdef Q_OS_WIN
#include <windows.h>
#include <shellapi.h>
#else
#include <unistd.h>
#endif

static const char* VERSAO = "5.1.3";
static const bool WINDOWS =
#ifdef Q_OS_WIN
    true;
#else
    false;
#endif

static QString caminhoMotor() {
    return QCoreApplication::applicationDirPath() + (WINDOWS ? "/autotec-engine.exe" : "/autotec-engine");
}

static QString saidaMotor(const QStringList& args) {
    QProcess p;
    p.start(caminhoMotor(), args);
    p.waitForFinished(15000);
    return QString::fromUtf8(p.readAllStandardOutput());
}

static bool ehAdmin() {
#ifdef Q_OS_WIN
    BOOL elevado = FALSE;
    HANDLE token = nullptr;
    if (OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token)) {
        TOKEN_ELEVATION el{};
        DWORD tam = 0;
        if (GetTokenInformation(token, TokenElevation, &el, sizeof(el), &tam)) elevado = el.TokenIsElevated;
        CloseHandle(token);
    }
    return elevado;
#else
    return saidaMotor({"--info"}).startsWith("@@INFO|1|");
#endif
}

/// Modo Terminal no mesmo console, exatamente como a versão Python.
static int rodarTerminal() {
#ifndef Q_OS_WIN
    bool areaDeTrabalho = !isatty(0) && !isatty(1) && (qEnvironmentVariableIsSet("DISPLAY") || qEnvironmentVariableIsSet("WAYLAND_DISPLAY"));
    if (areaDeTrabalho) {
        // Aberto pela área de trabalho do Linux: abre um emulador de terminal
        const QList<QPair<QString, QString>> terminais = {{"x-terminal-emulator", "-e"}, {"gnome-terminal", "--"}, {"konsole", "-e"}, {"xfce4-terminal", "-x"}, {"xterm", "-e"}};
        for (const auto& t : terminais)
            if (QProcess::startDetached(t.first, {t.second, caminhoMotor(), "--terminal"})) return 0;
    }
#endif
    QProcess p;
    p.setProcessChannelMode(QProcess::ForwardedChannels);
    p.setInputChannelMode(QProcess::ForwardedInputChannel);
    p.start(caminhoMotor(), {"--terminal"});
    if (!p.waitForStarted(-1)) return 1;
    p.waitForFinished(-1);
    return p.exitCode();
}

static QString titulo(const QString& acao) {
    static const QMap<QString, QString> t = {
        {"script_completo", "Script completo"}, {"ativar_windows", "Ativação do Windows"},
        {"ativar_office", "Ativação do Office"}, {"instalar_softwares", "Instalação de softwares"},
        {"atualizar_sistema", "Atualização do sistema"}, {"desempenho_completo", "Configurações de desempenho"},
        {"desativar_servicos", "Desativação de serviços"}, {"aparencia", "Aparência para melhor desempenho"}};
    return t.value(acao, "Ação");
}

static QString tempo(double s) {
    qint64 t = qMax<qint64>(0, qint64(s));
    qint64 h = t / 3600, m = (t % 3600) / 60, ss = t % 60;
    return h > 0 ? QString::asprintf("%02lld:%02lld:%02lld", h, m, ss) : QString::asprintf("%02lld:%02lld", m, ss);
}

// ===========================================================================
// Janela "Modo de Inicialização" (igual ao modal da versão Python)
// ===========================================================================

class Inicio : public QWidget {
public:
    std::function<void()> aoEscolherInterface, aoEscolherTerminal;

    Inicio() {
        setWindowTitle(QString("AutoTEC Plus v%1 - Modo de Inicialização").arg(VERSAO));
        setWindowIcon(QIcon(":/icone.png"));
        setFixedSize(520, 340);
        setAutoFillBackground(true);
        QPalette pal = palette();
        pal.setColor(QPalette::Window, QColor("#121324"));
        setPalette(pal);

        auto* cartao = new QFrame;
        cartao->setObjectName("card");
        cartao->setFixedWidth(450);
        cartao->setStyleSheet("QFrame#card{background:#1e2139;border:1px solid #2f3554;border-radius:16px;}");
        auto* l = new QVBoxLayout(cartao);
        l->setContentsMargins(28, 28, 28, 28);
        l->setSpacing(10);
        bool admin = ehAdmin();
        QColor corAdmin = admin ? Tema::Sucesso : Tema::Aviso;
        auto* selo = new QWidget;
        auto* sl = new QHBoxLayout(selo);
        sl->setContentsMargins(0, 0, 0, 0);
        sl->setSpacing(6);
        sl->addStretch();
        sl->addWidget(icone(Ic::Shield, 22, corAdmin));
        sl->addWidget(rotulo(admin ? "Executando como Administrador" : "Executando sem privilégios de administrador", 12, corAdmin, QFont::DemiBold));
        sl->addStretch();
        l->addWidget(selo);
        auto* t = rotulo(QString("AutoTEC Plus v%1").arg(VERSAO), 26, Qt::white, QFont::Bold);
        t->setAlignment(Qt::AlignCenter);
        l->addWidget(t);
        auto* s = rotulo("Escolha como deseja iniciar o sistema:", 13, Tema::Muted);
        s->setAlignment(Qt::AlignCenter);
        l->addWidget(s);
        l->addSpacing(8);
        auto* botoes = new QHBoxLayout;
        botoes->setSpacing(12);
        auto* gui = new Pilula("Interface Gráfica", Ic::Dashboard, Tema::Primaria, {}, false, 48);
        auto* term = new Pilula("Terminal / CMD", Ic::Terminal, Tema::Primaria, {}, true, 48);
        for (auto* b : {gui, term}) { b->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed); botoes->addWidget(b); }
        l->addLayout(botoes);
        connect(gui, &QAbstractButton::clicked, this, [this] { if (aoEscolherInterface) aoEscolherInterface(); });
        connect(term, &QAbstractButton::clicked, this, [this] { if (aoEscolherTerminal) aoEscolherTerminal(); });

        auto* raiz = new QVBoxLayout(this);
        raiz->addStretch();
        raiz->addWidget(cartao, 0, Qt::AlignHCenter);
        raiz->addStretch();

        // Aparece suavemente (como a transição do Flet)
        auto* efeito = new QGraphicsOpacityEffect(cartao);
        efeito->setOpacity(0);
        cartao->setGraphicsEffect(efeito);
        auto* anim = new QPropertyAnimation(efeito, "opacity", this);
        anim->setDuration(350);
        anim->setStartValue(0.0);
        anim->setEndValue(1.0);
        anim->setEasingCurve(QEasingCurve::OutCubic);
        QTimer::singleShot(50, anim, [anim] { anim->start(); });
    }
};

// ===========================================================================
// Janela principal
// ===========================================================================

/// Camada escura atrás do diálogo (como o fundo do AlertDialog do Flet).
class Camada : public QWidget {
public:
    using QWidget::QWidget;

protected:
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.fillRect(rect(), QColor(0, 0, 0, 160));
    }
    void mousePressEvent(QMouseEvent* e) override { e->accept(); }
};

struct Programa {
    QString id, nome, win, lin;
};
static const QList<Programa> PROGRAMAS = {
    {"reader", "Adobe Acrobat Reader", "Leitor de PDF", "Leitor de PDF"},
    {"chrome", "Google Chrome", "Navegador", "Navegador"},
    {"firefox", "Mozilla Firefox", "Navegador", "Navegador"},
    {"winrar", "WinRAR", "Compactador de arquivos", "Compactador de arquivos"},
    {"vlc", "VLC Media Player", "Player de vídeo e música", "Player de vídeo e música"},
    {"office", "Microsoft Office", "Word, Excel e PowerPoint", "No Linux instala o LibreOffice"},
};

class Painel : public QWidget {
    // estado
    bool admin = false;
    QString soNome = WINDOWS ? "Windows" : "Linux", recomendado = "equilibrado";
    int nucleos = QThread::idealThreadCount();
    QSet<QString> instalados, selecionados;
    QString acaoPendente, appsPendentes;
    bool consoleExpandido = false;
    int geracaoAviso = 0;
    QProcess* processo = nullptr;
    int paginaAtualIdx = 0;
    QProcess metricas;
    QByteArray bufferMetricas;

    // controles
    QList<ItemMenu*> menu;
    QWidget* paginas[5] = {};
    QScrollArea* rolagem = nullptr;
    QVBoxLayout* areaRolagem = nullptr;
    QLabel *statusLateral = nullptr, *pontoOcupado = nullptr;
    QTimer pulso;
    QLabel *cpuValor, *ramValor, *discoValor, *ramSub, *discoSub;
    Barra *cpuBarra, *ramBarra, *discoBarra;
    QPlainTextEdit* console = nullptr;
    Cartao* consoleCartao = nullptr;
    BotaoIcone* botaoExpandir = nullptr;
    QList<QLabel*> caixasProgramas;
    QList<QLabel*> chipsInstalado;
    // progresso
    Cartao* painelProgresso = nullptr;
    QLabel *progTitulo, *progChip, *progPct, *progCaminho, *progDetalhe, *progTempos;
    Barra* progBarra;
    Pilula *botaoPular, *botaoCancelar;
    // camadas
    QWidget* camadaDialogo = nullptr;
    QLabel* aviso = nullptr;
    QGraphicsOpacityEffect* avisoEfeito = nullptr;

public:
    Painel() {
        setWindowTitle(QString("AutoTEC Plus v%1 - Automação Multiplataforma").arg(VERSAO));
        setWindowIcon(QIcon(":/icone.png"));
        resize(1200, 820);
        setMinimumSize(900, 620);
        setAutoFillBackground(true);
        QPalette pal = palette();
        pal.setColor(QPalette::Window, Tema::Fundo);
        setPalette(pal);
        carregarInfo();

        auto* raiz = new QHBoxLayout(this);
        raiz->setContentsMargins(0, 0, 0, 0);
        raiz->setSpacing(0);
        raiz->addWidget(montarLateral());

        auto* conteudo = new QVBoxLayout;
        conteudo->setContentsMargins(20, 20, 20, 20);
        conteudo->setSpacing(12);
        rolagem = new QScrollArea;
        rolagem->setWidgetResizable(true);
        rolagem->setFrameShape(QFrame::NoFrame);
        rolagem->setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        rolagem->setStyleSheet(
            "QScrollArea{background:transparent;}"
            "QScrollBar:vertical{background:transparent;width:8px;margin:0;}"
            "QScrollBar::handle:vertical{background:#3a3f5c;border-radius:4px;min-height:30px;}"
            "QScrollBar::handle:vertical:hover{background:#4b5175;}"
            "QScrollBar::add-line,QScrollBar::sub-line{height:0;}"
            "QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}");
        auto* interno = new QWidget;
        interno->setAutoFillBackground(false);
        interno->setStyleSheet("background:transparent;");
        areaRolagem = new QVBoxLayout(interno);
        areaRolagem->setContentsMargins(0, 0, 12, 0);
        areaRolagem->setSpacing(16);
        paginas[0] = paginaDashboard();
        paginas[1] = paginaAtivacao();
        paginas[2] = paginaSoftwares();
        paginas[3] = paginaAtualizar();
        paginas[4] = paginaDesempenho();
        for (auto* p : paginas) areaRolagem->addWidget(p);
        // Barra de progresso na mesma rolagem, logo acima do Console
        areaRolagem->addWidget(painelProgresso = montarProgresso());
        areaRolagem->addWidget(consoleCartao = montarConsole());
        areaRolagem->addStretch();
        rolagem->setWidget(interno);
        conteudo->addWidget(rolagem, 1);
        raiz->addLayout(conteudo, 1);

        montarCamadas();
        navegar(0);

        // Mesmas boas-vindas do modo Terminal
        for (const QString& l : saidaMotor({"--banner"}).split('\n')) adicionarLinha(QString(l).remove('\r'));
        adicionarLinha("\x1b[90mInterface gráfica iniciada. Tudo o que aparece aqui é o mesmo conteúdo do modo Terminal.\x1b[0m");

        // Console começa mostrando a última linha (como o auto_scroll do Flet)
        QTimer::singleShot(150, this, [this] { console->verticalScrollBar()->setValue(console->verticalScrollBar()->maximum()); });

        // Métricas em tempo real
        connect(&metricas, &QProcess::readyReadStandardOutput, this, [this] { lerMetricas(); });
        metricas.start(caminhoMotor(), {"--metrics-stream"});

        pulso.setInterval(40);
        connect(&pulso, &QTimer::timeout, this, [this] {
            double v = (std::sin(QDateTime::currentMSecsSinceEpoch() / 1000.0 * 3.14159265) + 1) / 2;
            pintarIcone(pontoOcupado, "●", Tema::alfa(Tema::Primaria, 0.35 + 0.65 * v));
        });
    }

    ~Painel() override {
        metricas.kill();
        metricas.waitForFinished(500);
    }

protected:
    void resizeEvent(QResizeEvent* e) override {
        QWidget::resizeEvent(e);
        if (camadaDialogo) camadaDialogo->setGeometry(rect());
        posicionarAviso();
    }
    void closeEvent(QCloseEvent* e) override {
        if (processo && processo->state() == QProcess::Running) enviar("cancelar");
        QWidget::closeEvent(e);
    }

private:
    void carregarInfo() {
        auto p = saidaMotor({"--info"}).trimmed().split('|');
        if (p.size() >= 5 && p[0] == "@@INFO") {
            admin = p[1] == "1";
            soNome = p[2];
            recomendado = p[3];
            nucleos = p[4].toInt();
            instalados.clear();
            if (p.size() > 5)
                for (const QString& s : p[5].split(',', Qt::SkipEmptyParts)) instalados.insert(s);
        }
    }

    void lerMetricas() {
        bufferMetricas += metricas.readAllStandardOutput();
        int pos;
        while ((pos = bufferMetricas.indexOf('\n')) >= 0) {
            auto c = QString::fromUtf8(bufferMetricas.left(pos)).trimmed().split('|');
            bufferMetricas.remove(0, pos + 1);
            if (c.size() < 10 || c[0] != "@@METRICS") continue;
            double cpu = c[1].toDouble(), ram = c[2].toDouble(), disco = c[3].toDouble();
            cpuValor->setText(QString("%1%").arg(qRound(cpu)));
            cpuBarra->setValor(cpu / 100);
            ramValor->setText(QString("%1%").arg(qRound(ram)));
            ramBarra->setValor(ram / 100);
            ramSub->setText(QString("%1 / %2 GB").arg(c[5], c[6]));
            discoValor->setText(QString("%1%").arg(qRound(disco)));
            discoBarra->setValor(disco / 100);
            discoSub->setText(QString("%1 / %2 GB").arg(c[7], c[8]));
        }
    }

    // ------------------------------------------------------------ lateral
    QWidget* montarLateral() {
        auto* lateral = new QWidget;
        lateral->setFixedWidth(235);
        lateral->setAutoFillBackground(true);
        QPalette pal = lateral->palette();
        pal.setColor(QPalette::Window, Tema::Superficie);
        lateral->setPalette(pal);
        auto* l = new QVBoxLayout(lateral);
        l->setContentsMargins(10, 10, 10, 10);
        l->setSpacing(6);
        auto* logo = new QWidget;
        auto* ll = new QHBoxLayout(logo);
        ll->setContentsMargins(12, 16, 12, 20);
        ll->setSpacing(10);
        auto* marca = new QLabel;
        marca->setPixmap(QIcon(":/icone.png").pixmap(34, 34));
        marca->setFixedSize(34, 34);
        marca->setStyleSheet("background:transparent;");
        ll->addWidget(marca);
        auto* nomes = new QVBoxLayout;
        nomes->setSpacing(0);
        nomes->addWidget(rotulo("AutoTEC Plus", 17, Qt::white, QFont::Bold));
        nomes->addWidget(rotulo(QString("v%1").arg(VERSAO), 11, Tema::Secundaria));
        ll->addLayout(nomes);
        ll->addStretch();
        l->addWidget(logo);
        const QList<QPair<QString, QString>> itens = {{"Dashboard", Ic::Dashboard}, {"Ativação", Ic::VerifiedUser}, {"Softwares", Ic::Apps}, {"Atualizar Sistema", Ic::SystemUpdate}, {"Desempenho", Ic::Speed}};
        for (int i = 0; i < itens.size(); i++) {
            auto* b = new ItemMenu(itens[i].first, itens[i].second);
            connect(b, &QAbstractButton::clicked, this, [this, i] { navegar(i); });
            menu << b;
            l->addWidget(b);
        }
        l->addStretch();
        auto* divisor = new QFrame;
        divisor->setFixedHeight(1);
        divisor->setStyleSheet("background:#2a304d;border:none;");
        l->addWidget(divisor);
        pontoOcupado = rotulo("●", 10, Tema::Primaria);
        pontoOcupado->hide();
        statusLateral = rotulo("Sistema pronto", 12, Tema::Muted);
        auto* st = linhaH(8, {pontoOcupado, statusLateral});
        st->setContentsMargins(10, 10, 10, 10);
        l->addWidget(st);
        return lateral;
    }

    void navegar(int i) {
        paginaAtualIdx = i;
        for (int k = 0; k < 5; k++) {
            paginas[k]->setVisible(k == i && !consoleExpandido);
            menu[k]->setAtivo(k == i);
        }
        if (consoleExpandido) alternarConsole();
        if (i == 2) atualizarSoftwares();
        rolagem->verticalScrollBar()->setValue(0);
    }

    // ------------------------------------------------------------ páginas
    QWidget* coluna(std::initializer_list<QWidget*> filhos, int espaco = 16) {
        auto* w = new QWidget;
        auto* l = new QVBoxLayout(w);
        l->setContentsMargins(0, 0, 0, 0);
        l->setSpacing(espaco);
        for (auto* f : filhos) l->addWidget(f);
        return w;
    }

    Cartao* cartaoMetrica(const QString& t, const QString& glifo, const QColor& cor, QLabel*& valor, QLabel* sub, Barra*& barra) {
        auto* c = new Cartao;
        c->corpo()->addWidget(linhaH(8, {icone(glifo, 22, cor), rotulo(t, 14, Qt::white, QFont::DemiBold)}));
        c->corpo()->addWidget(valor = rotulo("0%", 26, cor, QFont::Bold));
        c->corpo()->addWidget(sub);
        c->corpo()->addWidget(barra = new Barra(cor));
        return c;
    }

    QWidget* cartoesAtivacao() {
        auto* w = new QWidget;
        auto* l = new QHBoxLayout(w);
        l->setContentsMargins(0, 0, 0, 0);
        l->setSpacing(16);
        auto fazer = [this](const QString& t, const QString& glifo, const QColor& cor, const QString& d, const QString& b, const QString& acao) {
            auto* c = new Cartao(20);
            c->corpo()->setSpacing(14);
            c->corpo()->addWidget(linhaH(10, {icone(glifo, 26, cor), rotulo(t, 18, Qt::white, QFont::Bold)}));
            c->corpo()->addWidget(rotulo(d, 12, Tema::Muted, QFont::Normal, true));
            auto* botao = new Pilula(b, Ic::CheckCircle, cor, {}, false, 40);
            connect(botao, &QAbstractButton::clicked, this, [this, acao] { pedirAcao(acao); });
            c->corpo()->addWidget(linhaH(0, {botao}));
            c->corpo()->addStretch();
            return c;
        };
        l->addWidget(fazer("Windows", Ic::Window, Tema::Primaria, "Ativação oficial da licença já instalada no computador (slmgr /ato), com verificação do status antes e depois.", "Verificar e Ativar Windows", "ativar_windows"), 1);
        l->addWidget(fazer("Microsoft Office", Ic::Article, Tema::Aviso, "Ativação do Office instalado pela ferramenta oficial ospp.vbs (/act), confirmando a licença com /dstatus.", "Ativar Pacote Office", "ativar_office"), 1);
        return w;
    }

    QWidget* paginaDashboard() {
        QColor corSelo = admin ? Tema::Sucesso : Tema::Aviso;
        auto* selo = new QFrame;
        selo->setObjectName("selo");
        selo->setStyleSheet(QString("QFrame#selo{background:#1c2036;border:1px solid %1;border-radius:15px;}").arg(corSelo.name()));
        auto* sl = new QHBoxLayout(selo);
        sl->setContentsMargins(12, 6, 12, 6);
        sl->setSpacing(6);
        sl->addWidget(icone(Ic::Shield, 16, corSelo));
        sl->addWidget(rotulo(admin ? "Administrador / Root" : "Usuário Padrão", 12, corSelo, QFont::DemiBold));
        auto* topo = new QWidget;
        auto* tl = new QHBoxLayout(topo);
        tl->setContentsMargins(0, 0, 0, 0);
        tl->addWidget(cabecalho("Painel de Controle", "Monitoramento em tempo real • " + soNome), 1);
        tl->addWidget(selo, 0, Qt::AlignTop);

        auto* metr = new QWidget;
        auto* ml = new QHBoxLayout(metr);
        ml->setContentsMargins(0, 0, 0, 0);
        ml->setSpacing(16);
        ramSub = rotulo("Calculando...", 11, Tema::Muted);
        discoSub = rotulo("Calculando...", 11, Tema::Muted);
        ml->addWidget(cartaoMetrica("Uso de CPU", Ic::Memory, Tema::Primaria, cpuValor, rotulo(QString("%1 núcleos lógicos").arg(nucleos), 11, Tema::Muted), cpuBarra), 1);
        ml->addWidget(cartaoMetrica("Memória RAM", Ic::Storage, Tema::Secundaria, ramValor, ramSub, ramBarra), 1);
        ml->addWidget(cartaoMetrica("Armazenamento", Ic::DiscFull, Tema::Aviso, discoValor, discoSub, discoBarra), 1);

        auto* rapidas = new QWidget;
        auto* fl = new FluxoLayout(12, 12);
        rapidas->setLayout(fl);
        auto botao = [this, fl](Pilula* p, std::function<void()> f) { connect(p, &QAbstractButton::clicked, this, f); fl->addWidget(p); };
        botao(new Pilula("Executar Script Completo", Ic::Play), [this] { pedirAcao("script_completo"); });
        botao(new Pilula("Atualizar Sistema", Ic::SystemUpdate, Tema::Secundaria), [this] { pedirAcao("atualizar_sistema"); });
        botao(new Pilula("Instalar Softwares", Ic::Apps, Tema::Primaria, {}, true), [this] { navegar(2); });
        botao(new Pilula("Ativar Windows", Ic::VerifiedUser, Tema::Primaria, {}, true), [this] { pedirAcao("ativar_windows"); });
        botao(new Pilula("Ativar Office", Ic::Description, Tema::Primaria, {}, true), [this] { pedirAcao("ativar_office"); });
        botao(new Pilula("Otimizar Desempenho", Ic::Speed, Tema::Primaria, {}, true), [this] { pedirAcao("desempenho_completo"); });

        return coluna({topo, metr, tituloSecao("Ações Rápidas", Ic::Bolt), rapidas, tituloSecao("Ativação do Windows e Office", Ic::VerifiedUser), cartoesAtivacao()});
    }

    QWidget* paginaAtivacao() {
        return coluna({cabecalho("Ativação de Licenças", "Gerencie a ativação do Windows e do pacote Microsoft Office."), cartoesAtivacao()});
    }

    QWidget* paginaSoftwares() {
        auto* marcar = new Pilula("Marcar todos", {}, Tema::Primaria, {}, true, 40);
        auto* limpar = new Pilula("Limpar", {}, Tema::Primaria, {}, true, 40);
        connect(marcar, &QAbstractButton::clicked, this, [this] { for (auto& p : PROGRAMAS) selecionados.insert(p.id); atualizarSoftwares(); });
        connect(limpar, &QAbstractButton::clicked, this, [this] { selecionados.clear(); atualizarSoftwares(); });
        auto* topo = new QWidget;
        auto* tl = new QHBoxLayout(topo);
        tl->setContentsMargins(0, 0, 0, 0);
        tl->addWidget(cabecalho("Instalação de Softwares", "Os mesmos programas do modo Terminal."), 1);
        tl->addWidget(linhaH(8, {marcar, limpar}, false), 0, Qt::AlignTop);

        auto* grade = new QWidget;
        auto* fl = new FluxoLayout(12, 12);
        grade->setLayout(fl);
        for (const auto& p : PROGRAMAS) {
            auto* cartao = new QPushButton;
            cartao->setCursor(Qt::PointingHandCursor);
            cartao->setFixedSize(330, 64);
            cartao->setStyleSheet(QString("QPushButton{background:%1;border:1px solid %2;border-radius:14px;}"
                                          "QPushButton:hover{background:#2c3150;}")
                                      .arg(Tema::Cartao.name(), Tema::Borda.name()));
            auto* cl = new QHBoxLayout(cartao);
            cl->setContentsMargins(12, 12, 12, 12);
            cl->setSpacing(10);
            auto* caixa = icone(Ic::CheckBoxVazio, 22, Tema::Muted);
            caixa->setAttribute(Qt::WA_TransparentForMouseEvents);
            caixasProgramas << caixa;
            cl->addWidget(caixa);
            auto* textos = new QVBoxLayout;
            textos->setSpacing(2);
            auto* nome = rotulo(p.nome, 15, Qt::white, QFont::Bold);
            auto* desc = rotulo(WINDOWS ? p.win : p.lin, 12, Tema::Muted);
            nome->setAttribute(Qt::WA_TransparentForMouseEvents);
            desc->setAttribute(Qt::WA_TransparentForMouseEvents);
            textos->addWidget(nome);
            textos->addWidget(desc);
            cl->addLayout(textos, 1);
            auto* c = chip("instalado", Tema::Sucesso);
            c->setAttribute(Qt::WA_TransparentForMouseEvents);
            chipsInstalado << c;
            cl->addWidget(c);
            QString id = p.id;
            connect(cartao, &QPushButton::clicked, this, [this, id] {
                if (selecionados.contains(id)) selecionados.remove(id); else selecionados.insert(id);
                atualizarSoftwares();
            });
            fl->addWidget(cartao);
        }
        auto* sel = new Pilula("Instalar Selecionados", Ic::Download, Tema::Sucesso);
        auto* todos = new Pilula("Instalar Todos", Ic::DownloadOffline, Tema::Primaria, {}, true);
        connect(sel, &QAbstractButton::clicked, this, [this] {
            QStringList ids;
            for (auto& p : PROGRAMAS) if (selecionados.contains(p.id)) ids << p.id;
            instalar(ids);
        });
        connect(todos, &QAbstractButton::clicked, this, [this] {
            QStringList ids;
            for (auto& p : PROGRAMAS) ids << p.id;
            instalar(ids);
        });
        return coluna({topo, grade, linhaH(12, {sel, todos})});
    }

    void atualizarSoftwares() {
        for (int i = 0; i < PROGRAMAS.size(); i++) {
            bool m = selecionados.contains(PROGRAMAS[i].id);
            pintarIcone(caixasProgramas[i], m ? Ic::CheckBox : Ic::CheckBoxVazio, m ? Tema::Primaria : Tema::Muted);
            chipsInstalado[i]->setVisible(instalados.contains(PROGRAMAS[i].id));
        }
    }

    QWidget* paginaAtualizar() {
        auto* c = new Cartao(22);
        c->corpo()->setSpacing(14);
        c->corpo()->addWidget(linhaH(10, {icone(Ic::SystemUpdate, 28, Tema::Primaria), rotulo(QString("Atualização completa (%1)").arg(WINDOWS ? "Windows" : "Linux"), 18, Qt::white, QFont::Bold)}));
        c->corpo()->addWidget(rotulo("Acompanhe a porcentagem, a atualização atual e o tempo no painel de progresso. Se alguma etapa demorar demais, use \"Pular etapa\".", 13, Tema::Muted, QFont::Normal, true));
        auto* b = new Pilula("Iniciar Atualização Completa", Ic::Rocket, Tema::Primaria, {}, false, 48);
        connect(b, &QAbstractButton::clicked, this, [this] { pedirAcao("atualizar_sistema"); });
        c->corpo()->addWidget(linhaH(0, {b}));
        return coluna({cabecalho("Atualizar Sistema", WINDOWS ? "Windows Update (API nativa, uma atualização por vez, com progresso) + Winget para os aplicativos."
                                                               : "Gerenciador nativo (APT / Pacman / DNF / Zypper) + Flatpak, com a saída ao vivo."), c});
    }

    QWidget* paginaDesempenho() {
        auto* w = new QWidget;
        auto* l = new QHBoxLayout(w);
        l->setContentsMargins(0, 0, 0, 0);
        l->setSpacing(14);
        struct Op { QString t, d, i, k; bool p; };
        const QList<Op> ops = {
            {"Aplicar todas as configurações", "Desativa serviços desnecessários e ajusta a aparência para melhor desempenho.", Ic::Speed, "desempenho_completo", true},
            {"Desativar serviços do Windows", "Ajusta SysMain (Superfetch), preservando o Windows Update.", Ic::Services, "desativar_servicos", false},
            {"Configurar aparência", "Aplica o ajuste de melhor desempenho nas Opções de Desempenho do Windows.", Ic::Palette, "aparencia", false},
        };
        for (const auto& o : ops) {
            auto* c = new Cartao;
            c->corpo()->setSpacing(12);
            auto* t = rotulo(o.t, 16, Qt::white, QFont::Bold, true);
            auto* cab = new QWidget;
            auto* cl = new QHBoxLayout(cab);
            cl->setContentsMargins(0, 0, 0, 0);
            cl->setSpacing(8);
            cl->addWidget(icone(o.i, 20, o.p ? Tema::Primaria : Tema::Muted), 0, Qt::AlignTop);
            cl->addWidget(t, 1);
            c->corpo()->addWidget(cab);
            c->corpo()->addWidget(rotulo(o.d, 12, Tema::Muted, QFont::Normal, true));
            auto* b = new Pilula("Executar", {}, o.p ? Tema::Primaria : QColor("#323856"), o.p ? Tema::TextoEscuro : QColor(Qt::white), false, 40);
            QString k = o.k;
            connect(b, &QAbstractButton::clicked, this, [this, k] { pedirAcao(k); });
            c->corpo()->addWidget(linhaH(0, {b}));
            c->corpo()->addStretch();
            l->addWidget(c, 1);
        }
        return coluna({cabecalho("Otimização e Desempenho", "As mesmas opções do menu \"Configurações de desempenho\" do modo Terminal."), w});
    }

    // ------------------------------------------------------------ console
    Cartao* montarConsole() {
        auto* c = new Cartao(12);
        c->corpo()->setSpacing(6);
        auto* limpar = new BotaoIcone(Ic::Delete);
        botaoExpandir = new BotaoIcone(Ic::OpenFull);
        connect(limpar, &QAbstractButton::clicked, this, [this] { console->clear(); });
        connect(botaoExpandir, &QAbstractButton::clicked, this, [this] { alternarConsole(); });
        auto* cab = new QWidget;
        auto* hl = new QHBoxLayout(cab);
        hl->setContentsMargins(0, 0, 0, 0);
        hl->setSpacing(8);
        hl->addWidget(icone(Ic::Terminal, 18, Tema::Primaria));
        hl->addWidget(rotulo("Console (igual ao modo Terminal)", 14, Qt::white, QFont::DemiBold), 1);
        hl->addWidget(limpar);
        hl->addWidget(botaoExpandir);
        c->corpo()->addWidget(cab);
        console = new QPlainTextEdit;
        console->setReadOnly(true);
        console->setUndoRedoEnabled(false);
        console->setLineWrapMode(QPlainTextEdit::NoWrap);
        console->document()->setMaximumBlockCount(2500);
        QFont mono(Tema::familiaMono);
        mono.setStyleHint(QFont::Monospace);
        mono.setPixelSize(13);
        console->setFont(mono);
        console->setStyleSheet(
            "QPlainTextEdit{background:#0C0C0C;color:#CCCCCC;border:1px solid #2a304d;border-radius:10px;padding:6px 10px;"
            "selection-background-color:#264f78;}"
            "QScrollBar:vertical{background:transparent;width:8px;}"
            "QScrollBar::handle:vertical{background:#3a3f5c;border-radius:4px;min-height:30px;}"
            "QScrollBar::add-line,QScrollBar::sub-line{height:0;}"
            "QScrollBar:horizontal{height:0;}");
        c->corpo()->addWidget(console, 1);
        c->setFixedHeight(392);
        return c;
    }

    static QColor corAnsi(int n, bool& ok) {
        static const QMap<int, QString> cores = {{30, "#0C0C0C"}, {31, "#E74856"}, {32, "#16C60C"}, {33, "#C19C00"}, {34, "#3B78FF"},
            {35, "#B4009E"}, {36, "#3A96DD"}, {37, "#CCCCCC"}, {90, "#767676"}, {91, "#E74856"}, {92, "#16C60C"}, {93, "#F9F1A5"},
            {94, "#3B78FF"}, {95, "#B4009E"}, {96, "#61D6D6"}, {97, "#F2F2F2"}};
        ok = cores.contains(n);
        return ok ? QColor(cores.value(n)) : QColor();
    }

    void adicionarLinha(const QString& texto) {
        auto* barra = console->verticalScrollBar();
        QTextCursor cur(console->document());
        cur.movePosition(QTextCursor::End);
        if (!console->document()->isEmpty()) cur.insertBlock();
        QTextCharFormat fmt;
        const QColor padrao("#CCCCCC");
        fmt.setForeground(padrao);
        QString atual;
        auto fechar = [&] { if (!atual.isEmpty()) { cur.insertText(atual, fmt); atual.clear(); } };
        for (int i = 0; i < texto.size(); i++) {
            QChar c = texto[i];
            if (c == '\x1b' && i + 1 < texto.size() && texto[i + 1] == '[') {
                int j = i + 2;
                while (j < texto.size() && !texto[j].isLetter()) j++;
                if (j < texto.size() && texto[j] == 'm') {
                    fechar();
                    for (const QString& p : texto.mid(i + 2, j - i - 2).split(';')) {
                        int n = p.toInt();
                        bool ok = false;
                        QColor nova = corAnsi(n, ok);
                        if (n == 0 || n == 39) fmt.setForeground(padrao);
                        else if (ok) fmt.setForeground(nova);
                    }
                }
                i = j;
            } else if (c == '\t') {
                atual += "    ";
            } else if (c >= ' ') {
                atual += c;
            }
        }
        fechar();
        barra->setValue(barra->maximum());
    }

    void alternarConsole() {
        consoleExpandido = !consoleExpandido;
        for (int k = 0; k < 5; k++) paginas[k]->setVisible(!consoleExpandido && k == paginaAtualIdx);
        int progresso = painelProgresso->isVisible() ? painelProgresso->height() + 16 : 0;
        consoleCartao->setFixedHeight(consoleExpandido ? qMax(320, rolagem->viewport()->height() - 4 - progresso) : 392);
        botaoExpandir->setText(consoleExpandido ? Ic::CloseFull : Ic::OpenFull);
        rolagem->verticalScrollBar()->setValue(0);
        console->verticalScrollBar()->setValue(console->verticalScrollBar()->maximum());
    }


    // ------------------------------------------------------------ progresso
    Cartao* montarProgresso() {
        auto* c = new Cartao(16);
        c->corpo()->setSpacing(6);
        progTitulo = rotulo("", 15, Qt::white, QFont::Bold);
        progChip = chip("EM ANDAMENTO", Tema::Primaria);
        botaoPular = new Pilula("Pular etapa", Ic::SkipNext, Tema::Primaria, {}, true, 40);
        botaoCancelar = new Pilula("Cancelar", Ic::Stop, Tema::Erro, Qt::white, false, 40);
        connect(botaoPular, &QAbstractButton::clicked, this, [this] { enviar("pular"); });
        connect(botaoCancelar, &QAbstractButton::clicked, this, [this] { enviar("cancelar"); });
        auto* topo = new QWidget;
        auto* tl = new QHBoxLayout(topo);
        tl->setContentsMargins(0, 0, 0, 0);
        tl->setSpacing(10);
        tl->addWidget(icone(Ic::Autorenew, 20, Tema::Primaria));
        tl->addWidget(progTitulo);
        tl->addWidget(progChip);
        tl->addStretch();
        tl->addWidget(botaoPular);
        tl->addWidget(botaoCancelar);
        c->corpo()->addWidget(topo);
        progPct = rotulo("", 22, Tema::VerdeBarra, QFont::Bold);
        progPct->setFixedWidth(80);
        progBarra = new Barra(Tema::VerdeBarra, 10, 5);
        auto* barra = new QWidget;
        auto* bl = new QHBoxLayout(barra);
        bl->setContentsMargins(0, 0, 0, 0);
        bl->setSpacing(12);
        bl->addWidget(progPct);
        bl->addWidget(progBarra, 1);
        c->corpo()->addWidget(barra);
        c->corpo()->addWidget(progCaminho = rotulo("", 13, Qt::white, QFont::Normal, true));
        c->corpo()->addWidget(progDetalhe = rotulo("", 12, Tema::Muted, QFont::Normal, true));
        c->corpo()->addWidget(progTempos = rotulo("", 12, Tema::Muted, QFont::Normal, true));
        c->hide();
        return c;
    }

    void status(const QStringList& p) {
        // estado|pct|caminho|detalhe|total|etapa|sem_atividade|titulo
        double pct = p[1].isEmpty() ? -1 : p[1].toDouble();
        progPct->setText(pct < 0 ? "..." : QString("%1%").arg(qRound(pct)));
        progBarra->setValor(pct < 0 ? -1 : pct / 100);
        progCaminho->setText(p[2].isEmpty() ? "Preparando..." : p[2]);
        progDetalhe->setText(p[3]);
        progDetalhe->setVisible(!p[3].isEmpty());
        double parado = p[6].toDouble();
        QString t = QString("Tempo total: %1   •   Nesta etapa: %2   •   ").arg(tempo(p[4].toDouble()), tempo(p[5].toDouble()));
        if (parado >= 30) {
            t += QString("Sem nova saída há %1 — o processo continua rodando; se quiser seguir sem esta etapa, use \"Pular etapa\".").arg(tempo(parado));
            progTempos->setStyleSheet(QString("color:%1;background:transparent;").arg(Tema::Aviso.name()));
        } else {
            t += "Atividade recente ✓";
            progTempos->setStyleSheet(QString("color:%1;background:transparent;").arg(Tema::Muted.name()));
        }
        progTempos->setText(t);
    }

    void finalizar(const QString& estado, const QString& mensagem, double duracao) {
        processo = nullptr;
        ocupado(false);
        QString r = estado == "concluido" ? "CONCLUÍDO" : estado == "aviso" ? "CONCLUÍDO COM FALHAS" : estado == "cancelado" ? "CANCELADO" : "ERRO";
        QColor cor = estado == "concluido" ? Tema::Sucesso : estado == "erro" ? Tema::Erro : Tema::Aviso;
        pintarChip(progChip, r, cor);
        botaoPular->hide();
        botaoCancelar->hide();
        bool cheio = estado == "concluido" || estado == "aviso";
        progPct->setText(cheio ? "100%" : "0%");
        progBarra->setCor(estado == "erro" ? Tema::Erro : (estado == "cancelado" || estado == "aviso") ? Tema::Aviso : Tema::VerdeBarra);
        progBarra->setValor(cheio ? 1 : 0);
        QString padrao = estado == "concluido" ? "Tarefa finalizada." : estado == "cancelado" ? "Tarefa cancelada." : estado == "aviso" ? "Tarefa finalizada com falhas em alguma etapa." : "A tarefa terminou com erro.";
        progCaminho->setText(mensagem.isEmpty() ? padrao : mensagem);
        progDetalhe->setText("Veja os detalhes no console.");
        progDetalhe->show();
        progTempos->setText("Duração: " + tempo(duracao));
        progTempos->setStyleSheet(QString("color:%1;background:transparent;").arg(Tema::Muted.name()));
    }

    void ocupado(bool sim) {
        statusLateral->setText(sim ? "Executando tarefa..." : "Sistema pronto");
        pontoOcupado->setVisible(sim);
        if (sim) pulso.start(); else pulso.stop();
    }

    // ------------------------------------------------------------ ações
    void instalar(const QStringList& ids) {
        if (ids.isEmpty()) { avisar("Selecione pelo menos um software.", Tema::Aviso); return; }
        pedirAcao("instalar_softwares", ids.join(","));
    }

    void pedirAcao(const QString& acao, const QString& apps = {}) {
        if (processo) { avisar("Já existe uma tarefa em andamento. Pule ou cancele antes de iniciar outra.", Tema::Aviso); return; }
        bool soWindows = acao != "instalar_softwares" && acao != "atualizar_sistema";
        if (soWindows && !WINDOWS) {
            adicionarLinha(QString("\x1b[33m⚠ '%1' depende de recursos exclusivos do Windows.\x1b[0m").arg(titulo(acao)));
            avisar("Recurso exclusivo do Windows", Tema::Aviso);
            return;
        }
        if (acao == "script_completo" || acao == "instalar_softwares" || acao == "atualizar_sistema" || acao == "desempenho_completo") {
            acaoPendente = acao;
            appsPendentes = apps;
            mostrarDialogoPerfil();
        } else {
            iniciar(acao, "equilibrado", apps);
        }
    }

    void mostrarDialogoPerfil() {
        qDeleteAll(camadaDialogo->findChildren<QWidget*>(QString(), Qt::FindDirectChildrenOnly));
        delete camadaDialogo->layout();
        auto* card = new QFrame(camadaDialogo);
        card->setObjectName("dlg");
        card->setStyleSheet("QFrame#dlg{background:#2b2a33;border-radius:28px;}");
        card->setFixedWidth(420);
        auto* l = new QVBoxLayout(card);
        l->setContentsMargins(24, 24, 24, 24);
        l->setSpacing(12);
        l->addWidget(linhaH(10, {icone(Ic::Tune, 24, Tema::Primaria), rotulo("Escolha o modo de execução", 22, Qt::white)}));
        l->addWidget(rotulo("O modo recomendado é apenas uma sugestão.", 14, QColor("#c9c5d0")));
        struct P { QString id, nome, desc, ic; };
        const QList<P> perfis = {{"economico", "Econômico", "2 tarefas de software ao mesmo tempo", Ic::Eco},
                                 {"equilibrado", "Equilibrado", "3 tarefas de software ao mesmo tempo", Ic::Balance},
                                 {"turbo", "Turbo", "6 tarefas de software ao mesmo tempo", Ic::Fire},
                                 {"automatico", "Automático", "Adapta-se ao uso de CPU e memória", Ic::AutoMode}};
        for (const auto& p : perfis) {
            bool rec = p.id == recomendado;
            auto* op = new QPushButton;
            op->setCursor(Qt::PointingHandCursor);
            op->setFixedHeight(56);
            op->setStyleSheet(QString("QPushButton{background:rgba(255,255,255,8);border:1px solid %1;border-radius:14px;}"
                                      "QPushButton:hover{background:rgba(255,255,255,20);}QPushButton:pressed{background:rgba(255,255,255,38);}")
                                  .arg(rec ? Tema::Primaria.name() : "rgba(255,255,255,18)"));
            auto* ol = new QHBoxLayout(op);
            ol->setContentsMargins(14, 0, 14, 0);
            ol->setSpacing(12);
            auto* ic = icone(p.ic, 22, rec ? Tema::Primaria : Tema::ContornoTexto);
            ic->setAttribute(Qt::WA_TransparentForMouseEvents);
            ol->addWidget(ic);
            auto* txt = new QVBoxLayout;
            txt->setSpacing(0);
            auto* n = rotulo(p.nome + (rec ? " — recomendado" : ""), 14, Qt::white, QFont::DemiBold);
            auto* d = rotulo(p.desc, 12, Tema::Muted);
            n->setAttribute(Qt::WA_TransparentForMouseEvents);
            d->setAttribute(Qt::WA_TransparentForMouseEvents);
            txt->addWidget(n);
            txt->addWidget(d);
            ol->addLayout(txt, 1);
            QString id = p.id;
            connect(op, &QPushButton::clicked, this, [this, id] {
                camadaDialogo->hide();
                iniciar(acaoPendente, id, appsPendentes);
            });
            l->addWidget(op);
        }
        auto* voltar = new Pilula("Voltar", {}, QColor(0, 0, 0, 0), Tema::ContornoTexto, true, 40);
        voltar->setStyleSheet("");
        connect(voltar, &QAbstractButton::clicked, this, [this] { camadaDialogo->hide(); });
        auto* vl = new QHBoxLayout;
        vl->addStretch();
        vl->addWidget(voltar);
        l->addLayout(vl);
        auto* sombra = new QGraphicsDropShadowEffect(card);
        sombra->setBlurRadius(24);
        sombra->setColor(QColor(0, 0, 0, 150));
        sombra->setOffset(0, 4);
        card->setGraphicsEffect(sombra);
        auto* cl = new QGridLayout(camadaDialogo);
        cl->addWidget(card, 0, 0, Qt::AlignCenter);
        camadaDialogo->setGeometry(rect());
        camadaDialogo->show();
        camadaDialogo->raise();
    }

    void montarCamadas() {
        camadaDialogo = new Camada(this);
        camadaDialogo->hide();
        aviso = new QLabel(this);
        aviso->setFont(Tema::fonte(14));
        aviso->setAlignment(Qt::AlignCenter);
        aviso->setAttribute(Qt::WA_TransparentForMouseEvents);
        avisoEfeito = new QGraphicsOpacityEffect(aviso);
        avisoEfeito->setOpacity(0);
        aviso->setGraphicsEffect(avisoEfeito);
        aviso->hide();
    }

    void posicionarAviso() {
        if (!aviso) return;
        aviso->adjustSize();
        int w = qMin(width() - 40, qMax(360, aviso->sizeHint().width() + 40));
        aviso->setGeometry((width() - w) / 2, height() - 64, w, 48);
    }

    void avisar(const QString& texto, const QColor& cor) {
        int g = ++geracaoAviso;
        aviso->setText(texto);
        aviso->setStyleSheet(QString("color:white;background:%1;border-radius:8px;padding:0 20px;").arg(cor.name()));
        posicionarAviso();
        aviso->show();
        aviso->raise();
        auto* a = new QPropertyAnimation(avisoEfeito, "opacity", this);
        a->setDuration(250);
        a->setStartValue(avisoEfeito->opacity());
        a->setEndValue(1.0);
        a->start(QAbstractAnimation::DeleteWhenStopped);
        QTimer::singleShot(2500, this, [this, g] {
            if (g != geracaoAviso) return;
            auto* b = new QPropertyAnimation(avisoEfeito, "opacity", this);
            b->setDuration(250);
            b->setStartValue(avisoEfeito->opacity());
            b->setEndValue(0.0);
            connect(b, &QPropertyAnimation::finished, aviso, &QLabel::hide);
            b->start(QAbstractAnimation::DeleteWhenStopped);
        });
    }

    void iniciar(const QString& acao, const QString& perfil, const QString& apps) {
        auto* p = new QProcess(this);
        QStringList args = {acao, perfil};
        if (!apps.isEmpty()) args << apps;
        auto* buffer = new QByteArray;
        bool* terminou = new bool(false);
        bool atualizaInstalados = acao == "instalar_softwares" || acao == "script_completo";
        p->setProcessChannelMode(QProcess::MergedChannels);
        connect(p, &QProcess::readyReadStandardOutput, this, [this, p, buffer, terminou] {
            *buffer += p->readAllStandardOutput();
            int pos;
            while ((pos = buffer->indexOf('\n')) >= 0) {
                QString linha = QString::fromUtf8(buffer->left(pos));
                buffer->remove(0, pos + 1);
                if (linha.endsWith('\r')) linha.chop(1);
                if (linha.startsWith("@@STATUS|")) {
                    auto c = linha.mid(9).split('|');
                    if (c.size() >= 7 && processo == p) status(c);
                } else if (linha.startsWith("@@DONE|")) {
                    *terminou = true;
                    auto c = linha.mid(7).split('|');
                    finalizar(c.value(0, "erro"), c.value(1), c.value(2).toDouble());
                } else {
                    adicionarLinha(linha);
                }
            }
        });
        connect(p, &QProcess::finished, this, [this, p, buffer, terminou, atualizaInstalados](int, QProcess::ExitStatus) {
            if (!buffer->isEmpty()) adicionarLinha(QString::fromUtf8(*buffer));
            if (!*terminou && processo == p) finalizar("erro", "O motor terminou sem concluir a tarefa.", 0);
            if (atualizaInstalados) { carregarInfo(); atualizarSoftwares(); }
            delete buffer;
            delete terminou;
            p->deleteLater();
        });
        p->start(caminhoMotor(), args);
        if (!p->waitForStarted(5000)) {
            adicionarLinha("\x1b[31m✗ Não foi possível iniciar o motor.\x1b[0m");
            return;
        }
        processo = p;
        ocupado(true);
        painelProgresso->show();
        progTitulo->setText(titulo(acao));
        pintarChip(progChip, "EM ANDAMENTO", Tema::Primaria);
        botaoPular->show();
        botaoCancelar->show();
        progBarra->setCor(Tema::VerdeBarra);
        progPct->setText("...");
        progBarra->setValor(-1);
        progCaminho->setText("Preparando...");
        progDetalhe->hide();
        progTempos->setText("");
    }

    void enviar(const QString& comando) {
        if (!processo || processo->state() != QProcess::Running) { avisar("Nenhuma tarefa em andamento.", Tema::Aviso); return; }
        processo->write((comando + "\n").toUtf8());
    }

};

/// Esconde a janela preta do terminal quando a interface gráfica abre (ela já
/// tem o console dentro). Só se a janela foi aberta para este programa (ou para
/// o lançador do .exe único), e não um CMD em que o usuário digitou o comando.
static void ocultarConsole() {
#ifdef Q_OS_WIN
    HWND janela = GetConsoleWindow();
    DWORD lista[8];
    DWORD total = GetConsoleProcessList(lista, 8);
    DWORD limite = qEnvironmentVariableIsSet("AUTOTEC_CPP_LAUNCHER") ? 2 : 1;
    if (janela && total > 0 && total <= limite) {
        ShowWindow(janela, SW_MINIMIZE);  // Windows Terminal
        ShowWindow(janela, SW_HIDE);      // console clássico
    }
#endif
}

#ifndef Q_OS_WIN
/// Linux: reabre como root pelo pkexec (igual à versão Python). No AppImage o
/// root não enxerga a montagem FUSE do usuário: reabre o próprio .AppImage
/// extraindo para a pasta temporária.
static bool reabrirComoRoot(const QStringList& argumentos, int& codigo) {
    QString programa = QStandardPaths::findExecutable("pkexec");
    bool sudo = programa.isEmpty();
    if (sudo) programa = QStandardPaths::findExecutable("sudo");
    if (programa.isEmpty()) return false;
    const QString appimage = qEnvironmentVariable("APPIMAGE");
    const bool ehAppImage = !appimage.isEmpty() && QFileInfo(appimage).isFile();
    char caminho[4096] = {0};
    ssize_t n = readlink("/proc/self/exe", caminho, sizeof(caminho) - 1);
    const QString exe = ehAppImage ? appimage : QString::fromLocal8Bit(caminho, n > 0 ? int(n) : 0);
    QStringList args;
    if (sudo) args << "--";
    args << "env";
    const QString casa = qEnvironmentVariable("HOME");
    args << "DISPLAY=" + qEnvironmentVariable("DISPLAY", ":0");
    args << "XAUTHORITY=" + qEnvironmentVariable("XAUTHORITY", casa + "/.Xauthority");
    args << "GDK_BACKEND=x11" << "NO_AT_BRIDGE=1" << "AUTOTEC_SEM_ELEVAR=1";
    for (const char* v : {"LANG", "LC_ALL", "TERM", "COLORTERM"})
        if (qEnvironmentVariableIsSet(v)) args << QString("%1=%2").arg(v, qEnvironmentVariable(v));
    if (ehAppImage) args << "APPIMAGE_EXTRACT_AND_RUN=1";
    args << exe << argumentos;
    QProcess p;
    p.setProcessChannelMode(QProcess::ForwardedChannels);
    p.setInputChannelMode(QProcess::ForwardedInputChannel);
    p.start(programa, args);
    if (!p.waitForStarted()) return false;
    p.waitForFinished(-1);
    codigo = p.exitCode();
    return true;
}
#endif

int main(int argc, char** argv) {
    QStringList argumentos;
    for (int i = 1; i < argc; i++) argumentos << QString::fromLocal8Bit(argv[i]);
    if (argumentos.contains("--version")) { std::cout << VERSAO << "\n"; return 0; }
#ifdef Q_OS_WIN
    if (!ehAdmin()) {
        // Sempre como Administrador (igual à versão Python)
        wchar_t exe[MAX_PATH];
        GetModuleFileNameW(nullptr, exe, MAX_PATH);
        std::wstring params = argumentos.join(' ').toStdWString();
        auto r = reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr, L"runas", exe, params.c_str(), nullptr, SW_SHOW));
        return r > 32 ? 0 : 1;
    }
#else
    if (geteuid() != 0 && qEnvironmentVariableIsEmpty("AUTOTEC_SEM_ELEVAR")) {
        int codigo = 0;
        QCoreApplication elevacao(argc, argv);
        if (reabrirComoRoot(argumentos, codigo)) return codigo;
    }
#endif
    if (argumentos.contains("--terminal")) {
        // Sem janela: funciona até sem tela gráfica (SSH, TTY)
        QCoreApplication core(argc, argv);
        return rodarTerminal();
    }
    QApplication a(argc, argv);
    QFontDatabase::addApplicationFont(":/fontes/AutoTEC-Icons.ttf");
    Tema::familiaMono = WINDOWS ? "Consolas" : "DejaVu Sans Mono";
    a.setWindowIcon(QIcon(":/icone.png"));
    a.setStyle(QStyleFactory::create("Fusion"));

    bool terminal = false;
    Painel* painel = nullptr;
    Inicio* inicio = nullptr;
    auto abrirPainel = [&] {
        painel = new Painel;
        painel->setAttribute(Qt::WA_DeleteOnClose);
        painel->showMaximized();  // Já abre maximizada (como a versão Python)
        ocultarConsole();         // A interface já tem o console dentro
    };
    if (a.arguments().contains("--gui")) {
        abrirPainel();
    } else {
        inicio = new Inicio;
        inicio->aoEscolherInterface = [&] { abrirPainel(); inicio->close(); };
        inicio->aoEscolherTerminal = [&] { terminal = true; inicio->close(); };
        inicio->show();
    }
    int r = a.exec();
    if (terminal) return rodarTerminal();
    return r;
}
