// Janela principal da versão C#, no mesmo visual da versão Python/Flet:
// barra lateral com ícones, Dashboard com métricas em tempo real, Ações
// Rápidas, Ativação e Console na mesma área com rolagem, painel de progresso
// animado, diálogo do modo de execução e notificações.
using System.Collections.ObjectModel;
using System.Diagnostics;
using Avalonia;
using Avalonia.Animation;
using Avalonia.Controls;
using Avalonia.Controls.Documents;
using Avalonia.Controls.Templates;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;

namespace AutoTEC;

/// <summary>Uma linha do console: trechos de texto com cor (cores ANSI do terminal).</summary>
internal sealed record LinhaConsole(List<(string Texto, Color Cor)> Trechos);

internal sealed class Painel : Window
{
    static readonly (string Id, string Nome, string Win, string Linux)[] Programas =
    {
        ("reader", "Adobe Acrobat Reader", "Leitor de PDF", "Leitor de PDF"),
        ("chrome", "Google Chrome", "Navegador", "Navegador"),
        ("firefox", "Mozilla Firefox", "Navegador", "Navegador"),
        ("winrar", "WinRAR", "Compactador de arquivos", "Compactador de arquivos"),
        ("vlc", "VLC Media Player", "Player de vídeo e música", "Player de vídeo e música"),
        ("office", "Microsoft Office", "Word, Excel e PowerPoint", "No Linux instala o LibreOffice"),
    };

    static readonly bool Windows = OperatingSystem.IsWindows();

    // Estado
    readonly HashSet<string> selecionados = new();
    HashSet<string> instalados = new();
    bool admin;
    string soNome = Windows ? "Windows" : "Linux";
    string recomendado = "equilibrado";
    int nucleos = Environment.ProcessorCount;
    int pagina;
    bool consoleExpandido;
    Process? processo;
    (string Acao, string Apps)? pendente;
    int geracaoAviso;
    Control? dashboard; // montado uma vez (as métricas continuam atualizando)

    // Controles
    readonly ItemMenu[] menu = new ItemMenu[5];
    readonly ContentControl paginaAtual = new();
    readonly ScrollViewer rolagem = new() { HorizontalScrollBarVisibility = Avalonia.Controls.Primitives.ScrollBarVisibility.Disabled };
    readonly StackPanel areaRolagem = new() { Spacing = 16, Margin = new Thickness(0, 0, 12, 0) };
    readonly TextBlock statusLateral = Ui.Texto("Sistema pronto", 12, Tema.Muted);
    readonly Border pontoOcupado = new() { Width = 8, Height = 8, CornerRadius = new CornerRadius(4), Background = Tema.B(Tema.Primaria), IsVisible = false };
    readonly DispatcherTimer pulso = new() { Interval = TimeSpan.FromMilliseconds(40) };

    // Métricas
    readonly TextBlock cpuValor = Ui.Texto("0%", 26, Tema.Primaria, FontWeight.Bold);
    readonly TextBlock ramValor = Ui.Texto("0%", 26, Tema.Secundaria, FontWeight.Bold);
    readonly TextBlock discoValor = Ui.Texto("0%", 26, Tema.Aviso, FontWeight.Bold);
    readonly TextBlock ramSub = Ui.Texto("Calculando...", 11, Tema.Muted);
    readonly TextBlock discoSub = Ui.Texto("Calculando...", 11, Tema.Muted);
    readonly TextBlock cpuSub = Ui.Texto("", 11, Tema.Muted);
    readonly Barra cpuBarra = new(Tema.Primaria), ramBarra = new(Tema.Secundaria), discoBarra = new(Tema.Aviso);

    // Console
    readonly ObservableCollection<LinhaConsole> linhas = new();
    readonly ScrollViewer consoleRolagem = new();
    readonly Border consoleCartao;
    readonly BotaoIcone botaoExpandir = new(Ic.OpenFull);

    // Progresso
    readonly Border painelProgresso;
    readonly TextBlock progTitulo = Ui.Texto("", 15, Colors.White, FontWeight.Bold);
    readonly Chip progChip = new("", Tema.Primaria);
    readonly TextBlock progPct = Ui.Texto("", 22, Tema.VerdeBarra, FontWeight.Bold);
    readonly Barra progBarra = new(Tema.VerdeBarra, 10, 5);
    readonly TextBlock progCaminho = Ui.Texto("", 13, Colors.White, quebrar: true);
    readonly TextBlock progDetalhe = Ui.Texto("", 12, Tema.Muted, quebrar: true);
    readonly TextBlock progTempos = Ui.Texto("", 12, Tema.Muted, quebrar: true);
    readonly Pilula botaoPular = new("Pular etapa", Ic.SkipNext, contorno: true, altura: 40);
    readonly Pilula botaoCancelar = new("Cancelar", Ic.Stop, Tema.Erro, Colors.White, altura: 40);

    // Diálogo e notificação
    readonly Grid camadaDialogo = new() { IsVisible = false, Background = Tema.B(Color.Parse("#a0000000")) };
    readonly Border aviso;
    readonly TextBlock avisoTexto = Ui.Texto("", 14, Colors.White);

    public Painel()
    {
        Title = $"AutoTEC Plus v{Program.Versao} - Automação Multiplataforma";
        Icon = App.IconeJanela();
        Width = 1200;
        Height = 820;
        MinWidth = 900;
        MinHeight = 620;
        WindowState = WindowState.Maximized; // Já abre maximizada (como a versão Python)
        Opened += (_, _) => Program.OcultarConsole(); // A interface já tem o console dentro
        Background = Tema.B(Tema.Fundo);
        WindowStartupLocation = WindowStartupLocation.CenterScreen;

        CarregarInfo();

        // ------------------------------------------------ barra lateral
        var lateral = new DockPanel { Margin = new Thickness(10) };
        Control marca = App.IconeBitmap() is { } bmp
            ? new Image { Source = bmp, Width = 34, Height = 34 }
            : Ui.Icone(Ic.BuildCircle, 32, Tema.Primaria);
        var logo = Ui.Linha(10, marca,
            Ui.Coluna(0, Ui.Texto("AutoTEC Plus", 17, Colors.White, FontWeight.Bold), Ui.Texto("v" + Program.Versao, 11, Tema.Secundaria)));
        logo.Margin = new Thickness(12, 16, 12, 20);
        DockPanel.SetDock(logo, Dock.Top);
        lateral.Children.Add(logo);
        var rodape = Ui.Coluna(0, new Border { Height = 1, Background = Tema.B(Color.Parse("#2a304d")) },
            new Border { Padding = new Thickness(10), Child = Ui.Linha(8, pontoOcupado, statusLateral) });
        DockPanel.SetDock(rodape, Dock.Bottom);
        lateral.Children.Add(rodape);
        var itens = new StackPanel { Spacing = 6 };
        (string, string)[] nomes = { ("Dashboard", Ic.Dashboard), ("Ativação", Ic.VerifiedUser), ("Softwares", Ic.Apps), ("Atualizar Sistema", Ic.SystemUpdate), ("Desempenho", Ic.Speed) };
        for (int i = 0; i < nomes.Length; i++)
        {
            int idx = i;
            menu[i] = new ItemMenu(nomes[i].Item1, nomes[i].Item2);
            menu[i].Clique += () => Navegar(idx);
            itens.Children.Add(menu[i]);
        }
        lateral.Children.Add(itens);
        var barraLateral = new Border { Width = 235, Background = Tema.B(Tema.Superficie), Child = lateral };

        // ------------------------------------------------ console
        consoleCartao = MontarConsole();

        // ------------------------------------------------ progresso
        painelProgresso = MontarProgresso();

        // ------------------------------------------------ conteúdo
        // Página, barra de progresso (logo acima do Console) e Console na mesma rolagem
        areaRolagem.Children.Add(paginaAtual);
        areaRolagem.Children.Add(painelProgresso);
        areaRolagem.Children.Add(consoleCartao);
        rolagem.Content = areaRolagem;
        var conteudo = new Grid { Margin = new Thickness(20) };
        conteudo.Children.Add(rolagem);

        var raiz = new Grid { ColumnDefinitions = new ColumnDefinitions("235,*") };
        raiz.Children.Add(barraLateral);
        Grid.SetColumn(conteudo, 1);
        raiz.Children.Add(conteudo);

        // ------------------------------------------------ camadas
        aviso = new Border
        {
            CornerRadius = new CornerRadius(8),
            Padding = new Thickness(20, 13),
            MinWidth = 360,
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Bottom,
            Margin = new Thickness(20, 0, 20, 16),
            Child = avisoTexto,
            Opacity = 0,
            IsHitTestVisible = false,
            BoxShadow = new BoxShadows(new BoxShadow { Blur = 10, Color = Color.Parse("#80000000") }),
            Transitions = new Transitions { new DoubleTransition { Property = OpacityProperty, Duration = TimeSpan.FromMilliseconds(250) } },
        };
        Grid.SetColumnSpan(camadaDialogo, 2);
        raiz.Children.Add(camadaDialogo);
        Grid.SetColumnSpan(aviso, 2);
        raiz.Children.Add(aviso);
        Content = raiz;

        pulso.Tick += (_, _) => pontoOcupado.Opacity = 0.35 + 0.65 * (Math.Sin(Environment.TickCount64 / 1000.0 * Math.PI) + 1) / 2;
        Navegar(0);

        // Mesmas boas-vindas do modo Terminal
        foreach (var l in Motor.Saida("--banner").Split('\n')) AdicionarLinha(l.TrimEnd('\r'));
        AdicionarLinha("\x1b[90mInterface gráfica iniciada. Tudo o que aparece aqui é o mesmo conteúdo do modo Terminal.\x1b[0m");

        IniciarMetricas();
        Closing += (_, _) => { if (processo is { HasExited: false }) Enviar("cancelar"); };
    }

    // =====================================================================
    // Informações e métricas (motor --info / --metrics-stream)
    // =====================================================================

    void CarregarInfo()
    {
        var p = Motor.Saida("--info").Trim().Split('|');
        if (p.Length >= 5 && p[0] == "@@INFO")
        {
            admin = p[1] == "1";
            soNome = p[2];
            recomendado = p[3];
            int.TryParse(p[4], out nucleos);
            instalados = p.Length > 5 ? p[5].Split(',', StringSplitOptions.RemoveEmptyEntries).ToHashSet() : new();
        }
    }

    void IniciarMetricas()
    {
        var t = new Thread(() =>
        {
            try
            {
                var psi = Motor.Comando("--metrics-stream");
                psi.RedirectStandardInput = true;
                using var p = Process.Start(psi)!;
                Closed += (_, _) => { try { p.Kill(); } catch { } };
                string? linha;
                while ((linha = p.StandardOutput.ReadLine()) != null)
                {
                    var c = linha.Split('|');
                    if (c.Length < 10 || c[0] != "@@METRICS") continue;
                    Dispatcher.UIThread.Post(() =>
                    {
                        double cpu = Num(c[1]), ram = Num(c[2]), disco = Num(c[3]);
                        cpuValor.Text = $"{cpu:0}%"; cpuBarra.Valor = cpu / 100;
                        ramValor.Text = $"{ram:0}%"; ramBarra.Valor = ram / 100; ramSub.Text = $"{c[5]} / {c[6]} GB";
                        discoValor.Text = $"{disco:0}%"; discoBarra.Valor = disco / 100; discoSub.Text = $"{c[7]} / {c[8]} GB";
                    });
                }
            }
            catch { }
        }) { IsBackground = true };
        t.Start();
    }

    static double Num(string s) => double.TryParse(s, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out var v) ? v : 0;

    // =====================================================================
    // Navegação e páginas
    // =====================================================================

    void Navegar(int idx)
    {
        pagina = idx;
        for (int i = 0; i < menu.Length; i++) menu[i].Ativo = i == idx;
        if (consoleExpandido) AlternarConsole();
        paginaAtual.Content = idx switch
        {
            0 => dashboard ??= PaginaDashboard(),
            1 => PaginaAtivacao(),
            2 => PaginaSoftwares(),
            3 => PaginaAtualizar(),
            _ => PaginaDesempenho(),
        };
        rolagem.Offset = new Vector(0, 0);
    }

    Control CartaoMetrica(string titulo, string icone, Color cor, TextBlock valor, TextBlock sub, Barra barra) =>
        Ui.Cartao(Ui.Coluna(8, Ui.Linha(8, Ui.Icone(icone, 22, cor), Ui.Texto(titulo, 14, Colors.White, FontWeight.SemiBold)), valor, sub, barra));

    Control CartoesAtivacao()
    {
        Control cartao(string titulo, string icone, Color cor, string descricao, string botao, string acao)
        {
            var b = new Pilula(botao, Ic.CheckCircle, cor, altura: 40) { HorizontalAlignment = HorizontalAlignment.Left };
            b.Clique += () => PedirAcao(acao);
            return Ui.Cartao(Ui.Coluna(14, Ui.Linha(10, Ui.Icone(icone, 26, cor), Ui.Texto(titulo, 18, Colors.White, FontWeight.Bold)),
                Ui.Texto(descricao, 12, Tema.Muted, quebrar: true), b), 20);
        }
        var g = new Grid { ColumnDefinitions = new ColumnDefinitions("*,16,*") };
        g.Children.Add(cartao("Windows", Ic.Window, Tema.Primaria,
            "Ativação oficial da licença já instalada no computador (slmgr /ato), com verificação do status antes e depois.", "Verificar e Ativar Windows", "ativar_windows"));
        var o = cartao("Microsoft Office", Ic.Article, Tema.Aviso,
            "Ativação do Office instalado pela ferramenta oficial ospp.vbs (/act), confirmando a licença com /dstatus.", "Ativar Pacote Office", "ativar_office");
        Grid.SetColumn(o, 2);
        g.Children.Add(o);
        return g;
    }

    Control PaginaDashboard()
    {
        var corSelo = admin ? Tema.Sucesso : Tema.Aviso;
        var selo = new Border
        {
            CornerRadius = new CornerRadius(20),
            BorderBrush = Tema.B(corSelo),
            BorderThickness = new Thickness(1),
            Background = Tema.B(Color.Parse("#1c2036")),
            Padding = new Thickness(12, 6),
            VerticalAlignment = VerticalAlignment.Top,
            Child = Ui.Linha(6, Ui.Icone(Ic.Shield, 16, corSelo), Ui.Texto(admin ? "Administrador / Root" : "Usuário Padrão", 12, corSelo, FontWeight.SemiBold)),
        };
        var topo = new DockPanel();
        DockPanel.SetDock(selo, Dock.Right);
        topo.Children.Add(selo);
        topo.Children.Add(Ui.Cabecalho("Painel de Controle", "Monitoramento em tempo real • " + soNome));

        cpuSub.Text = $"{nucleos} núcleos lógicos";
        var metricas = new Grid { ColumnDefinitions = new ColumnDefinitions("*,16,*,16,*") };
        Control[] cartoes =
        {
            CartaoMetrica("Uso de CPU", Ic.Memory, Tema.Primaria, cpuValor, cpuSub, cpuBarra),
            CartaoMetrica("Memória RAM", Ic.Storage, Tema.Secundaria, ramValor, ramSub, ramBarra),
            CartaoMetrica("Armazenamento", Ic.DiscFull, Tema.Aviso, discoValor, discoSub, discoBarra),
        };
        for (int i = 0; i < 3; i++)
        {
            Grid.SetColumn(cartoes[i], i * 2);
            metricas.Children.Add(cartoes[i]);
        }

        var rapidas = new WrapPanel { Orientation = Orientation.Horizontal };
        void botao(Pilula p, Action a) { p.Clique += a; p.Margin = new Thickness(0, 0, 12, 12); rapidas.Children.Add(p); }
        botao(new Pilula("Executar Script Completo", Ic.Play), () => PedirAcao("script_completo"));
        botao(new Pilula("Atualizar Sistema", Ic.SystemUpdate, Tema.Secundaria), () => PedirAcao("atualizar_sistema"));
        botao(new Pilula("Instalar Softwares", Ic.Apps, contorno: true), () => Navegar(2));
        botao(new Pilula("Ativar Windows", Ic.VerifiedUser, contorno: true), () => PedirAcao("ativar_windows"));
        botao(new Pilula("Ativar Office", Ic.Description, contorno: true), () => PedirAcao("ativar_office"));
        botao(new Pilula("Otimizar Desempenho", Ic.Speed, contorno: true), () => PedirAcao("desempenho_completo"));
        rapidas.Margin = new Thickness(0, 0, 0, -12);

        return Ui.Coluna(16, topo, metricas, Ui.TituloSecao("Ações Rápidas", Ic.Bolt), rapidas,
            Ui.TituloSecao("Ativação do Windows e Office", Ic.VerifiedUser), CartoesAtivacao());
    }

    Control PaginaAtivacao() =>
        Ui.Coluna(16, Ui.Cabecalho("Ativação de Licenças", "Gerencie a ativação do Windows e do pacote Microsoft Office."), CartoesAtivacao());

    Control PaginaSoftwares()
    {
        var marcar = new Pilula("Marcar todos", contorno: true, altura: 40);
        var limpar = new Pilula("Limpar", contorno: true, altura: 40);
        marcar.Clique += () => { foreach (var p in Programas) selecionados.Add(p.Id); Navegar(2); };
        limpar.Clique += () => { selecionados.Clear(); Navegar(2); };
        var acoesTopo = Ui.Linha(8, marcar, limpar);
        acoesTopo.VerticalAlignment = VerticalAlignment.Top;
        var topo = new DockPanel();
        DockPanel.SetDock(acoesTopo, Dock.Right);
        topo.Children.Add(acoesTopo);
        topo.Children.Add(Ui.Cabecalho("Instalação de Softwares", Windows
            ? "Os mesmos programas do modo Terminal."
            : "Os mesmos programas do modo Terminal."));

        var grade = new WrapPanel { Margin = new Thickness(0, 0, 0, -12) };
        foreach (var p in Programas)
        {
            bool marcado = selecionados.Contains(p.Id);
            var caixa = Ui.Icone(marcado ? Ic.CheckBox : Ic.CheckBoxVazio, 22, marcado ? Tema.Primaria : Tema.Muted);
            var textos = Ui.Coluna(2, Ui.Texto(p.Nome, 15, Colors.White, FontWeight.Bold), Ui.Texto(Windows ? p.Win : p.Linux, 12, Tema.Muted));
            var linha = new DockPanel();
            DockPanel.SetDock(caixa, Dock.Left);
            caixa.Margin = new Thickness(0, 0, 10, 0);
            linha.Children.Add(caixa);
            if (instalados.Contains(p.Id))
            {
                var chip = new Chip("instalado", Tema.Sucesso);
                DockPanel.SetDock(chip, Dock.Right);
                linha.Children.Add(chip);
            }
            linha.Children.Add(textos);
            var cartao = Ui.Cartao(linha, 12);
            cartao.Width = 330;
            cartao.Margin = new Thickness(0, 0, 12, 12);
            cartao.Cursor = new Cursor(StandardCursorType.Hand);
            cartao.Transitions = Tema.TransicaoFundo();
            cartao.PointerEntered += (_, _) => cartao.Background = Tema.B(Tema.Clarear(Tema.Cartao, 0.06));
            cartao.PointerExited += (_, _) => cartao.Background = Tema.B(Tema.Cartao);
            string id = p.Id;
            cartao.PointerReleased += (_, _) =>
            {
                if (!selecionados.Remove(id)) selecionados.Add(id);
                bool m = selecionados.Contains(id);
                caixa.Text = m ? Ic.CheckBox : Ic.CheckBoxVazio;
                caixa.Foreground = Tema.B(m ? Tema.Primaria : Tema.Muted);
            };
            grade.Children.Add(cartao);
        }

        var sel = new Pilula("Instalar Selecionados", Ic.Download, Tema.Sucesso);
        var todos = new Pilula("Instalar Todos", Ic.DownloadOffline, contorno: true);
        sel.Clique += () => Instalar(Programas.Where(p => selecionados.Contains(p.Id)).Select(p => p.Id).ToList());
        todos.Clique += () => Instalar(Programas.Select(p => p.Id).ToList());
        return Ui.Coluna(16, topo, grade, Ui.Linha(12, sel, todos));
    }

    Control PaginaAtualizar()
    {
        var b = new Pilula("Iniciar Atualização Completa", Ic.Rocket, altura: 48) { HorizontalAlignment = HorizontalAlignment.Left };
        b.Clique += () => PedirAcao("atualizar_sistema");
        return Ui.Coluna(16,
            Ui.Cabecalho("Atualizar Sistema", Windows
                ? "Windows Update (API nativa, uma atualização por vez, com progresso) + Winget para os aplicativos."
                : "Gerenciador nativo (APT / Pacman / DNF / Zypper) + Flatpak, com a saída ao vivo."),
            Ui.Cartao(Ui.Coluna(14,
                Ui.Linha(10, Ui.Icone(Ic.SystemUpdate, 28, Tema.Primaria), Ui.Texto($"Atualização completa ({(Windows ? "Windows" : "Linux")})", 18, Colors.White, FontWeight.Bold)),
                Ui.Texto("Acompanhe a porcentagem, a atualização atual e o tempo no painel de progresso. Se alguma etapa demorar demais, use \"Pular etapa\".", 13, Tema.Muted, quebrar: true),
                b), 22));
    }

    Control PaginaDesempenho()
    {
        var g = new Grid { ColumnDefinitions = new ColumnDefinitions("*,14,*,14,*") };
        (string T, string D, string I, string K, bool P)[] ops =
        {
            ("Aplicar todas as configurações", "Desativa serviços desnecessários e ajusta a aparência para melhor desempenho.", Ic.Speed, "desempenho_completo", true),
            ("Desativar serviços do Windows", "Ajusta SysMain (Superfetch), preservando o Windows Update.", Ic.Services, "desativar_servicos", false),
            ("Configurar aparência", "Aplica o ajuste de melhor desempenho nas Opções de Desempenho do Windows.", Ic.Palette, "aparencia", false),
        };
        for (int i = 0; i < ops.Length; i++)
        {
            var o = ops[i];
            var b = new Pilula("Executar", "", o.P ? Tema.Primaria : Color.Parse("#323856"), o.P ? Tema.TextoEscuro : Colors.White, altura: 40) { HorizontalAlignment = HorizontalAlignment.Left };
            b.Clique += () => PedirAcao(o.K);
            var titulo = Ui.Texto(o.T, 16, Colors.White, FontWeight.Bold, quebrar: true);
            var cab = new DockPanel();
            var ic = Ui.Icone(o.I, 20, o.P ? Tema.Primaria : Tema.Muted);
            ic.Margin = new Thickness(0, 0, 8, 0);
            ic.VerticalAlignment = VerticalAlignment.Top;
            DockPanel.SetDock(ic, Dock.Left);
            cab.Children.Add(ic);
            cab.Children.Add(titulo);
            var c = Ui.Cartao(Ui.Coluna(12, cab, Ui.Texto(o.D, 12, Tema.Muted, quebrar: true), b));
            Grid.SetColumn(c, i * 2);
            g.Children.Add(c);
        }
        return Ui.Coluna(16, Ui.Cabecalho("Otimização e Desempenho", "As mesmas opções do menu \"Configurações de desempenho\" do modo Terminal."), g);
    }

    // =====================================================================
    // Console (espelho fiel do modo Terminal, com as cores ANSI)
    // =====================================================================

    static readonly Dictionary<int, Color> CoresAnsi = new()
    {
        [30] = Color.Parse("#0C0C0C"), [31] = Color.Parse("#E74856"), [32] = Color.Parse("#16C60C"), [33] = Color.Parse("#C19C00"),
        [34] = Color.Parse("#3B78FF"), [35] = Color.Parse("#B4009E"), [36] = Color.Parse("#3A96DD"), [37] = Color.Parse("#CCCCCC"),
        [90] = Color.Parse("#767676"), [91] = Color.Parse("#E74856"), [92] = Color.Parse("#16C60C"), [93] = Color.Parse("#F9F1A5"),
        [94] = Color.Parse("#3B78FF"), [95] = Color.Parse("#B4009E"), [96] = Color.Parse("#61D6D6"), [97] = Color.Parse("#F2F2F2"),
    };
    static readonly Color CorPadraoConsole = Color.Parse("#CCCCCC");

    static LinhaConsole Interpretar(string texto)
    {
        var trechos = new List<(string, Color)>();
        var cor = CorPadraoConsole;
        var atual = new System.Text.StringBuilder();
        for (int i = 0; i < texto.Length; i++)
        {
            char c = texto[i];
            if (c == '\x1b' && i + 1 < texto.Length && texto[i + 1] == '[')
            {
                int j = i + 2;
                while (j < texto.Length && !char.IsLetter(texto[j])) j++;
                if (j < texto.Length && texto[j] == 'm')
                {
                    if (atual.Length > 0) { trechos.Add((atual.ToString(), cor)); atual.Clear(); }
                    foreach (var p in texto[(i + 2)..j].Split(';'))
                    {
                        int.TryParse(p, out int n);
                        if (n is 0 or 39) cor = CorPadraoConsole;
                        else if (CoresAnsi.TryGetValue(n, out var nova)) cor = nova;
                    }
                }
                i = j;
            }
            else if (c == '\t') atual.Append("    ");
            else if (c >= ' ') atual.Append(c);
        }
        if (atual.Length > 0) trechos.Add((atual.ToString().TrimEnd(), cor));
        return new LinhaConsole(trechos);
    }

    Border MontarConsole()
    {
        var lista = new ItemsControl
        {
            ItemsSource = linhas,
            ItemsPanel = new FuncTemplate<Panel?>(() => new VirtualizingStackPanel()),
            ItemTemplate = new FuncDataTemplate<LinhaConsole>((linha, _) =>
            {
                var tb = new TextBlock { FontFamily = Tema.Mono, FontSize = 13, Height = 18, Foreground = Tema.B(CorPadraoConsole) };
                if (linha != null)
                {
                    tb.Inlines = new InlineCollection();
                    foreach (var (t, c) in linha.Trechos) tb.Inlines.Add(new Run(t) { Foreground = Tema.B(c) });
                }
                return tb;
            }),
            Margin = new Thickness(10, 6),
        };
        consoleRolagem.Content = lista;
        var limpar = new BotaoIcone(Ic.Delete);
        limpar.Clique += () => linhas.Clear();
        botaoExpandir.Clique += AlternarConsole;
        var cabecalho = new DockPanel();
        var botoes = Ui.Linha(0, limpar, botaoExpandir);
        DockPanel.SetDock(botoes, Dock.Right);
        cabecalho.Children.Add(botoes);
        cabecalho.Children.Add(Ui.Linha(8, Ui.Icone(Ic.Terminal, 18, Tema.Primaria), Ui.Texto("Console (igual ao modo Terminal)", 14, Colors.White, FontWeight.SemiBold)));
        var tela = new Border
        {
            Background = Tema.B(Color.Parse("#0C0C0C")),
            BorderBrush = Tema.B(Color.Parse("#2a304d")),
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(10),
            ClipToBounds = true,
            Child = consoleRolagem,
        };
        var corpo = new DockPanel();
        DockPanel.SetDock(cabecalho, Dock.Top);
        cabecalho.Margin = new Thickness(0, 0, 0, 6);
        corpo.Children.Add(cabecalho);
        corpo.Children.Add(tela);
        var cartao = Ui.Cartao(corpo, 12);
        cartao.Height = 392;
        cartao.Transitions = new Transitions { new DoubleTransition { Property = HeightProperty, Duration = TimeSpan.FromMilliseconds(250) } };
        return cartao;
    }

    void AdicionarLinha(string texto)
    {
        linhas.Add(Interpretar(texto));
        while (linhas.Count > 2500) linhas.RemoveAt(0);
        Dispatcher.UIThread.Post(() => consoleRolagem.ScrollToEnd(), DispatcherPriority.Background);
    }

    void AlternarConsole()
    {
        consoleExpandido = !consoleExpandido;
        paginaAtual.IsVisible = !consoleExpandido;
        double progresso = painelProgresso.IsVisible ? painelProgresso.Bounds.Height + 16 : 0;
        consoleCartao.Height = consoleExpandido ? Math.Max(320, rolagem.Bounds.Height - 4 - progresso) : 392;
        botaoExpandir.Glifo = consoleExpandido ? Ic.CloseFull : Ic.OpenFull;
        rolagem.Offset = new Vector(0, 0);
        Dispatcher.UIThread.Post(() => consoleRolagem.ScrollToEnd(), DispatcherPriority.Background);
    }

    // =====================================================================
    // Painel de progresso (visível em todas as abas)
    // =====================================================================

    Border MontarProgresso()
    {
        var giro = Ui.Icone(Ic.Autorenew, 20, Tema.Primaria);
        var titulo = Ui.Linha(10, giro, progTitulo, progChip);
        var botoes = Ui.Linha(10, botaoPular, botaoCancelar);
        botaoPular.Clique += () => Enviar("pular");
        botaoCancelar.Clique += () => Enviar("cancelar");
        var topo = new DockPanel();
        DockPanel.SetDock(botoes, Dock.Right);
        topo.Children.Add(botoes);
        topo.Children.Add(titulo);
        progPct.Width = 80;
        var barra = new DockPanel();
        DockPanel.SetDock(progPct, Dock.Left);
        barra.Children.Add(progPct);
        progBarra.Margin = new Thickness(12, 0, 0, 0);
        progBarra.VerticalAlignment = VerticalAlignment.Center;
        barra.Children.Add(progBarra);
        var cartao = Ui.Cartao(Ui.Coluna(6, topo, barra, progCaminho, progDetalhe, progTempos), 16);
        cartao.Margin = new Thickness(0, 12, 0, 0);
        cartao.IsVisible = false;
        return cartao;
    }

    static string Tempo(double s)
    {
        var t = TimeSpan.FromSeconds(Math.Max(0, (long)s));
        return t.Hours > 0 ? $"{t.Hours:00}:{t.Minutes:00}:{t.Seconds:00}" : $"{t.Minutes:00}:{t.Seconds:00}";
    }

    static string Titulo(string acao) => acao switch
    {
        "script_completo" => "Script completo",
        "ativar_windows" => "Ativação do Windows",
        "ativar_office" => "Ativação do Office",
        "instalar_softwares" => "Instalação de softwares",
        "atualizar_sistema" => "Atualização do sistema",
        "desempenho_completo" => "Configurações de desempenho",
        "desativar_servicos" => "Desativação de serviços",
        "aparencia" => "Aparência para melhor desempenho",
        _ => "Ação",
    };

    void Status(string[] p)
    {
        // estado|pct|caminho|detalhe|total|etapa|sem_atividade|titulo
        double pct = p[1] == "" ? -1 : Num(p[1]);
        progPct.Text = pct < 0 ? "..." : $"{pct:0}%";
        progBarra.Valor = pct < 0 ? -1 : pct / 100;
        progCaminho.Text = p[2] == "" ? "Preparando..." : p[2];
        progDetalhe.Text = p[3];
        progDetalhe.IsVisible = p[3] != "";
        double parado = Num(p[6]);
        string tempos = $"Tempo total: {Tempo(Num(p[4]))}   •   Nesta etapa: {Tempo(Num(p[5]))}   •   ";
        if (parado >= 30)
        {
            tempos += $"Sem nova saída há {Tempo(parado)} — o processo continua rodando; se quiser seguir sem esta etapa, use \"Pular etapa\".";
            progTempos.Foreground = Tema.B(Tema.Aviso);
        }
        else
        {
            tempos += "Atividade recente ✓";
            progTempos.Foreground = Tema.B(Tema.Muted);
        }
        progTempos.Text = tempos;
    }

    void Finalizar(string estado, string mensagem, double tempo)
    {
        processo = null;
        Ocupado(false);
        var (rotulo, cor) = estado switch
        {
            "concluido" => ("CONCLUÍDO", Tema.Sucesso),
            "aviso" => ("CONCLUÍDO COM FALHAS", Tema.Aviso),
            "cancelado" => ("CANCELADO", Tema.Aviso),
            _ => ("ERRO", Tema.Erro),
        };
        progChip.Definir(rotulo, cor);
        botaoPular.IsVisible = botaoCancelar.IsVisible = false;
        bool cheio = estado is "concluido" or "aviso";
        progPct.Text = cheio ? "100%" : "0%";
        progBarra.Valor = cheio ? 1 : 0;
        progBarra.Cor = estado switch { "erro" => Tema.Erro, "cancelado" or "aviso" => Tema.Aviso, _ => Tema.VerdeBarra };
        progCaminho.Text = mensagem != "" ? mensagem : estado switch
        {
            "concluido" => "Tarefa finalizada.",
            "cancelado" => "Tarefa cancelada.",
            "aviso" => "Tarefa finalizada com falhas em alguma etapa.",
            _ => "A tarefa terminou com erro.",
        };
        progDetalhe.Text = "Veja os detalhes no console.";
        progDetalhe.IsVisible = true;
        progTempos.Text = $"Duração: {Tempo(tempo)}";
        progTempos.Foreground = Tema.B(Tema.Muted);
    }

    void Ocupado(bool sim)
    {
        statusLateral.Text = sim ? "Executando tarefa..." : "Sistema pronto";
        pontoOcupado.IsVisible = sim;
        if (sim) pulso.Start(); else pulso.Stop();
    }

    // =====================================================================
    // Ações (as mesmas do menu do Terminal)
    // =====================================================================

    void Instalar(List<string> ids)
    {
        if (ids.Count == 0) { Avisar("Selecione pelo menos um software.", Tema.Aviso); return; }
        PedirAcao("instalar_softwares", string.Join(",", ids));
    }

    void PedirAcao(string acao, string apps = "")
    {
        if (processo != null) { Avisar("Já existe uma tarefa em andamento. Pule ou cancele antes de iniciar outra.", Tema.Aviso); return; }
        bool soWindows = acao is not ("instalar_softwares" or "atualizar_sistema");
        if (soWindows && !Windows)
        {
            AdicionarLinha($"\x1b[33m⚠ '{Titulo(acao)}' depende de recursos exclusivos do Windows.\x1b[0m");
            Avisar("Recurso exclusivo do Windows", Tema.Aviso);
            return;
        }
        if (acao is "script_completo" or "instalar_softwares" or "atualizar_sistema" or "desempenho_completo")
        {
            pendente = (acao, apps);
            MostrarDialogoPerfil();
        }
        else Iniciar(acao, "equilibrado", apps);
    }

    void MostrarDialogoPerfil()
    {
        camadaDialogo.Children.Clear();
        var corpo = Ui.Coluna(12,
            Ui.Linha(10, Ui.Icone(Ic.Tune, 24, Tema.Primaria), Ui.Texto("Escolha o modo de execução", 22, Colors.White)),
            Ui.Texto("O modo recomendado é apenas uma sugestão.", 14, Color.Parse("#c9c5d0")));
        (string Id, string Nome, string Desc, string Icone)[] perfis =
        {
            ("economico", "Econômico", "2 tarefas de software ao mesmo tempo", Ic.Eco),
            ("equilibrado", "Equilibrado", "3 tarefas de software ao mesmo tempo", Ic.Balance),
            ("turbo", "Turbo", "6 tarefas de software ao mesmo tempo", Ic.Fire),
            ("automatico", "Automático", "Adapta-se ao uso de CPU e memória", Ic.AutoMode),
        };
        foreach (var p in perfis)
        {
            bool rec = p.Id == recomendado;
            var opcao = new Border
            {
                Height = 56,
                CornerRadius = new CornerRadius(14),
                Background = Tema.B(Color.Parse("#08ffffff")),
                BorderBrush = Tema.B(rec ? Tema.Primaria : Color.Parse("#12ffffff")),
                BorderThickness = new Thickness(1),
                Padding = new Thickness(14, 0),
                Cursor = new Cursor(StandardCursorType.Hand),
                Transitions = Tema.TransicaoFundo(),
                Child = Ui.Linha(12, Ui.Icone(p.Icone, 22, rec ? Tema.Primaria : Tema.ContornoTexto),
                    Ui.Coluna(0, Ui.Texto(p.Nome + (rec ? " — recomendado" : ""), 14, Colors.White, FontWeight.SemiBold), Ui.Texto(p.Desc, 12, Tema.Muted))),
            };
            opcao.PointerEntered += (_, _) => opcao.Background = Tema.B(Color.Parse("#14ffffff"));
            opcao.PointerExited += (_, _) => opcao.Background = Tema.B(Color.Parse("#08ffffff"));
            string id = p.Id;
            opcao.PointerReleased += (_, _) =>
            {
                camadaDialogo.IsVisible = false;
                if (pendente is { } pd) { pendente = null; Iniciar(pd.Acao, id, pd.Apps); }
            };
            corpo.Children.Add(opcao);
        }
        var voltar = new Pilula("Voltar", "", Colors.Transparent, Tema.ContornoTexto, altura: 40) { HorizontalAlignment = HorizontalAlignment.Right, BoxShadow = default };
        voltar.Clique += () => { camadaDialogo.IsVisible = false; pendente = null; };
        corpo.Children.Add(voltar);
        camadaDialogo.Children.Add(new Border
        {
            Width = 420,
            Background = Tema.B(Color.Parse("#2b2a33")),
            CornerRadius = new CornerRadius(28),
            Padding = new Thickness(24),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            BoxShadow = new BoxShadows(new BoxShadow { Blur = 24, Color = Color.Parse("#90000000") }),
            Child = corpo,
        });
        camadaDialogo.IsVisible = true;
    }

    void Iniciar(string acao, string perfil, string apps)
    {
        var psi = Motor.Comando(acao, perfil);
        if (apps != "") psi.ArgumentList.Add(apps);
        psi.RedirectStandardInput = true;
        psi.RedirectStandardError = true;
        psi.StandardErrorEncoding = System.Text.Encoding.UTF8;
        Process p;
        try { p = Process.Start(psi)!; }
        catch (Exception e) { AdicionarLinha($"\x1b[31m✗ Não foi possível iniciar o motor: {e.Message}\x1b[0m"); return; }
        processo = p;
        Ocupado(true);
        painelProgresso.IsVisible = true;
        progTitulo.Text = Titulo(acao);
        progChip.Definir("EM ANDAMENTO", Tema.Primaria);
        botaoPular.IsVisible = botaoCancelar.IsVisible = true;
        progBarra.Cor = Tema.VerdeBarra;
        progPct.Text = "...";
        progBarra.Valor = -1;
        progCaminho.Text = "Preparando...";
        progDetalhe.IsVisible = false;
        progTempos.Text = "";

        bool terminou = false;
        bool atualizaInstalados = acao is "instalar_softwares" or "script_completo";
        new Thread(() =>
        {
            string? e;
            while ((e = p.StandardError.ReadLine()) != null) { var l = e; Dispatcher.UIThread.Post(() => AdicionarLinha(l)); }
        }) { IsBackground = true }.Start();
        new Thread(() =>
        {
            string? linha;
            while ((linha = p.StandardOutput.ReadLine()) != null)
            {
                var l = linha;
                if (l.StartsWith("@@STATUS|"))
                {
                    var c = l["@@STATUS|".Length..].Split('|');
                    if (c.Length >= 7) Dispatcher.UIThread.Post(() => { if (processo == p) Status(c); });
                }
                else if (l.StartsWith("@@DONE|"))
                {
                    terminou = true;
                    var c = l["@@DONE|".Length..].Split('|', 3);
                    Dispatcher.UIThread.Post(() => Finalizar(c[0], c.Length > 1 ? c[1] : "", c.Length > 2 ? Num(c[2]) : 0));
                }
                else Dispatcher.UIThread.Post(() => AdicionarLinha(l));
            }
            p.WaitForExit();
            Dispatcher.UIThread.Post(() =>
            {
                if (!terminou && processo == p) Finalizar("erro", "O motor terminou sem concluir a tarefa.", 0);
                if (atualizaInstalados)
                {
                    CarregarInfo();
                    if (pagina == 2) Navegar(2);
                }
            });
        }) { IsBackground = true }.Start();
    }

    void Enviar(string comando)
    {
        if (processo is not { HasExited: false }) { Avisar("Nenhuma tarefa em andamento.", Tema.Aviso); return; }
        try { processo.StandardInput.WriteLine(comando); processo.StandardInput.Flush(); } catch { }
    }

    void Avisar(string texto, Color cor)
    {
        int g = ++geracaoAviso;
        avisoTexto.Text = texto;
        aviso.Background = Tema.B(cor);
        aviso.Opacity = 1;
        DispatcherTimer.RunOnce(() => { if (g == geracaoAviso) aviso.Opacity = 0; }, TimeSpan.FromMilliseconds(2500));
    }
}
