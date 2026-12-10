// Aplicação Avalonia e a janela inicial (escolha entre Interface Gráfica e
// Terminal), no mesmo visual do modal da versão Python.
using Avalonia;
using Avalonia.Animation;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Media.Imaging;
using Avalonia.Platform;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;

namespace AutoTEC;

public sealed class App : Application
{
    public static bool AbrirDiretoNoPainel;

    public override void Initialize()
    {
        RequestedThemeVariant = ThemeVariant.Dark;
        Styles.Add(new FluentTheme());
    }

    /// <summary>O ícone do programa (o mesmo do icon.ico).</summary>
    public static Bitmap? IconeBitmap()
    {
        try { return new Bitmap(AssetLoader.Open(new Uri("avares://AutoTEC-CSharp/Assets/icone.png"))); }
        catch { return null; }
    }

    public static WindowIcon? IconeJanela()
    {
        var b = IconeBitmap();
        return b is null ? null : new WindowIcon(b);
    }

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime d)
        {
            if (AbrirDiretoNoPainel)
            {
                var p = new Painel();
                p.Closed += (_, _) => d.Shutdown();
                d.MainWindow = p;
                p.Show();
            }
            else
            {
                var l = new Inicio(d);
                d.MainWindow = l;
                l.Show();
            }
        }
        base.OnFrameworkInitializationCompleted();
    }
}

/// <summary>Janela "Modo de Inicialização" (igual ao modal da versão Python).</summary>
internal sealed class Inicio : Window
{
    bool escolheu;

    public Inicio(IClassicDesktopStyleApplicationLifetime d)
    {
        Title = $"AutoTEC Plus v{Program.Versao} - Modo de Inicialização";
        Icon = App.IconeJanela();
        Width = 520;
        Height = 340;
        CanResize = false;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Background = Tema.B(Color.Parse("#121324"));

        bool admin = Motor.EhAdmin();
        var corAdmin = admin ? Tema.Sucesso : Tema.Aviso;
        var selo = Ui.Linha(6, Ui.Icone(Ic.Shield, 22, corAdmin),
            Ui.Texto(admin ? "Executando como Administrador" : "Executando sem privilégios de administrador", 12, corAdmin, FontWeight.SemiBold));
        selo.HorizontalAlignment = HorizontalAlignment.Center;

        var titulo = Ui.Texto($"AutoTEC Plus v{Program.Versao}", 26, Colors.White, FontWeight.Bold);
        titulo.HorizontalAlignment = HorizontalAlignment.Center;
        var sub = Ui.Texto("Escolha como deseja iniciar o sistema:", 13, Tema.Muted);
        sub.HorizontalAlignment = HorizontalAlignment.Center;

        var gui = new Pilula("Interface Gráfica", Ic.Dashboard, altura: 48);
        var term = new Pilula("Terminal / CMD", Ic.Terminal, contorno: true, altura: 48);
        var botoes = new Grid { ColumnDefinitions = new ColumnDefinitions("*,12,*") };
        botoes.Children.Add(gui);
        Grid.SetColumn(term, 2);
        botoes.Children.Add(term);

        var conteudo = Ui.Coluna(10, selo, titulo, sub, new Border { Height = 8 }, botoes);
        var cartao = new Border
        {
            Width = 450,
            Background = Tema.B(Color.Parse("#1e2139")),
            BorderBrush = Tema.B(Color.Parse("#2f3554")),
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(16),
            Padding = new Thickness(28),
            HorizontalAlignment = HorizontalAlignment.Center,
            VerticalAlignment = VerticalAlignment.Center,
            Child = conteudo,
            Opacity = 0,
            RenderTransform = Avalonia.Media.Transformation.TransformOperations.Parse("translate(0px, 12px)"),
            Transitions = new Transitions
            {
                new DoubleTransition { Property = OpacityProperty, Duration = TimeSpan.FromMilliseconds(350) },
                new TransformOperationsTransition { Property = RenderTransformProperty, Duration = TimeSpan.FromMilliseconds(350) },
            },
        };
        Content = cartao;
        Opened += (_, _) =>
        {
            cartao.Opacity = 1;
            cartao.RenderTransform = Avalonia.Media.Transformation.TransformOperations.Parse("translate(0px, 0px)");
        };

        gui.Clique += () =>
        {
            escolheu = true;
            var p = new Painel();
            p.Closed += (_, _) => d.Shutdown();
            d.MainWindow = p;
            p.Show();
            Close();
        };
        term.Clique += () =>
        {
            escolheu = true;
            Program.ModoTerminal = true;
            Close();
            d.Shutdown();
        };
        Closed += (_, _) => { if (!escolheu) d.Shutdown(); };
    }
}
