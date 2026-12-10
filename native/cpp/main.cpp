#include <QtWidgets>
#include <QProcess>
#include <QTimer>
#include <QFileInfo>
#include <QPropertyAnimation>
#include <iostream>
#include <functional>
#ifdef Q_OS_WIN
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#endif

// Tema único v5.1.0 (idêntico ao Python/Flet): fundo #0B1220, painel #0F172A,
// destaque #00D2FF, texto #E6EDF7, muted #8FA3BF, borda #22314F, raio 14px.
static QString enginePath(){
#ifdef Q_OS_WIN
    return QCoreApplication::applicationDirPath()+"/autotec-engine.exe";
#else
    return QCoreApplication::applicationDirPath()+"/autotec-engine";
#endif
}

class Dashboard:public QWidget{
    QStringList ids={"reader","chrome","firefox","winrar","vlc","office"};
    QStringList profiles={"economico","equilibrado","turbo","automatico"};
    QCheckBox* checks[6]; QComboBox* mode; QLabel *heading,*metrics,*recommend,*status;
    QProgressBar *progress,*modalProgress; QPlainTextEdit* log; QStackedWidget* stack;
    QProcess *process,*met; QByteArray buffer;
    QVector<QPushButton*> navButtons; QDialog* modal; QLabel* modalStatus; QPropertyAnimation* anim;
    QTimer* metTimer; QDateTime lastMet;
    QPushButton* button(const QString& name, QBoxLayout* l, std::function<void()> fn){auto b=new QPushButton(name);l->addWidget(b);connect(b,&QPushButton::clicked,this,[fn]{fn();});return b;}
    void append(const QString& line){
        if(line.startsWith("@@PROGRESS|")){auto x=line.split('|');if(x.size()>=3){int v=x[1].toInt();anim->stop();anim->setStartValue(progress->value());anim->setEndValue(v);anim->start();status->setText(x[2]);if(modalStatus)modalStatus->setText(x[2]);}}
        else if(line.startsWith("@@STATUS|")){status->setText(line.mid(9));if(modalStatus)modalStatus->setText(line.mid(9));}
        else if(line.startsWith("@@DONE|")){status->setText("Concluído: "+line.mid(7));progress->setValue(100);if(modal)modal->hide();}
        else if(line.startsWith("@@ERROR|")){status->setText("Erro: "+line.mid(8));if(modal)modal->hide();}
        else log->appendPlainText(line);
    }
    void consume(){buffer+=process->readAllStandardOutput();int p;while((p=buffer.indexOf('\n'))>=0){append(QString::fromUtf8(buffer.left(p)).trimmed());buffer.remove(0,p+1);}}
    void send(const QString& cmd){if(process->state()==QProcess::Running){process->write((cmd+"\n").toUtf8());process->flush();}}
    void openTerminal(){
#ifdef Q_OS_WIN
        QProcess::startDetached(enginePath(),{"--terminal"});
#else
        QProcess::startDetached("x-terminal-emulator",{"-e",enginePath(),"--terminal"});
#endif
    }
    void refreshMetrics(){
        if(lastMet.isValid()&&lastMet.secsTo(QDateTime::currentDateTime())<5)return; lastMet=QDateTime::currentDateTime();
        if(met->state()==QProcess::Running)return;
        met->start(enginePath(),{"--metrics"});
    }
    void run(const QString& id){ if(id=="__terminal__"){openTerminal();return;}
        if(process->state()!=QProcess::NotRunning){status->setText("Já existe uma ação em andamento");return;}
        if(mode->currentIndex()<0){status->setText("Escolha o modo de execução");return;}
        QStringList selected=ids;
        if(id=="instalar_softwares"){selected.clear();for(int i=0;i<6;i++)if(checks[i]->isChecked())selected<<ids[i];}
        status->setText("Executando..."); progress->setValue(0);
        if(modalStatus)modalStatus->setText("Executando "+id+"…");
        if(modalProgress)modalProgress->setValue(0);
        if(modal)modal->show();
        process->start(enginePath(),{id,profiles[mode->currentIndex()],selected.join(",")});
    }
    QWidget* page(const QList<QPair<QString,QString>>& items){
        auto w=new QWidget;auto l=new QVBoxLayout(w);l->setContentsMargins(0,0,0,0);l->setSpacing(12);
        for(auto&it:items)button(it.first,l,[this,id=it.second]{run(id);});
        return w;
    }
public:
    Dashboard():QWidget(){
        setWindowTitle("AutoTEC Plus v5.1.0 — C++"); resize(1200,800); setMinimumSize(800,560);
        setStyleSheet("QWidget{background:#0B1220;color:#E6EDF7;font-size:14px;}"
            "QPushButton{background:#16213D;color:#E6EDF7;border:1px solid #22314F;border-radius:10px;padding:10px 14px;}"
            "QPushButton:hover{background:#1E3A5F;color:#00D2FF;}"
            "QPushButton[selected='true']{background:#1E3A5F;color:#00D2FF;border:1px solid #00D2FF;}"
            "QComboBox{background:#16213D;color:#E6EDF7;border:1px solid #22314F;border-radius:10px;padding:8px;}"
            "QCheckBox{color:#E6EDF7;spacing:8px;}"
            "QProgressBar{background:#16213D;border:1px solid #22314F;border-radius:5px;height:10px;text-align:center;}"
            "QProgressBar::chunk{background:#00D2FF;border-radius:5px;}"
            "QPlainTextEdit{background:#0B1220;color:#E6EDF7;border:1px solid #22314F;border-radius:14px;padding:12px;font-family:Consolas,monospace;}"
            "QDialog{background:#0F172A;border:1px solid #00D2FF;border-radius:14px;}"
            "QMessageBox{background:#0F172A;color:#E6EDF7;}");
        auto* root=new QHBoxLayout(this);root->setContentsMargins(16,16,16,16);root->setSpacing(16);
        auto* sidebar=new QWidget;sidebar->setFixedWidth(224);
        sidebar->setStyleSheet("QWidget{background:#0F172A;border:1px solid #22314F;border-radius:14px;}");
        auto* side=new QVBoxLayout(sidebar);side->setContentsMargins(16,16,16,16);side->setSpacing(12);
        auto* title=new QLabel("⚡ AutoTEC Plus");title->setStyleSheet("color:#00D2FF;font-size:22px;font-weight:bold;background:transparent;border:none;");side->addWidget(title);
        auto* ver=new QLabel("v5.1.0 • C++");ver->setStyleSheet("color:#8FA3BF;background:transparent;border:none;");side->addWidget(ver);
        QStringList navNames={"▦ Painel de Controle","⬇ Instalação de Softwares","⟳ Atualizar Sistema","⚿ Ativação de Licenças","⚡ Otimização e Desempenho"};
        for(int i=0;i<navNames.size();i++){auto b=new QPushButton(navNames[i]);navButtons<<b;side->addWidget(b);int idx=i;connect(b,&QPushButton::clicked,this,[this,idx]{stack->setCurrentIndex(idx);heading->setText(QStringList{"Painel de Controle","Instalação de Softwares","Atualizar Sistema","Ativação de Licenças","Otimização e Desempenho"}[idx]);for(int j=0;j<navButtons.size();j++){navButtons[j]->setProperty("selected",j==idx);navButtons[j]->style()->unpolish(navButtons[j]);navButtons[j]->style()->polish(navButtons[j]);}});}
        button("⌨ Terminal / CMD",side,[this]{openTerminal();});
        side->addStretch();
        auto* foot=new QLabel("Tema único v5.1.0\nPainel • Console • Ativação");foot->setStyleSheet("color:#8FA3BF;background:transparent;border:none;");foot->setWordWrap(true);side->addWidget(foot);
        root->addWidget(sidebar);
        auto* mainW=new QWidget;auto* main=new QVBoxLayout(mainW);main->setContentsMargins(4,4,4,4);main->setSpacing(12);
        heading=new QLabel("Painel de Controle");heading->setStyleSheet("font-size:26px;font-weight:bold;");main->addWidget(heading);
        auto* card=new QFrame;card->setStyleSheet("QFrame{background:#0F172A;border:1px solid #22314F;border-radius:14px;}");
        auto* cardL=new QVBoxLayout(card);cardL->setContentsMargins(12,12,12,12);cardL->setSpacing(4);
        metrics=new QLabel("CPU • RAM • Armazenamento");metrics->setStyleSheet("color:#00D2FF;font-size:19px;background:transparent;border:none;");cardL->addWidget(metrics);
        recommend=new QLabel("Recomendação: calculando");recommend->setStyleSheet("color:#8FA3BF;background:transparent;border:none;");recommend->setWordWrap(true);cardL->addWidget(recommend);
        main->addWidget(card);
        auto* modeRow=new QHBoxLayout;modeRow->addWidget(new QLabel("Escolha o modo:"));
        mode=new QComboBox;mode->addItems({"Econômico","Equilibrado","Turbo","Automático"});mode->setPlaceholderText("Escolha o modo");mode->setCurrentIndex(3);modeRow->addWidget(mode);modeRow->addStretch();main->addLayout(modeRow);
        stack=new QStackedWidget;
        stack->addWidget(page({{"▶ Executar Script Completo","script_completo"},{"⟳ Atualizar Sistema","atualizar_sistema"},{"⚡ Otimizar Desempenho","desempenho_completo"},{"⌨ Terminal / CMD","__terminal__"}}));
        auto* inst=new QWidget;auto* il=new QVBoxLayout(inst);il->setContentsMargins(0,0,0,0);il->setSpacing(12);
        QStringList appNames={"Adobe Acrobat Reader","Google Chrome","Mozilla Firefox","WinRAR","VLC Media Player","Microsoft Office"};
        for(int i=0;i<6;i++){checks[i]=new QCheckBox(appNames[i]);checks[i]->setChecked(true);il->addWidget(checks[i]);}
        button("⬇ Instalar selecionados",il,[this]{run("instalar_softwares");});
        button("⬇ Instalar todos",il,[this]{for(int i=0;i<6;i++)checks[i]->setChecked(true);run("instalar_softwares");});
        stack->addWidget(inst);
        stack->addWidget(page({{"⟳ Atualizar sistema (opcionais e drivers)","atualizar_sistema"}}));
        stack->addWidget(page({{"⚿ Ativar Windows com licença instalada","ativar_windows"},{"⚿ Ativar Office com licença instalada","ativar_office"}}));
        stack->addWidget(page({{"⚡ Aplicar todas as configurações","desempenho_completo"},{"⚙ Ajustar serviços","desativar_servicos"},{"🎨 Configurar aparência","aparencia"}}));
        connect(stack,&QStackedWidget::currentChanged,this,[this](int idx){if(navButtons.size()>idx){for(int j=0;j<navButtons.size();j++){navButtons[j]->setProperty("selected",j==idx);navButtons[j]->style()->unpolish(navButtons[j]);navButtons[j]->style()->polish(navButtons[j]);}}});
        main->addWidget(stack);
        status=new QLabel("Pronto");main->addWidget(status);
        progress=new QProgressBar;progress->setRange(0,100);progress->setValue(0);main->addWidget(progress);
        auto* controls=new QHBoxLayout;controls->setSpacing(12);
        button("■ Cancelar",controls,[this]{send("cancel");});
        button("⏭ Pular etapa",controls,[this]{send("skip");});
        button("🧹 Limpar console",controls,[this]{log->clear();});
        button("⌨ Terminal",controls,[this]{openTerminal();});
        controls->addStretch();main->addLayout(controls);
        auto* termTitle=new QLabel("⌨ Terminal — saída em tempo real");termTitle->setStyleSheet("color:#00D2FF;font-weight:bold;");main->addWidget(termTitle);
        log=new QPlainTextEdit;log->setReadOnly(true);log->setMinimumHeight(180);main->addWidget(log);
        auto* scroll=new QScrollArea;scroll->setWidget(mainW);scroll->setWidgetResizable(true);scroll->setFrameShape(QFrame::NoFrame);root->addWidget(scroll,1);
        // corrige botão Terminal da primeira página (id especial)
        process=new QProcess(this);process->setProcessChannelMode(QProcess::MergedChannels);
        met=new QProcess(this);
        modal=new QDialog(this);modal->setWindowTitle("AutoTEC Plus v5.1.0");modal->setWindowModality(Qt::ApplicationModal);modal->setMinimumSize(420,180);
        auto* ml=new QVBoxLayout(modal);ml->setContentsMargins(20,20,20,20);ml->setSpacing(12);
        auto* mt=new QLabel("⚡ Executando…");mt->setStyleSheet("color:#00D2FF;font-size:20px;font-weight:bold;");ml->addWidget(mt);
        modalStatus=new QLabel("Aguarde…");modalStatus->setWordWrap(true);ml->addWidget(modalStatus);
        modalProgress=new QProgressBar;modalProgress->setRange(0,100);ml->addWidget(modalProgress);
        auto* mrow=new QHBoxLayout;mrow->setSpacing(12);
        button("⌨ Ver terminal",mrow,[this]{modal->hide();});
        button("■ Cancelar",mrow,[this]{send("cancel");modal->hide();});
        mrow->addStretch();ml->addLayout(mrow);
        anim=new QPropertyAnimation(progress,"value",this);anim->setDuration(300);
        connect(anim,&QPropertyAnimation::valueChanged,this,[this](const QVariant& v){modalProgress->setValue(v.toInt());});
        connect(process,&QProcess::readyReadStandardOutput,this,[this]{consume();});
        connect(process,&QProcess::finished,this,[this](int c,QProcess::ExitStatus){consume();if(!buffer.isEmpty()){append(QString::fromUtf8(buffer).trimmed());buffer.clear();}status->setText(c==0?"Concluído":"Erro "+QString::number(c));if(modal)modal->hide();});
        connect(met,&QProcess::finished,this,[this]{auto x=QString::fromUtf8(met->readAllStandardOutput()).trimmed().split('|');if(x.size()>4){metrics->setText("CPU "+x[1]+"% • RAM "+x[2]+"% • Armazenamento "+x[3]+"%");recommend->setText("Recomendação: "+x[4]);}});
        metTimer=new QTimer(this);connect(metTimer,&QTimer::timeout,this,[this]{refreshMetrics();});metTimer->start(10000);
        QTimer::singleShot(0,this,[this]{refreshMetrics();});
        if(navButtons.size()>0){navButtons[0]->setProperty("selected",true);navButtons[0]->style()->unpolish(navButtons[0]);navButtons[0]->style()->polish(navButtons[0]);}
    }
    void closeEvent(QCloseEvent* e)override{
        if(process&&process->state()==QProcess::Running){send("cancel");process->waitForFinished(500);if(process->state()==QProcess::Running)process->kill();}
        QWidget::closeEvent(e);
    }
};

int main(int argc,char**argv){
    QApplication a(argc,argv);
    if(a.arguments().contains("--version")){std::cout<<"5.1.0\n";return 0;}
    if(a.arguments().contains("--terminal")){QProcess p;p.start(enginePath(),{"--terminal"});p.waitForFinished(-1);return p.exitCode();}
#ifdef Q_OS_WIN
    auto* token=new HANDLE;auto* sid=new SID;
    { TOKEN_ELEVATION el{}; HANDLE tok=nullptr; bool elevated=false; if(OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&tok)){DWORD sz=0; if(GetTokenInformation(tok,TokenElevation,&el,sizeof(el),&sz)) elevated=el.TokenIsElevated!=0; CloseHandle(tok);} if(!elevated){ShellExecuteW(nullptr,L"runas",reinterpret_cast<LPCWSTR>(a.arguments().join(" ").utf16()),nullptr,nullptr,SW_SHOW);return 0;} }
    (void)token;(void)sid;
#endif
    QMessageBox box;box.setWindowTitle("AutoTEC Plus v5.1.0 — Modo de inicialização");box.setText("Escolha como deseja iniciar o sistema:");
    box.setStyleSheet("QMessageBox{background:#0F172A;color:#E6EDF7;} QPushButton{background:#16213D;color:#E6EDF7;border:1px solid #22314F;border-radius:10px;padding:10px 14px;}");
    auto* guiBtn=box.addButton("▦ Interface Gráfica",QMessageBox::AcceptRole);
    auto* termBtn=box.addButton("⌨ Terminal / CMD",QMessageBox::ActionRole);
    box.exec();
    if(box.clickedButton()==termBtn){
#ifdef Q_OS_WIN
        QProcess::startDetached(enginePath(),{"--terminal"});
#else
        QProcess::startDetached("x-terminal-emulator",{"-e",enginePath(),"--terminal"});
#endif
        return 0;
    }
    if(box.clickedButton()!=guiBtn)return 0;
    Dashboard w;w.show();return a.exec();
}
