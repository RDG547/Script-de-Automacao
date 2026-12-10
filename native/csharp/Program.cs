// AutoTEC Plus v5.1.1 — versão C# (interface Avalonia).
//
// A interface tem o mesmo visual da versão Python/Flet (cores, ícones Material,
// botões arredondados, animações). Todo o trabalho é feito pelo motor nativo
// (autotec-engine, embutido neste executável): no modo Terminal ele mostra
// exatamente o mesmo terminal da versão Python.
using System.Diagnostics;
using Avalonia;

namespace AutoTEC;

internal static class Program
{
    public const string Versao = "5.1.1";

    /// <summary>Escolhido "Terminal / CMD" na janela inicial.</summary>
    public static bool ModoTerminal;

    [STAThread]
    public static int Main(string[] args)
    {
        if (args.Contains("--version")) { Console.WriteLine(Versao); return 0; }
        if (OperatingSystem.IsWindows() && !Motor.EhAdmin())
        {
            // Sempre como Administrador (igual à versão Python)
            try
            {
                var psi = new ProcessStartInfo(Environment.ProcessPath!) { UseShellExecute = true, Verb = "runas" };
                foreach (var a in args) psi.ArgumentList.Add(a);
                Process.Start(psi);
                return 0;
            }
            catch (Exception e) { Console.Error.WriteLine("Permissão de administrador negada ou cancelada: " + e.Message); return 1; }
        }
        if (args.Contains("--terminal")) return Motor.RodarTerminal();

        App.AbrirDiretoNoPainel = args.Contains("--gui");
        int codigo = AppBuilder.Configure<App>().UsePlatformDetect().LogToTrace()
            .StartWithClassicDesktopLifetime(args, Avalonia.Controls.ShutdownMode.OnExplicitShutdown);
        return ModoTerminal ? Motor.RodarTerminal() : codigo;
    }
}

/// <summary>Motor nativo (autotec-engine) embutido no executável.</summary>
internal static class Motor
{
    static string? caminho;

    public static string Caminho => caminho ??= Extrair();

    static string Extrair()
    {
        string nome = OperatingSystem.IsWindows() ? "autotec-engine.exe" : "autotec-engine";
        string vizinho = Path.Combine(AppContext.BaseDirectory, nome);
        if (File.Exists(vizinho) && new FileInfo(vizinho).Length > 1024) return vizinho;
        var asm = typeof(Motor).Assembly;
        string recurso = asm.GetManifestResourceNames().First(n => n.EndsWith("autotec-engine.bin"));
        string pasta = Path.Combine(Path.GetTempPath(), "AutoTEC-CSharp", Program.Versao);
        Directory.CreateDirectory(pasta);
        string destino = Path.Combine(pasta, nome);
        using (var origem = asm.GetManifestResourceStream(recurso)!)
        {
            if (!File.Exists(destino) || new FileInfo(destino).Length != origem.Length)
            {
                try
                {
                    using var arquivo = File.Create(destino);
                    origem.CopyTo(arquivo);
                }
                catch (IOException)
                {
                    // Outra cópia do programa está usando o arquivo: usa um nome próprio
                    destino = Path.Combine(pasta, $"{Environment.ProcessId}-{nome}");
                    origem.Position = 0;
                    using var arquivo = File.Create(destino);
                    origem.CopyTo(arquivo);
                }
            }
        }
        if (!OperatingSystem.IsWindows())
            File.SetUnixFileMode(destino, UnixFileMode.UserRead | UnixFileMode.UserWrite | UnixFileMode.UserExecute |
                                          UnixFileMode.GroupRead | UnixFileMode.GroupExecute | UnixFileMode.OtherRead | UnixFileMode.OtherExecute);
        return destino;
    }

    public static ProcessStartInfo Comando(params string[] args)
    {
        var psi = new ProcessStartInfo(Caminho)
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            StandardOutputEncoding = System.Text.Encoding.UTF8,
        };
        foreach (var a in args) psi.ArgumentList.Add(a);
        return psi;
    }

    public static string Saida(params string[] args)
    {
        try
        {
            using var p = Process.Start(Comando(args))!;
            string s = p.StandardOutput.ReadToEnd();
            p.WaitForExit(15000);
            return s;
        }
        catch { return ""; }
    }

    public static bool EhAdmin()
    {
        if (!OperatingSystem.IsWindows()) return Environment.UserName == "root" || Saida("--info").StartsWith("@@INFO|1|");
        using var id = System.Security.Principal.WindowsIdentity.GetCurrent();
        return new System.Security.Principal.WindowsPrincipal(id).IsInRole(System.Security.Principal.WindowsBuiltInRole.Administrator);
    }

    /// <summary>Modo Terminal no mesmo console, exatamente como a versão Python.</summary>
    public static int RodarTerminal()
    {
        bool areaDeTrabalho = Console.IsInputRedirected && Console.IsOutputRedirected &&
            (Environment.GetEnvironmentVariable("DISPLAY") != null || Environment.GetEnvironmentVariable("WAYLAND_DISPLAY") != null);
        if (!OperatingSystem.IsWindows() && areaDeTrabalho)
        {
            // Aberto pela área de trabalho do Linux: abre um emulador de terminal
            foreach (var (prog, arg) in new[] { ("x-terminal-emulator", "-e"), ("gnome-terminal", "--"), ("konsole", "-e"), ("xfce4-terminal", "-x"), ("xterm", "-e") })
            {
                try
                {
                    var t = new ProcessStartInfo(prog) { UseShellExecute = false };
                    t.ArgumentList.Add(arg); t.ArgumentList.Add(Caminho); t.ArgumentList.Add("--terminal");
                    Process.Start(t);
                    return 0;
                }
                catch { }
            }
        }
        var psi = new ProcessStartInfo(Caminho, "--terminal") { UseShellExecute = false };
        using var p = Process.Start(psi);
        if (p == null) return 1;
        p.WaitForExit();
        return p.ExitCode;
    }
}
