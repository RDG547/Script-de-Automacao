// Tema e componentes visuais iguais aos da versão Python/Flet: cores, ícones
// (fonte AutoTEC Icons = Material Icons), botões "pílula", cartões, barras de
// progresso animadas, itens da barra lateral e chips.
using Avalonia;
using Avalonia.Animation;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;

namespace AutoTEC;

internal static class Tema
{
    public static readonly Color Fundo = Color.Parse("#1a1a2e");
    public static readonly Color Superficie = Color.Parse("#2d3436");
    public static readonly Color Cartao = Color.Parse("#252941");
    public static readonly Color Primaria = Color.Parse("#00d2ff");
    public static readonly Color Secundaria = Color.Parse("#4ecdc4");
    public static readonly Color Sucesso = Color.Parse("#2ecc71");
    public static readonly Color Aviso = Color.Parse("#ffa726");
    public static readonly Color Erro = Color.Parse("#ff6b6b");
    public static readonly Color Muted = Color.Parse("#9aa0b4");
    public static readonly Color Borda = Color.Parse("#2f3554");
    public static readonly Color TextoEscuro = Color.Parse("#0b1020");
    public static readonly Color ContornoTexto = Color.Parse("#a0cafd");
    public static readonly Color ContornoBorda = Color.Parse("#8e9099");
    public static readonly Color MenuAtivo = Color.Parse("#242a47");
    public static readonly Color Trilho = Color.Parse("#141626");
    public static readonly Color VerdeBarra = Color.Parse("#16C60C");

    public static readonly FontFamily Icones = new("avares://AutoTEC-CSharp/Assets/AutoTEC-Icons.ttf#AutoTEC Icons");
    public static readonly FontFamily Mono = new(OperatingSystem.IsWindows() ? "Consolas" : "DejaVu Sans Mono, Liberation Mono, monospace");

    public static IBrush B(Color c) => new SolidColorBrush(c);
    public static Color ComAlfa(Color c, double a) => Color.FromArgb((byte)(a * 255), c.R, c.G, c.B);
    public static Color Clarear(Color c, double f) => Color.FromArgb(c.A, (byte)Math.Min(255, c.R + (255 - c.R) * f), (byte)Math.Min(255, c.G + (255 - c.G) * f), (byte)Math.Min(255, c.B + (255 - c.B) * f));
    public static Color Escurecer(Color c, double f) => Color.FromArgb(c.A, (byte)(c.R * (1 - f)), (byte)(c.G * (1 - f)), (byte)(c.B * (1 - f)));

    public static Transitions TransicaoFundo(int ms = 150) => new()
    {
        new BrushTransition { Property = Border.BackgroundProperty, Duration = TimeSpan.FromMilliseconds(ms) },
        new BrushTransition { Property = Border.BorderBrushProperty, Duration = TimeSpan.FromMilliseconds(ms) },
    };
}

/// <summary>Códigos dos ícones na fonte AutoTEC Icons (Material Icons).</summary>
internal static class Ic
{
    public const string Shield = "", Dashboard = "", Terminal = "", BuildCircle = "",
        VerifiedUser = "", Apps = "", SystemUpdate = "", Speed = "", Memory = "",
        Storage = "", DiscFull = "", Play = "", Description = "", Bolt = "",
        Window = "", Article = "", CheckCircle = "", Download = "", DownloadOffline = "",
        Rocket = "", Services = "", Palette = "", Autorenew = "", SkipNext = "",
        Stop = "", Delete = "", OpenFull = "", CloseFull = "", CheckBox = "",
        CheckBoxVazio = "", Eco = "", Balance = "", Fire = "", AutoMode = "", Tune = "";
}

internal static class Ui
{
    public static TextBlock Texto(string texto, double tamanho, Color cor, FontWeight peso = FontWeight.Normal, bool quebrar = false) => new()
    {
        Text = texto,
        FontSize = tamanho,
        Foreground = Tema.B(cor),
        FontWeight = peso,
        TextWrapping = quebrar ? TextWrapping.Wrap : TextWrapping.NoWrap,
        VerticalAlignment = VerticalAlignment.Center,
    };

    public static TextBlock Icone(string codigo, double tamanho, Color cor) => new()
    {
        Text = codigo,
        FontFamily = Tema.Icones,
        FontSize = tamanho,
        Foreground = Tema.B(cor),
        VerticalAlignment = VerticalAlignment.Center,
        HorizontalAlignment = HorizontalAlignment.Center,
    };

    public static Border Cartao(Control conteudo, double padding = 18) => new()
    {
        Background = Tema.B(Tema.Cartao),
        BorderBrush = Tema.B(Tema.Borda),
        BorderThickness = new Thickness(1),
        CornerRadius = new CornerRadius(14),
        Padding = new Thickness(padding),
        Child = conteudo,
    };

    public static StackPanel Linha(double espaco, params Control[] filhos)
    {
        var p = new StackPanel { Orientation = Orientation.Horizontal, Spacing = espaco };
        foreach (var f in filhos) p.Children.Add(f);
        return p;
    }

    public static StackPanel Coluna(double espaco, params Control[] filhos)
    {
        var p = new StackPanel { Orientation = Orientation.Vertical, Spacing = espaco };
        foreach (var f in filhos) p.Children.Add(f);
        return p;
    }

    public static Control Cabecalho(string titulo, string subtitulo) =>
        Coluna(2, Texto(titulo, 24, Colors.White, FontWeight.Bold), Texto(subtitulo, 13, Tema.Muted, quebrar: true));

    public static Control TituloSecao(string texto, string icone) =>
        Linha(8, Icone(icone, 20, Tema.Primaria), Texto(texto, 16, Colors.White, FontWeight.SemiBold));
}

/// <summary>Botão "pílula" (ft.Button preenchido ou ft.OutlinedButton do Flet).</summary>
internal sealed class Pilula : Border
{
    readonly Color cor, corTexto;
    readonly bool contorno;
    bool dentro, apertado;
    public event Action? Clique;

    public Pilula(string texto, string icone = "", Color? cor = null, Color? corTexto = null, bool contorno = false, double altura = 46)
    {
        this.contorno = contorno;
        this.cor = cor ?? Tema.Primaria;
        this.corTexto = corTexto ?? (contorno ? Tema.ContornoTexto : Tema.TextoEscuro);
        Height = altura;
        CornerRadius = new CornerRadius(altura / 2);
        BorderThickness = new Thickness(contorno ? 1 : 0);
        Cursor = new Cursor(StandardCursorType.Hand);
        Padding = new Thickness(icone == "" ? 24 : 16, 0, 24, 0);
        Transitions = Tema.TransicaoFundo();
        var linha = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
        if (icone != "") linha.Children.Add(Ui.Icone(icone, 18, this.corTexto));
        linha.Children.Add(Ui.Texto(texto, 14, this.corTexto, FontWeight.Medium));
        Child = linha;
        if (!contorno)
            BoxShadow = new BoxShadows(new BoxShadow { Blur = 3, OffsetY = 1, Color = Color.Parse("#70000000") });
        Pintar();
        PointerEntered += (_, _) => { dentro = true; Pintar(); };
        PointerExited += (_, _) => { dentro = false; apertado = false; Pintar(); };
        PointerPressed += (_, e) => { if (e.GetCurrentPoint(this).Properties.IsLeftButtonPressed) { apertado = true; Pintar(); } };
        PointerReleased += (_, _) => { bool clicou = apertado && dentro; apertado = false; Pintar(); if (clicou) Clique?.Invoke(); };
    }

    void Pintar()
    {
        if (contorno)
        {
            Background = Tema.B(apertado ? Tema.ComAlfa(corTexto, 0.18) : dentro ? Tema.ComAlfa(corTexto, 0.08) : Colors.Transparent);
            BorderBrush = Tema.B(dentro ? Tema.ComAlfa(Tema.ContornoTexto, 0.8) : Tema.ContornoBorda);
        }
        else
        {
            Background = Tema.B(apertado ? Tema.Escurecer(cor, 0.2) : dentro ? Tema.Clarear(cor, 0.12) : cor);
        }
    }
}

/// <summary>Botão redondo só com ícone (limpar/expandir console).</summary>
internal sealed class BotaoIcone : Border
{
    public event Action? Clique;
    readonly TextBlock icone;
    public string Glifo { set => icone.Text = value; }

    public BotaoIcone(string glifo)
    {
        Width = Height = 40;
        CornerRadius = new CornerRadius(20);
        Background = Brushes.Transparent;
        Cursor = new Cursor(StandardCursorType.Hand);
        Transitions = Tema.TransicaoFundo();
        icone = Ui.Icone(glifo, 22, Tema.Muted);
        Child = icone;
        PointerEntered += (_, _) => Background = Tema.B(Color.Parse("#14ffffff"));
        PointerExited += (_, _) => Background = Brushes.Transparent;
        PointerReleased += (_, _) => Clique?.Invoke();
    }
}

/// <summary>Barra de progresso com animação (valor &lt; 0 = "trabalhando", sem porcentagem).</summary>
internal sealed class Barra : Border
{
    readonly Border indicador;
    readonly Canvas trilho;
    readonly DispatcherTimer animacao;
    double valor;
    double fase;

    public Barra(Color cor, double altura = 8, double raio = 0)
    {
        Height = altura;
        CornerRadius = new CornerRadius(raio);
        Background = Tema.B(Tema.Trilho);
        ClipToBounds = true;
        indicador = new Border
        {
            Height = altura,
            CornerRadius = new CornerRadius(raio),
            Background = Tema.B(cor),
            Transitions = new Transitions { new DoubleTransition { Property = WidthProperty, Duration = TimeSpan.FromMilliseconds(400), Easing = new Avalonia.Animation.Easings.CubicEaseOut() } },
        };
        trilho = new Canvas();
        trilho.Children.Add(indicador);
        Child = trilho;
        animacao = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(16) };
        animacao.Tick += (_, _) =>
        {
            fase = (fase + 16.0 / 1600.0) % 1.0;
            double w = Bounds.Width;
            indicador.Width = w * 0.35;
            Canvas.SetLeft(indicador, w * 1.35 * fase - indicador.Width);
        };
        SizeChanged += (_, _) => Atualizar();
    }

    public Color Cor { set => indicador.Background = Tema.B(value); }

    public double Valor
    {
        get => valor;
        set { valor = value; Atualizar(); }
    }

    void Atualizar()
    {
        if (valor < 0)
        {
            if (!animacao.IsEnabled) { indicador.Transitions = null; animacao.Start(); }
            return;
        }
        if (animacao.IsEnabled)
        {
            animacao.Stop();
            indicador.Transitions = new Transitions { new DoubleTransition { Property = WidthProperty, Duration = TimeSpan.FromMilliseconds(400), Easing = new Avalonia.Animation.Easings.CubicEaseOut() } };
        }
        Canvas.SetLeft(indicador, 0);
        indicador.Width = Math.Max(0, Bounds.Width * Math.Clamp(valor, 0, 1));
    }
}

/// <summary>Item da barra lateral (fundo e borda azul quando selecionado).</summary>
internal sealed class ItemMenu : Border
{
    readonly TextBlock icone;
    readonly Border marca;
    bool ativo, dentro;
    public event Action? Clique;

    public ItemMenu(string texto, string glifo)
    {
        Height = 46;
        CornerRadius = new CornerRadius(10);
        ClipToBounds = true;
        Cursor = new Cursor(StandardCursorType.Hand);
        Transitions = Tema.TransicaoFundo(180);
        icone = Ui.Icone(glifo, 20, Tema.Muted);
        icone.Transitions = new Transitions { new BrushTransition { Property = TextBlock.ForegroundProperty, Duration = TimeSpan.FromMilliseconds(180) } };
        marca = new Border
        {
            Width = 0,
            Background = Tema.B(Tema.Primaria),
            HorizontalAlignment = HorizontalAlignment.Left,
            Transitions = new Transitions { new DoubleTransition { Property = WidthProperty, Duration = TimeSpan.FromMilliseconds(180) } },
        };
        var linha = Ui.Linha(12, icone, Ui.Texto(texto, 14, Colors.White, FontWeight.Medium));
        linha.Margin = new Thickness(16, 0, 16, 0);
        linha.VerticalAlignment = VerticalAlignment.Center;
        var g = new Grid();
        g.Children.Add(linha);
        g.Children.Add(marca);
        Child = g;
        Pintar();
        PointerEntered += (_, _) => { dentro = true; Pintar(); };
        PointerExited += (_, _) => { dentro = false; Pintar(); };
        PointerReleased += (_, _) => Clique?.Invoke();
    }

    public bool Ativo { set { ativo = value; Pintar(); } }

    void Pintar()
    {
        Background = Tema.B(ativo ? Tema.MenuAtivo : dentro ? Color.Parse("#0dffffff") : Colors.Transparent);
        icone.Foreground = Tema.B(ativo ? Tema.Primaria : Tema.Muted);
        marca.Width = ativo ? 3 : 0;
    }
}

internal sealed class Chip : Border
{
    readonly TextBlock texto;
    public Chip(string t, Color cor)
    {
        CornerRadius = new CornerRadius(10);
        Padding = new Thickness(10, 3, 10, 3);
        VerticalAlignment = VerticalAlignment.Center;
        texto = Ui.Texto(t, 11, Tema.TextoEscuro, FontWeight.SemiBold);
        Child = texto;
        Background = Tema.B(cor);
    }

    public void Definir(string t, Color cor) { texto.Text = t; Background = Tema.B(cor); }
}
