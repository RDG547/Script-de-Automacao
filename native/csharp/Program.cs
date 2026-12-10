using System.Diagnostics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;
using Avalonia.Threading;

// Tema único v5.1.0 (idêntico ao Python/Flet): fundo #0B1220, painel #0F172A,
// destaque #00D2FF, texto #E6EDF7, muted #8FA3BF, borda #22314F, raio 14px.
internal static class Program
{
    internal static string Engine => EnsureEngine();

    internal static string EnsureEngine()
    {
        string name = OperatingSystem.IsWindows() ? "autotec-engine.exe" : "autotec-engine";
        string sibling = Path.Combine(AppContext.BaseDirectory, name);
        if (File.Exists(sibling)) return sibling;
        var asm = typeof(Program).Assembly;
        var res = asm.GetManifestResourceNames().First(n => n.EndsWith("autotec-engine.bin"));
        string path = Path.Combine(Path.GetTempPath(), "autotec-" + name);
        using (var stream = asm.GetManifestResourceStream(res)!)
        using (var file = File.Create(path)) stream.CopyTo(file);
        if (!OperatingSystem.IsWindows())
        {
            try { using var chmod = Process.Start(new ProcessStartInfo("chmod", "+x " + path) { UseShellExecute = false }); chmod?.WaitForExit(2000); } catch { }
        }
        return path;
    }

    [STAThread] public static int Main(string[] args)
    {
        if (args.Contains("--version")) { Console.WriteLine("5.1.0"); return 0; }
        if (OperatingSystem.IsWindows())
        {
            using var identity = System.Security.Principal.WindowsIdentity.GetCurrent();
            var principal = new System.Security.Principal.WindowsPrincipal(identity);
            if (!principal.IsInRole(System.Security.Principal.WindowsBuiltInRole.Administrator))
            {
                try { Process.Start(new ProcessStartInfo(Environment.ProcessPath!) { UseShellExecute = true, Verb = "runas", Arguments = args.Contains("--terminal") ? "--terminal" : "" }); return 0; }
                catch (Exception e) { Console.Error.WriteLine(e.Message); return 1; }
            }
        }
        if (args.Contains("--terminal"))
        {
            using var p = Process.Start(new ProcessStartInfo(Engine, "--terminal") { UseShellExecute = false });
            p?.WaitForExit(); return p?.ExitCode ?? 1;
        }
        return AppBuilder.Configure<App>().UsePlatformDetect().StartWithClassicDesktopLifetime(args);
    }
}

public sealed class App : Application
{
    public override void Initialize() { RequestedThemeVariant = ThemeVariant.Dark; Styles.Add(new FluentTheme()); }
    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime d)
        {
            var launch = new Window { Title = "AutoTEC Plus v5.1.0 — Modo de inicialização", Width = 520, Height = 340, CanResize = false, Background = Brush.Parse("#0B1220"), WindowStartupLocation = WindowStartupLocation.CenterScreen };
            var panel = new StackPanel { Spacing = 18, Margin = new Thickness(30), VerticalAlignment = VerticalAlignment.Center };
            panel.Children.Add(new TextBlock { Text = "⚡ AutoTEC Plus v5.1.0", FontSize = 26, FontWeight = FontWeight.Bold, Foreground = Brush.Parse("#00D2FF"), HorizontalAlignment = HorizontalAlignment.Center });
            panel.Children.Add(new TextBlock { Text = "Escolha como deseja iniciar o sistema:", Foreground = Brush.Parse("#8FA3BF"), HorizontalAlignment = HorizontalAlignment.Center });
            var gui = new Button { Content = "▦ Interface Gráfica", HorizontalAlignment = HorizontalAlignment.Stretch, Background = Brush.Parse("#16213D"), Foreground = Brush.Parse("#E6EDF7"), CornerRadius = new CornerRadius(10), Padding = new Thickness(14, 10) };
            var terminal = new Button { Content = "⌨ Terminal / CMD", HorizontalAlignment = HorizontalAlignment.Stretch, Background = Brush.Parse("#16213D"), Foreground = Brush.Parse("#E6EDF7"), CornerRadius = new CornerRadius(10), Padding = new Thickness(14, 10) };
            var message = new TextBlock { TextWrapping = TextWrapping.Wrap, Foreground = Brush.Parse("#FF6B7A") };
            gui.Click += (_, _) => { var w = new Dashboard(); d.MainWindow = w; w.Show(); launch.Close(); };
            terminal.Click += (_, _) =>
            {
                try
                {
                    if (OperatingSystem.IsWindows()) Process.Start(new ProcessStartInfo(Program.Engine, "--terminal") { UseShellExecute = true });
                    else { var p = new ProcessStartInfo("x-terminal-emulator") { UseShellExecute = false }; p.ArgumentList.Add("-e"); p.ArgumentList.Add(Program.Engine); p.ArgumentList.Add("--terminal"); Process.Start(p); }
                    launch.Close();
                }
                catch (Exception ex) { message.Text = "Use o argumento --terminal. " + ex.Message; }
            };
            panel.Children.Add(gui); panel.Children.Add(terminal); panel.Children.Add(message); launch.Content = panel;
            d.MainWindow = launch; launch.Show();
        }
        base.OnFrameworkInitializationCompleted();
    }
}

public sealed class Dashboard : Window
{
    readonly TextBlock heading = new() { Text = "Painel de Controle", FontSize = 26, FontWeight = FontWeight.Bold, Foreground = Brush.Parse("#E6EDF7") };
    readonly TextBlock metrics = new() { Text = "CPU • RAM • Armazenamento", FontSize = 19, Foreground = Brush.Parse("#00D2FF") };
    readonly TextBlock rec = new() { Text = "Recomendação: calculando", Foreground = Brush.Parse("#8FA3BF"), TextWrapping = TextWrapping.Wrap };
    readonly TextBlock status = new() { Text = "Pronto", Foreground = Brush.Parse("#E6EDF7") };
    readonly ProgressBar progress = new() { Minimum = 0, Maximum = 100, Height = 10, Foreground = Brush.Parse("#00D2FF"), Background = Brush.Parse("#16213D"), CornerRadius = new CornerRadius(5) };
    readonly TextBox console = new() { IsReadOnly = true, AcceptsReturn = true, TextWrapping = TextWrapping.Wrap, Height = 220, Background = Brush.Parse("#0B1220"), Foreground = Brush.Parse("#E6EDF7"), BorderBrush = Brush.Parse("#22314F"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(14), Padding = new Thickness(12), FontFamily = new FontFamily("Consolas, Courier New, monospace") };
    readonly ComboBox profiles = new() { ItemsSource = new[] { "Econômico", "Equilibrado", "Turbo", "Automático" }, SelectedIndex = 3, Background = Brush.Parse("#16213D"), Foreground = Brush.Parse("#E6EDF7"), CornerRadius = new CornerRadius(10) };
    readonly string[] profileIds = { "economico", "equilibrado", "turbo", "automatico" };
    readonly string[] ids = { "reader", "chrome", "firefox", "winrar", "vlc", "office" };
    readonly string[] names = { "Adobe Acrobat Reader", "Google Chrome", "Mozilla Firefox", "WinRAR", "VLC Media Player", "Microsoft Office" };
    readonly Dictionary<string, CheckBox> checks = new();
    readonly StackPanel content = new() { Spacing = 12 };
    readonly List<(string Page, Button Button)> navButtons = new();
    readonly Border overlay = new() { IsVisible = false };
    readonly TextBlock modalStatus = new() { TextWrapping = TextWrapping.Wrap, Foreground = Brush.Parse("#E6EDF7"), HorizontalAlignment = HorizontalAlignment.Center };
    readonly ProgressBar modalProgress = new() { Minimum = 0, Maximum = 100, Height = 10, Foreground = Brush.Parse("#00D2FF"), Background = Brush.Parse("#16213D"), CornerRadius = new CornerRadius(5) };
    Process? process; CancellationTokenSource? tokenSource; CancellationTokenSource? progressCts;
    DateTime lastMetricsRefresh = DateTime.MinValue;

    public Dashboard()
    {
        Title = "AutoTEC Plus v5.1.0 — C#"; Width = 1200; Height = 800; MinWidth = 800; MinHeight = 560;
        Background = Brush.Parse("#0B1220");
        Content = Build();
        ShowPage("Painel de Controle");
        _ = RefreshMetrics();
    }

    Control Build()
    {
        var sidebarPanel = new StackPanel { Spacing = 12 };
        sidebarPanel.Children.Add(new TextBlock { Text = "⚡ AutoTEC Plus", FontSize = 22, FontWeight = FontWeight.Bold, Foreground = Brush.Parse("#00D2FF") });
        sidebarPanel.Children.Add(new TextBlock { Text = "v5.1.0 • C#", Foreground = Brush.Parse("#8FA3BF") });
        var items = new[] { ("▦ Painel de Controle", "Painel de Controle"), ("⬇ Instalação de Softwares", "Instalação de Softwares"), ("⟳ Atualizar Sistema", "Atualizar Sistema"), ("⚿ Ativação de Licenças", "Ativação de Licenças"), ("⚡ Otimização e Desempenho", "Otimização e Desempenho") };
        foreach (var (label, page) in items)
        {
            var b = Btn(label, () => ShowPage(page));
            navButtons.Add((page, b));
            sidebarPanel.Children.Add(b);
        }
        sidebarPanel.Children.Add(Btn("⌨ Terminal / CMD", OpenTerminal));
        sidebarPanel.Children.Add(new TextBlock { Text = "Tema único v5.1.0\nPainel • Console • Ativação", Foreground = Brush.Parse("#8FA3BF"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 12, 0, 0) });
        var sidebar = new Border { Background = Brush.Parse("#0F172A"), BorderBrush = Brush.Parse("#22314F"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(14), Padding = new Thickness(16), Child = sidebarPanel };
        var metricsCard = new Border { Background = Brush.Parse("#0F172A"), BorderBrush = Brush.Parse("#22314F"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(14), Padding = new Thickness(12), Child = new StackPanel { Spacing = 4, Children = { metrics, rec } } };
        var profileRow = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12, Children = { new TextBlock { Text = "Escolha o modo:", Foreground = Brush.Parse("#E6EDF7"), VerticalAlignment = VerticalAlignment.Center }, profiles } };
        var buttons = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12 };
        buttons.Children.Add(Btn("■ Cancelar", () => Send("cancel")));
        buttons.Children.Add(Btn("⏭ Pular etapa", () => Send("skip")));
        buttons.Children.Add(Btn("🧹 Limpar console", () => console.Text = ""));
        buttons.Children.Add(Btn("⌨ Terminal", OpenTerminal));
        var mainPanel = new StackPanel { Spacing = 12, Margin = new Thickness(4), Children = { heading, metricsCard, profileRow, content, status, progress, buttons, new TextBlock { Text = "⌨ Terminal — saída em tempo real", Foreground = Brush.Parse("#00D2FF"), FontWeight = FontWeight.Bold }, console } };
        var grid = new Grid { ColumnDefinitions = new ColumnDefinitions("224,*"), ColumnSpacing = 16, Margin = new Thickness(16) };
        grid.Children.Add(sidebar);
        var scroll = new ScrollViewer { Content = mainPanel };
        Grid.SetColumn(scroll, 1); grid.Children.Add(scroll);
        BuildOverlay();
        Grid.SetColumnSpan(overlay, 2); grid.Children.Add(overlay);
        return grid;
    }

    void BuildOverlay()
    {
        var cardPanel = new StackPanel { Spacing = 12, Margin = new Thickness(20) };
        cardPanel.Children.Add(new TextBlock { Text = "⚡ Executando…", FontSize = 20, FontWeight = FontWeight.Bold, Foreground = Brush.Parse("#00D2FF"), HorizontalAlignment = HorizontalAlignment.Center });
        cardPanel.Children.Add(modalStatus); cardPanel.Children.Add(modalProgress);
        var row = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 12, HorizontalAlignment = HorizontalAlignment.Center };
        row.Children.Add(Btn("⌨ Ver terminal", () => overlay.IsVisible = false));
        row.Children.Add(Btn("■ Cancelar", () => { Send("cancel"); overlay.IsVisible = false; }));
        cardPanel.Children.Add(row);
        var card = new Border { Width = 420, Background = Brush.Parse("#0F172A"), BorderBrush = Brush.Parse("#00D2FF"), BorderThickness = new Thickness(1), CornerRadius = new CornerRadius(14), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, Child = cardPanel };
        var inner = new Grid();
        var bg = new Border { Background = Brush.Parse("#0B1220"), Opacity = 0.82 };
        inner.Children.Add(bg); inner.Children.Add(card);
        overlay.Child = inner;
    }

    void ShowModal(string action) { modalStatus.Text = "Executando " + action + "…"; modalProgress.Value = progress.Value; overlay.IsVisible = true; }
    void HideModal() => overlay.IsVisible = false;

    Button Btn(string text, Action action)
    {
        var b = new Button { Content = text, HorizontalAlignment = HorizontalAlignment.Stretch, Margin = new Thickness(0, 4, 0, 4), Padding = new Thickness(14, 10), Background = Brush.Parse("#16213D"), Foreground = Brush.Parse("#E6EDF7"), CornerRadius = new CornerRadius(10) };
        b.Click += (_, _) => action();
        return b;
    }

    void ShowPage(string name)
    {
        heading.Text = name;
        foreach (var (page, b) in navButtons)
        {
            bool selected = page == name;
            b.Background = Brush.Parse(selected ? "#1E3A5F" : "#16213D");
            b.Foreground = Brush.Parse(selected ? "#00D2FF" : "#E6EDF7");
        }
        Page(name);
    }

    void Page(string name)
    {
        content.Children.Clear();
        switch (name)
        {
            case "Painel de Controle":
                content.Children.Add(Btn("▶ Executar Script Completo", () => Start("script_completo")));
                content.Children.Add(Btn("⟳ Atualizar Sistema", () => Start("atualizar_sistema")));
                content.Children.Add(Btn("⚡ Otimizar Desempenho", () => Start("desempenho_completo")));
                content.Children.Add(Btn("⌨ Terminal / CMD", OpenTerminal));
                break;
            case "Instalação de Softwares":
                checks.Clear();
                for (int i = 0; i < ids.Length; i++)
                {
                    var c = new CheckBox { Content = names[i], IsChecked = true, Foreground = Brush.Parse("#E6EDF7") };
                    checks[ids[i]] = c; content.Children.Add(c);
                }
                content.Children.Add(Btn("⬇ Instalar selecionados", () => Start("instalar_softwares", string.Join(",", checks.Where(kv => kv.Value.IsChecked == true).Select(kv => kv.Key)))));
                content.Children.Add(Btn("⬇ Instalar todos", () => Start("instalar_softwares", string.Join(",", ids))));
                break;
            case "Atualizar Sistema":
                content.Children.Add(Btn("⟳ Atualizar sistema (opcionais e drivers)", () => Start("atualizar_sistema")));
                break;
            case "Ativação de Licenças":
                content.Children.Add(Btn("⚿ Ativar Windows com licença instalada", () => Start("ativar_windows")));
                content.Children.Add(Btn("⚿ Ativar Office com licença instalada", () => Start("ativar_office")));
                break;
            case "Otimização e Desempenho":
                content.Children.Add(Btn("⚡ Aplicar todas as configurações", () => Start("desempenho_completo")));
                content.Children.Add(Btn("⚙ Ajustar serviços", () => Start("desativar_servicos")));
                content.Children.Add(Btn("🎨 Configurar aparência", () => Start("aparencia")));
                break;
        }
    }

    async Task RefreshMetrics()
    {
        if ((DateTime.UtcNow - lastMetricsRefresh).TotalSeconds < 5) return;
        lastMetricsRefresh = DateTime.UtcNow;
        try
        {
            var psi = new ProcessStartInfo(Program.Engine, "--metrics") { UseShellExecute = false, RedirectStandardOutput = true, CreateNoWindow = true };
            using var p = Process.Start(psi)!;
            string? line;
            while ((line = await p.StandardOutput.ReadLineAsync()) != null)
            {
                if (line.StartsWith("@@METRICS|"))
                {
                    var parts = line.Split('|');
                    if (parts.Length > 4) { metrics.Text = $"CPU {parts[1]}% • RAM {parts[2]}% • Armazenamento {parts[3]}%"; rec.Text = "Recomendação: " + parts[4]; }
                }
            }
            await p.WaitForExitAsync();
        }
        catch { }
    }

    void Start(string action, string apps = "")
    {
        if (process is { HasExited: false }) return;
        tokenSource?.Cancel(); tokenSource = new CancellationTokenSource();
        var token = tokenSource.Token;
        string profile = profileIds[Math.Clamp(profiles.SelectedIndex, 0, profileIds.Length - 1)];
        var psi = new ProcessStartInfo(Program.Engine) { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, RedirectStandardInput = true, CreateNoWindow = true };
        psi.ArgumentList.Add(action); psi.ArgumentList.Add(profile); if (!string.IsNullOrEmpty(apps)) psi.ArgumentList.Add(apps);
        process = Process.Start(psi);
        status.Text = "Executando...";
        ShowModal(action);
        _ = Task.Run(async () =>
        {
            try
            {
                _ = Task.Run(async () => { string? e; while ((e = await process!.StandardError.ReadLineAsync(token)) != null) Log(e); }, token);
                string? line;
                while ((line = await process!.StandardOutput.ReadLineAsync(token)) != null) Log(line);
                await process.WaitForExitAsync(token);
                Log("Concluído.");
            }
            catch (OperationCanceledException) { Log("Cancelado."); }
            catch (Exception ex) { Log(ex.Message); }
            finally { Dispatcher.UIThread.Post(HideModal); }
        });
    }

    void Send(string cmd)
    {
        try { if (process is { HasExited: false }) { process.StandardInput.WriteLine(cmd); process.StandardInput.Flush(); } } catch { }
    }

    void OpenTerminal()
    {
        try
        {
            if (OperatingSystem.IsWindows()) Process.Start(new ProcessStartInfo(Program.Engine, "--terminal") { UseShellExecute = true });
            else { var p = new ProcessStartInfo("x-terminal-emulator") { UseShellExecute = false }; p.ArgumentList.Add("-e"); p.ArgumentList.Add(Program.Engine); p.ArgumentList.Add("--terminal"); Process.Start(p); }
        }
        catch (Exception ex) { status.Text = "Terminal: " + ex.Message; }
    }

    async void AnimateProgress(double target)
    {
        progressCts?.Cancel(); progressCts = new CancellationTokenSource(); var token = progressCts.Token;
        double start = progress.Value;
        try
        {
            for (int i = 1; i <= 8; i++)
            {
                await Task.Delay(30, token);
                double v = start + (target - start) * i / 8.0;
                Dispatcher.UIThread.Post(() => { progress.Value = v; modalProgress.Value = v; });
            }
        }
        catch (OperationCanceledException) { }
    }

    void Log(string line)
    {
        Dispatcher.UIThread.Post(() =>
        {
            if (line.StartsWith("@@PROGRESS|"))
            {
                if (double.TryParse(line.AsSpan(11), out var p)) { AnimateProgress(p); status.Text = $"Executando... {p:0}%"; modalStatus.Text = status.Text; }
            }
            else if (line.StartsWith("@@STATUS|")) { status.Text = line[9..]; modalStatus.Text = status.Text; }
            else if (line.StartsWith("@@DONE|")) { status.Text = "Concluído: " + line[7..]; progress.Value = 100; modalProgress.Value = 100; HideModal(); }
            else if (line.StartsWith("@@ERROR|")) { status.Text = "Erro: " + line[8..]; HideModal(); }
            else { console.Text += line + Environment.NewLine; console.CaretIndex = console.Text.Length; }
        });
    }

    protected override void OnClosed(EventArgs e)
    {
        try { Send("cancel"); process?.WaitForExit(500); process?.Kill(true); } catch { try { process?.Kill(); } catch { } }
        base.OnClosed(e);
    }
}
