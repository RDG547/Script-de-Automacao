//! AutoTEC Plus v5.1.3 — versão Rust (interface Slint).
//!
//! A interface tem o mesmo visual da versão Python/Flet. Todo o trabalho é
//! feito pelo motor nativo (autotec-engine, embutido neste executável): no modo
//! Terminal ele mostra exatamente o mesmo terminal da versão Python e, na
//! interface gráfica, manda o mesmo texto (com cores) para o console da tela.

use slint::{Color, ComponentHandle, Model, ModelRc, SharedString, VecModel};
use std::cell::RefCell;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{ChildStdin, Command, Stdio};
use std::rc::Rc;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

slint::include_modules!();

const VERSAO: &str = "5.1.3";
const MAX_LINHAS_CONSOLE: usize = 2500;
const ALTURA_LINHA: f32 = 18.0;

// ---------------------------------------------------------------------------
// Motor embutido
// ---------------------------------------------------------------------------

static MOTOR: &[u8] = include_bytes!("autotec-engine.bin");

fn motor() -> PathBuf {
    let nome = if cfg!(windows) { "autotec-engine.exe" } else { "autotec-engine" };
    let vizinho = std::env::current_exe().unwrap_or_default().with_file_name(nome);
    if std::fs::metadata(&vizinho).map(|m| m.len() > 1024).unwrap_or(false) {
        return vizinho;
    }
    let pasta = std::env::temp_dir().join("AutoTEC").join(VERSAO);
    let _ = std::fs::create_dir_all(&pasta);
    let destino = pasta.join(nome);
    let atual = std::fs::metadata(&destino).map(|m| m.len() == MOTOR.len() as u64).unwrap_or(false);
    if !atual {
        let _ = std::fs::write(&destino, MOTOR);
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let _ = std::fs::set_permissions(&destino, std::fs::Permissions::from_mode(0o755));
    }
    destino
}

/// Motor sem janela de console extra (Windows).
fn comando_motor() -> Command {
    #[allow(unused_mut)]
    let mut c = Command::new(motor());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000);
    }
    c
}

// ---------------------------------------------------------------------------
// Administrador e modo Terminal
// ---------------------------------------------------------------------------

#[cfg(windows)]
fn garantir_admin(args: &[String]) {
    use std::os::windows::ffi::OsStrExt;
    #[link(name = "shell32")]
    extern "system" {
        fn IsUserAnAdmin() -> i32;
        fn ShellExecuteW(hwnd: isize, op: *const u16, file: *const u16, params: *const u16, dir: *const u16, show: i32) -> isize;
    }
    if unsafe { IsUserAnAdmin() } != 0 {
        return;
    }
    let exe = std::env::current_exe().expect("executável");
    let exe: Vec<u16> = exe.as_os_str().encode_wide().chain(Some(0)).collect();
    let op: Vec<u16> = "runas".encode_utf16().chain(Some(0)).collect();
    let params: Vec<u16> = args.join(" ").encode_utf16().chain(Some(0)).collect();
    let r = unsafe { ShellExecuteW(0, op.as_ptr(), exe.as_ptr(), params.as_ptr(), std::ptr::null(), 1) };
    std::process::exit(if r > 32 { 0 } else { 1 });
}

/// Esconde a janela preta do terminal quando a interface gráfica abre (ela já
/// tem o console dentro). Só se a janela foi aberta para este programa, e não
/// um CMD em que o usuário digitou o comando. O console continua existindo.
#[cfg(windows)]
fn ocultar_console() {
    #[link(name = "kernel32")]
    extern "system" {
        fn GetConsoleWindow() -> isize;
        fn GetConsoleProcessList(lista: *mut u32, total: u32) -> u32;
    }
    #[link(name = "user32")]
    extern "system" {
        fn ShowWindow(hwnd: isize, cmd: i32) -> i32;
    }
    unsafe {
        let janela = GetConsoleWindow();
        let mut lista = [0u32; 8];
        let total = GetConsoleProcessList(lista.as_mut_ptr(), lista.len() as u32);
        if janela != 0 && total == 1 {
            ShowWindow(janela, 6); // SW_MINIMIZE (Windows Terminal)
            ShowWindow(janela, 0); // SW_HIDE (console clássico)
        }
    }
}

#[cfg(not(windows))]
fn ocultar_console() {}

/// Linux: reabre o programa como root pelo pkexec (como a versão Python).
/// No AppImage, o root não enxerga a montagem FUSE do usuário: reabre o
/// próprio .AppImage extraindo para a pasta temporária.
#[cfg(not(windows))]
fn garantir_admin(args: &[String]) {
    use std::os::unix::fs::MetadataExt;
    let root = std::fs::metadata("/proc/self").map(|m| m.uid() == 0).unwrap_or(false);
    if root || std::env::var_os("AUTOTEC_SEM_ELEVAR").is_some() {
        return;
    }
    let no_path = |p: &str| std::env::var_os("PATH").map(|v| std::env::split_paths(&v).any(|d| d.join(p).is_file())).unwrap_or(false);
    let programa = if no_path("pkexec") { "pkexec" } else if no_path("sudo") { "sudo" } else { return };
    let appimage = std::env::var_os("APPIMAGE").map(PathBuf::from).filter(|p| p.is_file());
    let exe = appimage.clone().or_else(|| std::env::current_exe().ok()).expect("executável");
    let mut c = Command::new(programa);
    if programa == "sudo" {
        c.arg("--");
    }
    c.arg("env");
    let casa = std::env::var("HOME").unwrap_or_default();
    let display = std::env::var("DISPLAY").unwrap_or_else(|_| ":0".into());
    let xauth = std::env::var("XAUTHORITY").unwrap_or_else(|_| format!("{casa}/.Xauthority"));
    c.arg(format!("DISPLAY={display}")).arg(format!("XAUTHORITY={xauth}"));
    c.args(["GDK_BACKEND=x11", "NO_AT_BRIDGE=1", "AUTOTEC_SEM_ELEVAR=1"]);
    for var in ["LANG", "LC_ALL", "TERM", "COLORTERM"] {
        if let Ok(v) = std::env::var(var) {
            c.arg(format!("{var}={v}"));
        }
    }
    if appimage.is_some() {
        c.arg("APPIMAGE_EXTRACT_AND_RUN=1");
    }
    c.arg(exe).args(args);
    let codigo = c.status().ok().and_then(|s| s.code()).unwrap_or(1);
    std::process::exit(codigo);
}

fn eh_admin() -> bool {
    comando_motor()
        .arg("--info")
        .output()
        .map(|o| String::from_utf8_lossy(&o.stdout).starts_with("@@INFO|1|"))
        .unwrap_or(false)
}

/// Aberto pela área de trabalho do Linux (sem terminal e com tela gráfica)?
fn aberto_pela_area_de_trabalho() -> bool {
    use std::io::IsTerminal;
    !std::io::stdin().is_terminal()
        && !std::io::stdout().is_terminal()
        && (std::env::var_os("DISPLAY").is_some() || std::env::var_os("WAYLAND_DISPLAY").is_some())
}

/// Roda o modo Terminal no mesmo console (como a versão Python).
fn rodar_terminal() -> i32 {
    if !cfg!(windows) && aberto_pela_area_de_trabalho() {
        // Aberto pela área de trabalho do Linux: abre um emulador de terminal
        let m = motor();
        for (prog, arg) in [("x-terminal-emulator", "-e"), ("gnome-terminal", "--"), ("konsole", "-e"), ("xfce4-terminal", "-x"), ("xterm", "-e")] {
            if Command::new(prog).arg(arg).arg(&m).arg("--terminal").spawn().is_ok() {
                return 0;
            }
        }
    }
    Command::new(motor()).arg("--terminal").status().ok().and_then(|s| s.code()).unwrap_or(1)
}

// ---------------------------------------------------------------------------
// Console colorido (mesmas cores ANSI do console da versão Python)
// ---------------------------------------------------------------------------

fn cor_hex(h: u32) -> Color {
    Color::from_rgb_u8((h >> 16) as u8, (h >> 8) as u8, h as u8)
}

/// Paleta "Campbell" do console do Windows (igual ao CORES_ANSI do interface.py).
fn cor_ansi(codigo: u32) -> Option<Color> {
    let h = match codigo {
        30 => 0x0C0C0C,
        31 | 91 => 0xE74856,
        32 | 92 => 0x16C60C,
        33 => 0xC19C00,
        34 | 94 => 0x3B78FF,
        35 | 95 => 0xB4009E,
        36 => 0x3A96DD,
        37 => 0xCCCCCC,
        90 => 0x767676,
        93 => 0xF9F1A5,
        96 => 0x61D6D6,
        97 => 0xF2F2F2,
        _ => return None,
    };
    Some(cor_hex(h))
}

fn linha_colorida(texto: &str) -> Linha {
    let padrao = cor_hex(0xCCCCCC);
    let mut trechos: Vec<Trecho> = Vec::new();
    let mut cor = padrao;
    let mut atual = String::new();
    let mut coluna_inicio = 0i32;
    let mut coluna = 0i32;
    let mut chars = texto.chars().peekable();
    // Fecha o trecho atual (sem os espaços, que viram só a posição do próximo)
    let fechar = |t: &mut String, c: Color, inicio: i32, v: &mut Vec<Trecho>| {
        let sem_esq = t.trim_start_matches(' ');
        let desloc = (t.chars().count() - sem_esq.chars().count()) as i32;
        let limpo = sem_esq.trim_end_matches(' ');
        if !limpo.is_empty() {
            v.push(Trecho { texto: SharedString::from(limpo), cor: c, coluna: inicio + desloc });
        }
        t.clear();
    };
    while let Some(c) = chars.next() {
        if c == '\x1b' && chars.peek() == Some(&'[') {
            chars.next();
            let mut params = String::new();
            let mut comando = ' ';
            for d in chars.by_ref() {
                if d.is_ascii_alphabetic() {
                    comando = d;
                    break;
                }
                params.push(d);
            }
            if comando == 'm' {
                fechar(&mut atual, cor, coluna_inicio, &mut trechos);
                coluna_inicio = coluna;
                for p in params.split(';') {
                    let n: u32 = p.parse().unwrap_or(0);
                    if n == 0 || n == 39 {
                        cor = padrao;
                    } else if let Some(nova) = cor_ansi(n) {
                        cor = nova;
                    }
                }
            }
        } else if c == '\t' {
            atual.push_str("    ");
            coluna += 4;
        } else if c >= ' ' {
            atual.push(c);
            coluna += 1;
        }
    }
    fechar(&mut atual, cor, coluna_inicio, &mut trechos);
    Linha { trechos: ModelRc::new(VecModel::from(trechos)) }
}

// ---------------------------------------------------------------------------
// Estado da interface
// ---------------------------------------------------------------------------

const PROGRAMAS: [(&str, &str, &str, &str); 6] = [
    ("reader", "Adobe Acrobat Reader", "Leitor de PDF", "Leitor de PDF"),
    ("chrome", "Google Chrome", "Navegador", "Navegador"),
    ("firefox", "Mozilla Firefox", "Navegador", "Navegador"),
    ("winrar", "WinRAR", "Compactador de arquivos", "Compactador de arquivos"),
    ("vlc", "VLC Media Player", "Player de vídeo e música", "Player de vídeo e música"),
    ("office", "Microsoft Office", "Word, Excel e PowerPoint", "No Linux instala o LibreOffice"),
];

fn titulo_acao(acao: &str) -> &'static str {
    match acao {
        "script_completo" => "Script completo",
        "ativar_windows" => "Ativação do Windows",
        "ativar_office" => "Ativação do Office",
        "instalar_softwares" => "Instalação de softwares",
        "atualizar_sistema" => "Atualização do sistema",
        "desempenho_completo" => "Configurações de desempenho",
        "desativar_servicos" => "Desativação de serviços",
        "aparencia" => "Aparência para melhor desempenho",
        _ => "Ação",
    }
}

fn formatar_tempo(segundos: f64) -> String {
    let s = segundos.max(0.0) as u64;
    let (h, m, s) = (s / 3600, (s % 3600) / 60, s % 60);
    if h > 0 {
        format!("{h:02}:{m:02}:{s:02}")
    } else {
        format!("{m:02}:{s:02}")
    }
}

struct Estado {
    ocupado: AtomicBool,
    entrada: Mutex<Option<ChildStdin>>,
    pendente: Mutex<Option<(String, String)>>,
    aviso_geracao: AtomicU64,
}

fn mostrar_aviso(ui: &Dashboard, estado: &Arc<Estado>, texto: &str, cor: Color) {
    let g = estado.aviso_geracao.fetch_add(1, Ordering::SeqCst) + 1;
    ui.set_aviso_texto(texto.into());
    ui.set_aviso_cor(cor);
    ui.set_aviso_visivel(true);
    let w = ui.as_weak();
    let e = estado.clone();
    slint::Timer::single_shot(Duration::from_millis(2500), move || {
        if e.aviso_geracao.load(Ordering::SeqCst) == g {
            if let Some(u) = w.upgrade() {
                u.set_aviso_visivel(false);
            }
        }
    });
}

struct Console {
    modelo: Rc<VecModel<Linha>>,
}

impl Console {
    fn adicionar(&self, ui: &Dashboard, texto: &str) {
        self.modelo.push(linha_colorida(texto));
        let excesso = self.modelo.row_count().saturating_sub(MAX_LINHAS_CONSOLE);
        for _ in 0..excesso {
            self.modelo.remove(0);
        }
        rolar_console_para_o_fim(ui, self.modelo.row_count());
    }
}

/// Rolagem automática até a última linha (como o auto_scroll do Flet).
fn rolar_console_para_o_fim(ui: &Dashboard, linhas: usize) {
    let total = linhas as f32 * ALTURA_LINHA;
    let visivel = ui.get_console_visivel();
    if visivel > 0.0 {
        ui.set_console_y((visivel - total).min(0.0));
    }
}

fn atualizar_instalados(ui: &Dashboard, programas: &Rc<VecModel<Programa>>, instalados: &str) {
    let lista: Vec<&str> = instalados.split(',').filter(|s| !s.is_empty()).collect();
    for i in 0..programas.row_count() {
        if let Some(mut p) = programas.row_data(i) {
            p.instalado = lista.contains(&p.id.as_str());
            programas.set_row_data(i, p);
        }
    }
    let _ = ui;
}

fn main() -> Result<(), slint::PlatformError> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.iter().any(|a| a == "--version") {
        println!("{VERSAO}");
        return Ok(());
    }
    garantir_admin(&args);
    if args.iter().any(|a| a == "--terminal") {
        std::process::exit(rodar_terminal());
    }

    let ui = Dashboard::new()?;
    let launcher = Launcher::new()?;
    // Fonte do console: Consolas no Windows (igual ao Python); no Linux uma
    // monoespaçada com os caracteres de moldura (╔═╗) e blocos (█).
    if !cfg!(windows) {
        ui.global::<Tema>().set_fonte_console("DejaVu Sans Mono".into());
    }
    let escolha_terminal = Rc::new(RefCell::new(false));

    // ------------------------------------------------------------- launcher
    launcher.set_versao(VERSAO.into());
    launcher.set_admin(eh_admin());
    {
        let l = launcher.as_weak();
        let u = ui.as_weak();
        launcher.on_interface_grafica(move || {
            if let Some(u) = u.upgrade() {
                let _ = u.show();
                u.window().set_maximized(true);
                ocultar_console();
            }
            if let Some(l) = l.upgrade() {
                let _ = l.hide();
            }
        });
        let l = launcher.as_weak();
        let t = escolha_terminal.clone();
        launcher.on_terminal(move || {
            *t.borrow_mut() = true;
            if let Some(l) = l.upgrade() {
                let _ = l.hide();
            }
        });
    }

    // ------------------------------------------------------------- painel
    let estado = Arc::new(Estado {
        ocupado: AtomicBool::new(false),
        entrada: Mutex::new(None),
        pendente: Mutex::new(None),
        aviso_geracao: AtomicU64::new(0),
    });
    let console = Rc::new(Console { modelo: Rc::new(VecModel::default()) });
    ui.set_console(ModelRc::from(console.modelo.clone()));
    ui.set_versao(VERSAO.into());
    ui.set_windows(cfg!(windows));

    let programas: Rc<VecModel<Programa>> = Rc::new(VecModel::from(
        PROGRAMAS
            .iter()
            .map(|(id, nome, d_win, d_linux)| Programa {
                id: (*id).into(),
                nome: (*nome).into(),
                descricao: (if cfg!(windows) { *d_win } else { *d_linux }).into(),
                instalado: false,
                marcado: false,
            })
            .collect::<Vec<_>>(),
    ));
    ui.set_programas(ModelRc::from(programas.clone()));

    // Informações do sistema (administrador, nome, núcleos, perfil sugerido)
    if let Ok(o) = comando_motor().arg("--info").output() {
        let t = String::from_utf8_lossy(&o.stdout).trim().to_owned();
        let p: Vec<&str> = t.split('|').collect();
        if p.len() >= 5 && p[0] == "@@INFO" {
            ui.set_admin(p[1] == "1");
            ui.set_so_nome(p[2].into());
            ui.set_recomendado(p[3].into());
            ui.set_nucleos(p[4].parse().unwrap_or(1));
            atualizar_instalados(&ui, &programas, p.get(5).copied().unwrap_or(""));
        }
    }

    // Mesmas boas-vindas do modo Terminal
    if let Ok(o) = comando_motor().arg("--banner").output() {
        for l in String::from_utf8_lossy(&o.stdout).lines() {
            console.adicionar(&ui, l);
        }
    }
    console.adicionar(&ui, "\x1b[90mInterface gráfica iniciada. Tudo o que aparece aqui é o mesmo conteúdo do modo Terminal.\x1b[0m");

    // Métricas em tempo real (uma leitura por segundo)
    {
        let w = ui.as_weak();
        thread::spawn(move || {
            let Ok(mut filho) = comando_motor().arg("--metrics-stream").stdout(Stdio::piped()).stdin(Stdio::null()).spawn() else {
                return;
            };
            let Some(saida) = filho.stdout.take() else { return };
            for linha in BufReader::new(saida).lines().map_while(Result::ok) {
                let p: Vec<String> = linha.split('|').map(str::to_owned).collect();
                if p.len() < 10 || p[0] != "@@METRICS" {
                    continue;
                }
                let w = w.clone();
                if slint::invoke_from_event_loop(move || {
                    if let Some(u) = w.upgrade() {
                        u.set_cpu(p[1].parse().unwrap_or(0.0));
                        u.set_ram(p[2].parse().unwrap_or(0.0));
                        u.set_disco(p[3].parse().unwrap_or(0.0));
                        u.set_ram_txt(format!("{} / {} GB", p[5], p[6]).into());
                        u.set_disco_txt(format!("{} / {} GB", p[7], p[8]).into());
                    }
                })
                .is_err()
                {
                    break;
                }
            }
            let _ = filho.kill();
        });
    }

    // ------------------------------------------------------------- ações
    let iniciar: Rc<dyn Fn(String, String, String)> = {
        let w = ui.as_weak();
        let estado = estado.clone();
        let console = console.clone();
        let programas = programas.clone();
        Rc::new(move |acao: String, perfil: String, apps: String| {
            let Some(u) = w.upgrade() else { return };
            if estado.ocupado.swap(true, Ordering::SeqCst) {
                return;
            }
            let mut cmd = comando_motor();
            cmd.arg(&acao).arg(&perfil);
            if !apps.is_empty() {
                cmd.arg(&apps);
            }
            cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
            let mut filho = match cmd.spawn() {
                Ok(f) => f,
                Err(e) => {
                    estado.ocupado.store(false, Ordering::SeqCst);
                    console.adicionar(&u, &format!("\x1b[31m✗ Não foi possível iniciar o motor: {e}\x1b[0m"));
                    return;
                }
            };
            *estado.entrada.lock().unwrap() = filho.stdin.take();
            u.set_ocupado(true);
            u.set_prog_visivel(true);
            u.set_prog_estado("executando".into());
            u.set_prog_titulo(titulo_acao(&acao).into());
            u.set_prog_pct(-1.0);
            u.set_prog_caminho("Preparando...".into());
            u.set_prog_detalhe("".into());
            u.set_prog_tempos("".into());
            u.set_prog_tempos_aviso(false);

            let saida = filho.stdout.take();
            let erros = filho.stderr.take();
            let w2 = w.clone();
            let estado2 = estado.clone();
            let console_fn = {
                let w = w.clone();
                move |linha: String| {
                    let w = w.clone();
                    let _ = slint::invoke_from_event_loop(move || {
                        if let Some(u) = w.upgrade() {
                            CONSOLE.with(|c| {
                                if let Some(c) = c.borrow().as_ref() {
                                    c.adicionar(&u, &linha);
                                }
                            });
                        }
                    });
                }
            };
            if let Some(e) = erros {
                let f = console_fn.clone();
                thread::spawn(move || {
                    for l in BufReader::new(e).lines().map_while(Result::ok) {
                        f(l);
                    }
                });
            }
            let instalar = acao == "instalar_softwares" || acao == "script_completo";
            let _ = &programas;
            thread::spawn(move || {
                let mut terminou = false;
                if let Some(s) = saida {
                    for linha in BufReader::new(s).lines().map_while(Result::ok) {
                        if let Some(resto) = linha.strip_prefix("@@STATUS|") {
                            let p: Vec<String> = resto.split('|').map(str::to_owned).collect();
                            if p.len() < 7 {
                                continue;
                            }
                            let w = w2.clone();
                            let _ = slint::invoke_from_event_loop(move || {
                                let Some(u) = w.upgrade() else { return };
                                u.set_prog_pct(p[1].parse::<f32>().unwrap_or(-1.0));
                                u.set_prog_caminho(if p[2].is_empty() { "Preparando...".into() } else { p[2].clone().into() });
                                u.set_prog_detalhe(p[3].clone().into());
                                let total: f64 = p[4].parse().unwrap_or(0.0);
                                let etapa: f64 = p[5].parse().unwrap_or(0.0);
                                let parado: f64 = p[6].parse().unwrap_or(0.0);
                                let mut tempos = format!(
                                    "Tempo total: {}   •   Nesta etapa: {}   •   ",
                                    formatar_tempo(total),
                                    formatar_tempo(etapa)
                                );
                                if parado >= 30.0 {
                                    tempos += &format!(
                                        "Sem nova saída há {} — o processo continua rodando; se quiser seguir sem esta etapa, use \"Pular etapa\".",
                                        formatar_tempo(parado)
                                    );
                                    u.set_prog_tempos_aviso(true);
                                } else {
                                    tempos += "Atividade recente ✓";
                                    u.set_prog_tempos_aviso(false);
                                }
                                u.set_prog_tempos(tempos.into());
                            });
                        } else if let Some(resto) = linha.strip_prefix("@@DONE|") {
                            terminou = true;
                            let p: Vec<String> = resto.splitn(3, '|').map(str::to_owned).collect();
                            let w = w2.clone();
                            let e = estado2.clone();
                            let _ = slint::invoke_from_event_loop(move || {
                                let Some(u) = w.upgrade() else { return };
                                finalizar(&u, &e, p.first().map(String::as_str).unwrap_or("erro"), p.get(1).map(String::as_str).unwrap_or(""), p.get(2).and_then(|t| t.parse().ok()).unwrap_or(0.0));
                            });
                        } else {
                            console_fn(linha);
                        }
                    }
                }
                let _ = filho.wait();
                let w = w2.clone();
                let e = estado2.clone();
                let _ = slint::invoke_from_event_loop(move || {
                    let Some(u) = w.upgrade() else { return };
                    if !terminou && e.ocupado.load(Ordering::SeqCst) {
                        finalizar(&u, &e, "erro", "O motor terminou sem concluir a tarefa.", 0.0);
                    }
                    if instalar {
                        if let Ok(o) = comando_motor().arg("--info").output() {
                            let t = String::from_utf8_lossy(&o.stdout).trim().to_owned();
                            if let Some(lista) = t.split('|').nth(5) {
                                PROGRAMAS_MODELO.with(|m| {
                                    if let Some(m) = m.borrow().as_ref() {
                                        atualizar_instalados(&u, m, lista);
                                    }
                                });
                            }
                        }
                    }
                });
            });
        })
    };
    CONSOLE.with(|c| *c.borrow_mut() = Some(console.clone()));
    PROGRAMAS_MODELO.with(|m| *m.borrow_mut() = Some(programas.clone()));

    let pedir_acao: Rc<dyn Fn(String, String)> = {
        let w = ui.as_weak();
        let estado = estado.clone();
        let console = console.clone();
        let iniciar = iniciar.clone();
        Rc::new(move |acao: String, apps: String| {
            let Some(u) = w.upgrade() else { return };
            if estado.ocupado.load(Ordering::SeqCst) {
                mostrar_aviso(&u, &estado, "Já existe uma tarefa em andamento. Pule ou cancele antes de iniciar outra.", cor_hex(0xffa726));
                return;
            }
            let so_windows = !matches!(acao.as_str(), "instalar_softwares" | "atualizar_sistema");
            if so_windows && !cfg!(windows) {
                console.adicionar(&u, &format!("\x1b[33m⚠ '{}' depende de recursos exclusivos do Windows.\x1b[0m", titulo_acao(&acao)));
                mostrar_aviso(&u, &estado, "Recurso exclusivo do Windows", cor_hex(0xffa726));
                return;
            }
            if matches!(acao.as_str(), "script_completo" | "instalar_softwares" | "atualizar_sistema" | "desempenho_completo") {
                *estado.pendente.lock().unwrap() = Some((acao, apps));
                u.set_dialogo_perfil(true);
            } else {
                iniciar(acao, "equilibrado".into(), apps);
            }
        })
    };

    {
        let p = pedir_acao.clone();
        ui.on_acao(move |acao| p(acao.to_string(), String::new()));
    }
    {
        let p = pedir_acao.clone();
        let w = ui.as_weak();
        let estado = estado.clone();
        let programas = programas.clone();
        ui.on_instalar(move |modo| {
            let Some(u) = w.upgrade() else { return };
            let lista: Vec<String> = programas
                .iter()
                .filter(|pr| modo == "todos" || pr.marcado)
                .map(|pr| pr.id.to_string())
                .collect();
            if lista.is_empty() {
                mostrar_aviso(&u, &estado, "Selecione pelo menos um software.", cor_hex(0xffa726));
                return;
            }
            p("instalar_softwares".into(), lista.join(","));
        });
    }
    {
        let w = ui.as_weak();
        let estado = estado.clone();
        let iniciar = iniciar.clone();
        ui.on_escolher_perfil(move |perfil| {
            if let Some(u) = w.upgrade() {
                u.set_dialogo_perfil(false);
            }
            if let Some((acao, apps)) = estado.pendente.lock().unwrap().take() {
                iniciar(acao, perfil.to_string(), apps);
            }
        });
    }
    {
        let w = ui.as_weak();
        let e = estado.clone();
        ui.on_pular(move || enviar(&w, &e, "pular"));
        let w = ui.as_weak();
        let e = estado.clone();
        ui.on_cancelar(move || enviar(&w, &e, "cancelar"));
    }
    {
        let console = console.clone();
        ui.on_limpar_console(move || console.modelo.set_vec(Vec::new()));
    }
    {
        let modelo = programas.clone();
        ui.on_alternar_programa(move |i| {
            let i = i as usize;
            if let Some(mut p) = modelo.row_data(i) {
                p.marcado = !p.marcado;
                modelo.set_row_data(i, p);
            }
        });
        let modelo = programas.clone();
        ui.on_marcar_todos(move |valor| {
            for i in 0..modelo.row_count() {
                if let Some(mut p) = modelo.row_data(i) {
                    p.marcado = valor;
                    modelo.set_row_data(i, p);
                }
            }
        });
    }
    {
        // Fechar a janela no meio de uma tarefa cancela a tarefa (como no Python)
        let estado = estado.clone();
        ui.window().on_close_requested(move || {
            if estado.ocupado.load(Ordering::SeqCst) {
                if let Some(e) = estado.entrada.lock().unwrap().as_mut() {
                    let _ = writeln!(e, "cancelar");
                    let _ = e.flush();
                }
            }
            slint::CloseRequestResponse::HideWindow
        });
    }

    // Quando o console muda de tamanho (janela, expandir) ou ganha linhas, ele
    // continua mostrando a última linha.
    let rolagem = slint::Timer::default();
    {
        let w = ui.as_weak();
        let modelo = console.modelo.clone();
        let ultimo = RefCell::new((0usize, 0f32));
        rolagem.start(slint::TimerMode::Repeated, Duration::from_millis(150), move || {
            let Some(u) = w.upgrade() else { return };
            let agora = (modelo.row_count(), u.get_console_visivel());
            if agora != *ultimo.borrow() {
                *ultimo.borrow_mut() = agora;
                rolar_console_para_o_fim(&u, agora.0);
            }
        });
    }

    // A interface já abre maximizada (como a versão Python)
    ui.window().set_maximized(true);
    if args.iter().any(|a| a == "--gui") {
        ui.show()?;
        ui.window().set_maximized(true);
        ocultar_console();
    } else {
        launcher.show()?;
    }
    slint::run_event_loop()?;
    if *escolha_terminal.borrow() {
        std::process::exit(rodar_terminal());
    }
    Ok(())
}

thread_local! {
    static CONSOLE: RefCell<Option<Rc<Console>>> = const { RefCell::new(None) };
    static PROGRAMAS_MODELO: RefCell<Option<Rc<VecModel<Programa>>>> = const { RefCell::new(None) };
}

fn enviar(w: &slint::Weak<Dashboard>, estado: &Arc<Estado>, comando: &str) {
    let Some(u) = w.upgrade() else { return };
    if !estado.ocupado.load(Ordering::SeqCst) {
        mostrar_aviso(&u, estado, "Nenhuma tarefa em andamento.", cor_hex(0xffa726));
        return;
    }
    if let Some(e) = estado.entrada.lock().unwrap().as_mut() {
        let _ = writeln!(e, "{comando}");
        let _ = e.flush();
    }
}

fn finalizar(u: &Dashboard, estado: &Arc<Estado>, situacao: &str, mensagem: &str, tempo: f64) {
    estado.ocupado.store(false, Ordering::SeqCst);
    *estado.entrada.lock().unwrap() = None;
    u.set_ocupado(false);
    u.set_prog_estado(situacao.into());
    u.set_prog_pct(if situacao == "concluido" || situacao == "aviso" { 100.0 } else { 0.0 });
    let padrao = match situacao {
        "concluido" => "Tarefa finalizada.",
        "cancelado" => "Tarefa cancelada.",
        "aviso" => "Tarefa finalizada com falhas em alguma etapa.",
        _ => "A tarefa terminou com erro.",
    };
    u.set_prog_caminho(if mensagem.is_empty() { padrao.into() } else { mensagem.into() });
    u.set_prog_detalhe("Veja os detalhes no console.".into());
    u.set_prog_tempos(format!("Duração: {}", formatar_tempo(tempo)).into());
    u.set_prog_tempos_aviso(false);
}
