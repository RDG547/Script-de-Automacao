#include <QtWidgets>
#include <QProcess>
#include <QTimer>
#include <QFileInfo>
#include <iostream>
#include <functional>
#ifdef Q_OS_WIN
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#endif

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
 QProgressBar* progress; QPlainTextEdit* log; QStackedWidget* stack;
 QProcess process,met; QByteArray buffer;
 QPushButton* button(const QString& name,QVBoxLayout* l,std::function<void()> fn){auto b=new QPushButton(name);l->addWidget(b);connect(b,&QPushButton::clicked,this,[fn]{fn();});return b;}
 void append(const QString& line){
   if(line.startsWith("@@PROGRESS|")){auto x=line.split('|');if(x.size()>=3){progress->setValue(x[1].toInt());status->setText(x[2]);}}
   else log->appendPlainText(line);
 }
 void consume(){buffer+=process.readAllStandardOutput();int p;while((p=buffer.indexOf('\n'))>=0){append(QString::fromUtf8(buffer.left(p)).trimmed());buffer.remove(0,p+1);}}
 void run(const QString& id){
   if(process.state()!=QProcess::NotRunning){status->setText("Já existe uma ação em andamento");return;}
   if(mode->currentIndex()<0){status->setText("Escolha o modo de execução");return;}
   QStringList selected=ids;if(id=="instalar_softwares"){selected.clear();for(int i=0;i<6;i++)if(checks[i]->isChecked())selected<<ids[i];}
   if(selected.isEmpty()){status->setText("Selecione um programa");return;}
   buffer.clear();progress->setValue(0);status->setText("Executando...");auto selectedProfile=profiles[mode->currentIndex()];mode->setCurrentIndex(-1);process.start(enginePath(),{id,selectedProfile,selected.join(',')});
 }
 void send(const QByteArray& cmd){if(process.state()==QProcess::Running)process.write(cmd+"\n");}
 void refresh(){if(met.state()==QProcess::NotRunning)met.start(enginePath(),{"--metrics"});}
 QWidget* page(const QList<QPair<QString,QString>>& list){auto w=new QWidget;auto l=new QVBoxLayout(w);for(auto &p:list)button(p.first,l,[this,id=p.second]{run(id);});l->addStretch();return w;}
protected:
 void closeEvent(QCloseEvent* e)override{if(process.state()!=QProcess::NotRunning){send("cancel");status->setText("Cancelando. Feche após terminar.");e->ignore();}else e->accept();}
public:
 Dashboard(){
  setWindowTitle("AutoTEC Plus v5.0.1 — C++");resize(1200,800);setMinimumSize(800,600);
  setStyleSheet("QWidget{background:#121324;color:#fff;font-size:14px;} QPushButton,QComboBox,QPlainTextEdit{background:#232842;border:1px solid #39415d;border-radius:8px;padding:9px;} QPushButton:hover{border-color:#00d2ff;} QProgressBar{background:#20243b;border:0;border-radius:5px;text-align:center;} QProgressBar::chunk{background:#00d2ff;} QLabel#title{font-size:24px;font-weight:bold;} QLabel#accent{color:#00d2ff;font-size:18px;}");
  auto h=new QHBoxLayout(this);auto side=new QVBoxLayout;auto main=new QVBoxLayout;h->addLayout(side);h->addLayout(main,1);
  auto title=new QLabel("AutoTEC Plus");title->setObjectName("accent");side->addWidget(title);side->addWidget(new QLabel("v5.0.1 • C++"));
  QStringList pages={"Painel de Controle","Instalação de Softwares","Atualizar Sistema","Ativação de Licenças","Otimização e Desempenho"};
  for(int i=0;i<pages.size();i++)button(pages[i],side,[this,i,pages]{stack->setCurrentIndex(i);heading->setText(pages[i]);});
  button("Terminal / CMD",side,[this]{
#ifdef Q_OS_WIN
   if(!QProcess::startDetached("cmd.exe",{"/k",QDir::toNativeSeparators(enginePath()),"--terminal"}))append("Use --terminal no executável.");
#else
   if(!QProcess::startDetached("x-terminal-emulator",{"-e",enginePath(),"--terminal"}))append("Use --terminal no executável.");
#endif
  });side->addStretch();
  heading=new QLabel(pages[0]);heading->setObjectName("title");main->addWidget(heading);
  metrics=new QLabel("CPU • RAM • Armazenamento");metrics->setObjectName("accent");main->addWidget(metrics);
  recommend=new QLabel("Recomendação: calculando");main->addWidget(recommend);
  mode=new QComboBox;mode->addItems({"Econômico","Equilibrado","Turbo","Automático"});mode->setPlaceholderText("Escolha o modo");mode->setCurrentIndex(-1);main->addWidget(mode);
  stack=new QStackedWidget;main->addWidget(stack);
  stack->addWidget(page({{"Executar Script Completo","script_completo"},{"Atualizar Sistema","atualizar_sistema"},{"Otimizar Desempenho","desempenho_completo"}}));
  auto sw=new QWidget;auto sl=new QVBoxLayout(sw);QStringList names={"Adobe Acrobat Reader","Google Chrome","Mozilla Firefox","WinRAR","VLC Media Player","Microsoft Office"};
  for(int i=0;i<6;i++){checks[i]=new QCheckBox(names[i]);checks[i]->setChecked(true);sl->addWidget(checks[i]);}
  button("Instalar selecionados",sl,[this]{run("instalar_softwares");});button("Instalar todos",sl,[this]{for(auto c:checks)c->setChecked(true);run("instalar_softwares");});sl->addStretch();stack->addWidget(sw);
  stack->addWidget(page({{"Atualizar sistema (opcionais e drivers)","atualizar_sistema"}}));
  stack->addWidget(page({{"Ativar Windows com licença instalada","ativar_windows"},{"Ativar Office com licença instalada","ativar_office"}}));
  stack->addWidget(page({{"Aplicar todas as configurações","desempenho_completo"},{"Ajustar serviços","desativar_servicos"},{"Configurar aparência","aparencia"}}));
  status=new QLabel("Pronto");main->addWidget(status);progress=new QProgressBar;progress->setRange(0,100);progress->setValue(0);main->addWidget(progress);
  auto controls=new QHBoxLayout;for(auto label:{"Cancelar","Pular etapa","Limpar console"}){auto b=new QPushButton(QString::fromUtf8(label));controls->addWidget(b);connect(b,&QPushButton::clicked,this,[this,label]{if(QString::fromUtf8(label)=="Cancelar")send("cancel");else if(QString::fromUtf8(label)=="Pular etapa")send("skip");else log->clear();});}main->addLayout(controls);
  log=new QPlainTextEdit;log->setReadOnly(true);log->setMaximumBlockCount(1500);main->addWidget(log,1);
  process.setProcessChannelMode(QProcess::MergedChannels);
  connect(&process,&QProcess::readyReadStandardOutput,this,[this]{consume();});
  connect(&process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,[this](int c,QProcess::ExitStatus){consume();if(!buffer.isEmpty())append(QString::fromUtf8(buffer));status->setText(c==0?"Concluído":"Interrompido ou com falhas");if(c==0)progress->setValue(100);});
  connect(&process,&QProcess::errorOccurred,this,[this](QProcess::ProcessError){status->setText(process.errorString());});
  connect(&met,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,[this](int,QProcess::ExitStatus){auto x=QString::fromUtf8(met.readAllStandardOutput()).trimmed().split('|');if(x.size()>=5){metrics->setText(QString("CPU %1%  •  RAM %2%  •  Disco %3%").arg(x[1],x[2],x[3]));recommend->setText("Recomendado: "+x[4]);}});
  auto t=new QTimer(this);connect(t,&QTimer::timeout,this,[this]{refresh();});t->start(5000);refresh();
 }
};
int main(int argc,char** argv){
 QCoreApplication::setApplicationName("AutoTEC-Cpp");
 if(argc>1&&QString::fromLocal8Bit(argv[1])=="--version"){std::cout<<"5.0.1\n";return 0;}
#ifdef Q_OS_WIN
 if(!IsUserAnAdmin()){
  wchar_t path[32768]={};GetModuleFileNameW(nullptr,path,32768);
  const wchar_t* args=(argc>1&&QString::fromLocal8Bit(argv[1])=="--terminal")?L"--terminal":L"";
  auto r=reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr,L"runas",path,args,nullptr,SW_SHOWNORMAL));
  return r>32?0:1;
 }
#endif
 if(argc>1&&QString::fromLocal8Bit(argv[1])=="--terminal"){QCoreApplication app(argc,argv);QProcess p;p.setProcessChannelMode(QProcess::ForwardedChannels);p.setInputChannelMode(QProcess::ForwardedInputChannel);p.start(enginePath(),{"--terminal"});if(!p.waitForStarted())return 1;p.waitForFinished(-1);return p.exitCode();}
 QApplication app(argc,argv);
 QMessageBox chooser;chooser.setWindowTitle("AutoTEC Plus v5.0.1");chooser.setText("Escolha como deseja iniciar o sistema:");
 auto gui=chooser.addButton("Interface Gráfica",QMessageBox::AcceptRole);auto terminal=chooser.addButton("Terminal / CMD",QMessageBox::ActionRole);chooser.addButton(QMessageBox::Cancel);chooser.exec();
 if(chooser.clickedButton()==terminal){
#ifdef Q_OS_WIN
  return QProcess::startDetached("cmd.exe",{"/k",QDir::toNativeSeparators(enginePath()),"--terminal"})?0:1;
#else
  return QProcess::startDetached("x-terminal-emulator",{"-e",enginePath(),"--terminal"})?0:1;
#endif
 }
 if(chooser.clickedButton()!=gui)return 0;
 Dashboard d;d.show();return app.exec();
}
