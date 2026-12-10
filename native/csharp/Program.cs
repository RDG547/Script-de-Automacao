using System.Diagnostics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;
using Avalonia.Threading;

internal static class Program {
    internal static string Engine => EnsureEngine(); internal static string EnsureEngine(){ string name=OperatingSystem.IsWindows()?"autotec-engine.exe":"autotec-engine"; string sibling=Path.Combine(AppContext.BaseDirectory,name); if(File.Exists(sibling)&&new FileInfo(sibling).Length>1024)return sibling; string dir=Path.Combine(Path.GetTempPath(),"AutoTEC"); Directory.CreateDirectory(dir); string dest=Path.Combine(dir,name); if(!File.Exists(dest)||new FileInfo(dest).Length<=1024){ using Stream? s=typeof(Program).Assembly.GetManifestResourceStream("autotec-engine.bin"); if(s!=null){ using FileStream fs=File.Create(dest); s.CopyTo(fs); } } if(!OperatingSystem.IsWindows()){ try{ File.SetUnixFileMode(dest,UnixFileMode.UserRead|UnixFileMode.UserWrite|UnixFileMode.UserExecute|UnixFileMode.GroupRead|UnixFileMode.GroupExecute|UnixFileMode.OtherRead|UnixFileMode.OtherExecute); }catch{} } return dest; }
    [STAThread] public static int Main(string[] args) {
        if(args.Contains("--version")) { Console.WriteLine("5.0.1"); return 0; }
        if(OperatingSystem.IsWindows()) {
            using var identity=System.Security.Principal.WindowsIdentity.GetCurrent();
            var principal=new System.Security.Principal.WindowsPrincipal(identity);
            if(!principal.IsInRole(System.Security.Principal.WindowsBuiltInRole.Administrator)) {
                try { Process.Start(new ProcessStartInfo(Environment.ProcessPath!){UseShellExecute=true,Verb="runas",Arguments=args.Contains("--terminal")?"--terminal":""});return 0; }
                catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
            }
        }
        if(args.Contains("--terminal")) {
            using var p = Process.Start(new ProcessStartInfo(Engine,"--terminal"){UseShellExecute=false});
            p?.WaitForExit(); return p?.ExitCode ?? 1;
        }
        return AppBuilder.Configure<App>().UsePlatformDetect().StartWithClassicDesktopLifetime(args);
    }
}
public sealed class App : Application {
    public override void Initialize() { RequestedThemeVariant=ThemeVariant.Dark; Styles.Add(new FluentTheme()); }
    public override void OnFrameworkInitializationCompleted() {
        if(ApplicationLifetime is IClassicDesktopStyleApplicationLifetime d) {
            var launch=new Window{Title="AutoTEC Plus v5.0.1 — Modo de inicialização",Width=520,Height=340,CanResize=false,Background=Brush.Parse("#121324"),WindowStartupLocation=WindowStartupLocation.CenterScreen};
            var panel=new StackPanel{Spacing=18,Margin=new Thickness(30),VerticalAlignment=VerticalAlignment.Center};
            panel.Children.Add(new TextBlock{Text="AutoTEC Plus v5.0.1",FontSize=26,FontWeight=FontWeight.Bold,HorizontalAlignment=HorizontalAlignment.Center});
            panel.Children.Add(new TextBlock{Text="Escolha como deseja iniciar o sistema:",HorizontalAlignment=HorizontalAlignment.Center});
            var gui=new Button{Content="Interface Gráfica",HorizontalAlignment=HorizontalAlignment.Stretch};
            var terminal=new Button{Content="Terminal / CMD",HorizontalAlignment=HorizontalAlignment.Stretch};
            var message=new TextBlock{TextWrapping=TextWrapping.Wrap};
            gui.Click+=(_,_)=>{var w=new Dashboard();d.MainWindow=w;w.Show();launch.Close();};
            terminal.Click+=(_,_)=>{try {
                if(OperatingSystem.IsWindows())Process.Start(new ProcessStartInfo(Program.Engine,"--terminal"){UseShellExecute=true});
                else {var p=new ProcessStartInfo("x-terminal-emulator"){UseShellExecute=false};p.ArgumentList.Add("-e");p.ArgumentList.Add(Program.Engine);p.ArgumentList.Add("--terminal");Process.Start(p);}
                launch.Close();
            }catch(Exception ex){message.Text="Use o argumento --terminal. "+ex.Message;}};
            panel.Children.Add(gui);panel.Children.Add(terminal);panel.Children.Add(message);launch.Content=panel;d.MainWindow=launch;
        }
        base.OnFrameworkInitializationCompleted();
    }
}
public sealed class Dashboard : Window {
    readonly TextBlock heading = new(){Text="Painel de Controle",FontSize=26,FontWeight=FontWeight.Bold};
    readonly TextBlock metrics = new(){Text="CPU • RAM • Armazenamento",FontSize=19,Foreground=Brush.Parse("#00d2ff")};
    readonly TextBlock rec = new(){Text="Recomendação: calculando"};
    readonly TextBlock status = new(){Text="Pronto"};
    readonly ProgressBar progress = new(){Minimum=0,Maximum=100,Height=10};
    readonly TextBox console = new(){IsReadOnly=true,AcceptsReturn=true,TextWrapping=TextWrapping.Wrap,Height=230,FontFamily=new FontFamily("monospace")};
    readonly ComboBox profiles = new(){ItemsSource=new[]{"Econômico","Equilibrado","Turbo","Automático"},SelectedIndex=-1,PlaceholderText="Escolha o modo"};
    readonly string[] profileIds={"economico","equilibrado","turbo","automatico"};
    readonly string[] ids={"reader","chrome","firefox","winrar","vlc","office"};
    readonly string[] names={"Adobe Acrobat Reader","Google Chrome","Mozilla Firefox","WinRAR","VLC Media Player","Microsoft Office"};
    readonly CheckBox[] checks;
    readonly StackPanel actions = new(){Spacing=8};
    Process? current;
    bool refreshing;
    readonly DispatcherTimer timer;
    public Dashboard() {
        Title="AutoTEC Plus v5.0.1 — C#"; Width=1200;Height=800;MinWidth=800;MinHeight=600;Background=Brush.Parse("#121324");
        checks=names.Select(n=>new CheckBox{Content=n,IsChecked=true}).ToArray();
        var root=new Grid{ColumnDefinitions=new ColumnDefinitions("220,*"),Margin=new Thickness(16)};
        var sidebar=new StackPanel{Spacing=10,Margin=new Thickness(0,0,14,0)};
        sidebar.Children.Add(new TextBlock{Text="AutoTEC Plus",FontWeight=FontWeight.Bold,FontSize=22,Foreground=Brush.Parse("#00d2ff")});
        sidebar.Children.Add(new TextBlock{Text="v5.0.1 • C#"});
        foreach(var item in new[]{"Painel de Controle","Instalação de Softwares","Atualizar Sistema","Ativação de Licenças","Otimização e Desempenho"}) {
            var n=item;sidebar.Children.Add(Btn(n,()=>ShowPage(n)));
        }
        sidebar.Children.Add(Btn("Terminal / CMD",OpenTerminal));
        var content=new StackPanel{Spacing=12};
        content.Children.Add(heading);content.Children.Add(metrics);content.Children.Add(rec);content.Children.Add(profiles);content.Children.Add(actions);
        var controls=new StackPanel{Orientation=Orientation.Horizontal,Spacing=8};
        controls.Children.Add(Btn("Cancelar",()=>Send("cancel")));
        controls.Children.Add(Btn("Pular etapa",()=>Send("skip")));
        controls.Children.Add(Btn("Limpar console",()=>console.Text=""));
        content.Children.Add(status);content.Children.Add(progress);content.Children.Add(controls);content.Children.Add(console);
        var scroll=new ScrollViewer{Content=content};Grid.SetColumn(scroll,1);
        root.Children.Add(sidebar);root.Children.Add(scroll);Content=root;
        ShowPage("Painel de Controle");
        timer=new DispatcherTimer{Interval=TimeSpan.FromSeconds(5)};timer.Tick+=async (_,_)=>await Refresh();timer.Start();
        Opened+=async (_,_)=>await Refresh();
        Closing+=(_,e)=>{if(current!=null&&!current.HasExited){Send("cancel");e.Cancel=true;status.Text="Cancelando. Feche após terminar."; }else timer.Stop();};
    }
    Button Btn(string label,Action fn){var b=new Button{Content=label,HorizontalAlignment=HorizontalAlignment.Stretch,Padding=new Thickness(12,8),Background=Brush.Parse("#232842")};b.Click+=(_,_)=>fn();return b;}
    void ShowPage(string name){
        heading.Text=name;actions.Children.Clear();
        void Add(string label,string id)=>actions.Children.Add(Btn(label,()=>Start(id)));
        if(name=="Painel de Controle"){Add("Executar Script Completo","script_completo");Add("Atualizar Sistema","atualizar_sistema");Add("Otimizar Desempenho","desempenho_completo");}
        else if(name=="Instalação de Softwares"){foreach(var c in checks)actions.Children.Add(c);Add("Instalar selecionados","instalar_softwares");actions.Children.Add(Btn("Instalar todos",()=>{foreach(var c in checks)c.IsChecked=true;Start("instalar_softwares");}));}
        else if(name=="Atualizar Sistema"){actions.Children.Add(new TextBlock{Text="Inclui atualizações opcionais e drivers oferecidos pelo sistema."});Add("Iniciar atualização","atualizar_sistema");}
        else if(name=="Ativação de Licenças"){Add("Ativar Windows com licença instalada","ativar_windows");Add("Ativar Office com licença instalada","ativar_office");}
        else{Add("Aplicar todas as configurações","desempenho_completo");Add("Ajustar serviços","desativar_servicos");Add("Configurar aparência","aparencia");}
    }
    async Task Refresh(){
        if(refreshing)return;refreshing=true;
        try{using var p=Process.Start(new ProcessStartInfo(Program.Engine,"--metrics"){UseShellExecute=false,RedirectStandardOutput=true,CreateNoWindow=true});
            if(p==null)return;var s=await p.StandardOutput.ReadToEndAsync();await p.WaitForExitAsync();
            var x=s.Trim().Split('|');if(x.Length>=5&&x[0]=="@@METRICS"){metrics.Text=$"CPU {x[1]}%   •   RAM {x[2]}%   •   Disco {x[3]}%";rec.Text="Recomendado: "+x[4];}
        }catch(Exception e){rec.Text=e.Message;}finally{refreshing=false;}
    }
    void Log(string line){if(line.StartsWith("@@PROGRESS|")){var f=line.Split('|',3);if(f.Length==3&&int.TryParse(f[1],out int v)){progress.Value=v;status.Text=f[2];}}
        else {var s=(console.Text??"")+line+Environment.NewLine;console.Text=s.Length>50000?s[^50000..]:s;console.CaretIndex=console.Text.Length;}}
    async void Start(string action){
        if(current!=null&&!current.HasExited){status.Text="Já há uma ação em andamento";return;}
        if(profiles.SelectedIndex<0){status.Text="Escolha um modo de execução";return;}
        var selected=action=="instalar_softwares"?ids.Where((_,i)=>checks[i].IsChecked==true).ToArray():ids;
        if(selected.Length==0){status.Text="Selecione um software";return;}
        try{
            var si=new ProcessStartInfo(Program.Engine){UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true,RedirectStandardInput=true,CreateNoWindow=true};
            si.ArgumentList.Add(action);si.ArgumentList.Add(profileIds[profiles.SelectedIndex]);si.ArgumentList.Add(string.Join(",",selected));profiles.SelectedIndex=-1;
            si.StandardOutputEncoding=System.Text.Encoding.UTF8;si.StandardErrorEncoding=System.Text.Encoding.UTF8;
            var p=new Process{StartInfo=si};current=p;
            p.OutputDataReceived+=(_,e)=>{if(e.Data!=null)Dispatcher.UIThread.Post(()=>Log(e.Data));};
            p.ErrorDataReceived+=(_,e)=>{if(e.Data!=null)Dispatcher.UIThread.Post(()=>Log(e.Data));};
            progress.Value=0;status.Text="Executando...";p.Start();p.BeginOutputReadLine();p.BeginErrorReadLine();
            await p.WaitForExitAsync();p.WaitForExit();status.Text=p.ExitCode==0?"Concluído":"Interrompido ou com falhas";if(p.ExitCode==0)progress.Value=100;
            current=null;p.Dispose();
        }catch(Exception e){current=null;Log(e.Message);status.Text="Erro";}
    }
    void Send(string s){try{if(current!=null&&!current.HasExited){current.StandardInput.WriteLine(s);current.StandardInput.Flush();}}catch(Exception e){Log(e.Message);}}
    void OpenTerminal(){try{
        if(OperatingSystem.IsWindows()){Process.Start(new ProcessStartInfo(Program.Engine,"--terminal"){UseShellExecute=true});}
        else{var si=new ProcessStartInfo("x-terminal-emulator"){UseShellExecute=false};si.ArgumentList.Add("-e");si.ArgumentList.Add(Program.Engine);si.ArgumentList.Add("--terminal");Process.Start(si);}
    }catch(Exception e){Log("Use o argumento --terminal no executável. "+e.Message);}}
}
