//! As ações do AutoTEC Plus (as mesmas do menu do Terminal e dos botões das
//! interfaces), com as mesmas etapas, mensagens e cores da versão Python.

use std::cell::RefCell;
use std::collections::VecDeque;
use std::path::PathBuf;
use std::process::Command;
use std::sync::atomic::Ordering;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use crate::console::{self, AMARELO, AZUL_CLARO, BRANCO, CIANO, RESET, VERDE, VERMELHO};
use crate::controle::{Sinal, CONTROLE};
use crate::metricas;
use crate::plataforma;
use crate::processos::{self, Opcoes};
use crate::progresso;

pub const WINDOWS: bool = cfg!(windows);

/// Programas instaláveis: (id, nome, descrição) — mesma ordem do Python.
pub const APPS: [(&str, &str); 6] = [
    ("reader", "Adobe Acrobat Reader"),
    ("chrome", "Google Chrome"),
    ("firefox", "Mozilla Firefox"),
    ("winrar", "WinRAR"),
    ("vlc", "VLC Media Player"),
    ("office", "Microsoft Office"),
];

pub const ACOES: [&str; 8] = [
    "script_completo",
    "ativar_windows",
    "ativar_office",
    "instalar_softwares",
    "atualizar_sistema",
    "desempenho_completo",
    "desativar_servicos",
    "aparencia",
];

/// Perfis de execução: (id, nome, máximo de tarefas de software).
pub const PERFIS: [(&str, &str, Option<usize>); 4] = [
    ("economico", "Econômico", Some(2)),
    ("equilibrado", "Equilibrado", Some(3)),
    ("turbo", "Turbo", Some(6)),
    ("automatico", "Automático", None),
];

pub fn nome_app(id: &str) -> &'static str {
    APPS.iter().find(|(i, _)| *i == id).map(|(_, n)| *n).unwrap_or("Programa")
}

pub fn titulo(acao: &str) -> &'static str {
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

pub fn so_windows(acao: &str) -> bool {
    !matches!(acao, "instalar_softwares" | "atualizar_sistema")
}

pub fn usa_perfil(acao: &str) -> bool {
    matches!(acao, "script_completo" | "instalar_softwares" | "atualizar_sistema" | "desempenho_completo")
}

pub fn nome_perfil(id: &str) -> &'static str {
    PERFIS.iter().find(|(i, _, _)| *i == id).map(|(_, n, _)| *n).unwrap_or("Equilibrado")
}

/// Quantas instalações podem rodar ao mesmo tempo neste perfil.
pub fn limite(perfil: &str) -> usize {
    match perfil {
        "economico" => 2,
        "equilibrado" => 3,
        "turbo" => 6,
        "automatico" => {
            let (cpu, ram) = metricas::uso_agora();
            if ram >= 85.0 || cpu >= 85.0 {
                2
            } else {
                limite(metricas::recomendado())
            }
        }
        _ => 0,
    }
}

// ---------------------------------------------------------------------------
// Caminhos dos programas (Windows), iguais aos do CONFIGURACAO_DE_SOFTWARE
// ---------------------------------------------------------------------------

fn caminhos(id: &str) -> Vec<PathBuf> {
    let pf = std::env::var("ProgramFiles").unwrap_or_else(|_| r"C:\Program Files".into());
    let pf86 = std::env::var("ProgramFiles(x86)").unwrap_or_else(|_| r"C:\Program Files (x86)".into());
    let local = std::env::var("LOCALAPPDATA").unwrap_or_default();
    let p = |base: &str, rel: &str| PathBuf::from(base).join(rel);
    match id {
        "reader" => vec![
            p(&pf, r"Adobe\Acrobat DC\Acrobat\Acrobat.exe"),
            p(&pf86, r"Adobe\Acrobat Reader DC\Reader\AcroRd32.exe"),
            p(&pf, r"Adobe\Acrobat Reader DC\Reader\AcroRd32.exe"),
            p(&pf86, r"Adobe\Acrobat DC\Acrobat\Acrobat.exe"),
        ],
        "chrome" => vec![
            p(&pf, r"Google\Chrome\Application\chrome.exe"),
            p(&pf86, r"Google\Chrome\Application\chrome.exe"),
            p(&local, r"Google\Chrome\Application\chrome.exe"),
        ],
        "firefox" => vec![p(&pf, r"Mozilla Firefox\firefox.exe"), p(&pf86, r"Mozilla Firefox\firefox.exe")],
        "winrar" => vec![p(&pf, r"WinRAR\WinRAR.exe"), p(&pf86, r"WinRAR\WinRAR.exe")],
        "vlc" => vec![p(&pf, r"VideoLAN\VLC\vlc.exe"), p(&pf86, r"VideoLAN\VLC\vlc.exe")],
        "office" => vec![
            p(&pf, r"Microsoft Office\root\Office16\WINWORD.EXE"),
            p(&pf86, r"Microsoft Office\root\Office16\WINWORD.EXE"),
        ],
        _ => vec![],
    }
}

/// O programa já está instalado? (só no Windows, como no Python)
pub fn instalado(id: &str) -> bool {
    WINDOWS && caminhos(id).iter().any(|c| c.exists())
}

pub fn instalados() -> Vec<&'static str> {
    APPS.iter().map(|(id, _)| *id).filter(|id| instalado(id)).collect()
}

// ---------------------------------------------------------------------------
// Etapas (pular só a etapa atual; cancelar encerra a ação)
// ---------------------------------------------------------------------------

/// Igual ao `with etapa(...)` do Python. Devolve None se a etapa foi pulada
/// ou a ação foi cancelada.
pub fn etapa<T>(nome: &str, indice: Option<usize>, total: Option<usize>, secao: bool, f: impl FnOnce(&Sinal) -> T) -> Option<T> {
    let pos = progresso::entrar(nome, indice, total);
    let sinal = CONTROLE.entrar();
    if secao {
        let prefixo = match (indice, total) {
            (Some(i), Some(t)) => format!("[{i}/{t}] "),
            _ => String::new(),
        };
        imprimir_secao(&format!("{prefixo}{nome}"));
    }
    let r = f(&sinal);
    let interrompida = sinal.load(Ordering::SeqCst);
    CONTROLE.sair(&sinal);
    progresso::sair(pos);
    if CONTROLE.cancelado() {
        return None;
    }
    if interrompida {
        console::aviso(&format!("Etapa pulada pelo usuário: {nome}"));
        return None;
    }
    Some(r)
}

pub fn imprimir_secao(titulo: &str) {
    let largura = 56usize;
    let mut texto = titulo.to_uppercase();
    if texto.chars().count() > largura - 2 {
        texto = texto.chars().take(largura - 3).collect::<String>() + "…";
    }
    console::imprimir(&format!("\n{AZUL_CLARO}╔{}╗{RESET}", "═".repeat(largura)));
    console::imprimir(&format!("{AZUL_CLARO}║{AMARELO}{}{AZUL_CLARO}║{RESET}", centralizar(&texto, largura)));
    console::imprimir(&format!("{AZUL_CLARO}╚{}╝{RESET}", "═".repeat(largura)));
}

/// str.center(largura) do Python.
pub fn centralizar(texto: &str, largura: usize) -> String {
    let n = texto.chars().count();
    if n >= largura {
        return texto.to_owned();
    }
    let sobra = largura - n;
    let esq = sobra / 2 + (sobra & largura & 1);
    format!("{}{texto}{}", " ".repeat(esq), " ".repeat(sobra - esq))
}

/// Tarefas nomeadas em paralelo (cada uma com o próprio progresso), com o
/// progresso agregado "Em paralelo: ..." na etapa atual, como no Python.
pub fn executar_paralelo(tarefas: Vec<(String, Box<dyn FnOnce(&Sinal) -> bool + Send + '_>)>, max: usize, sinal: &Sinal) -> Vec<(String, Option<bool>)> {
    let total = tarefas.len();
    let nomes: Vec<String> = tarefas.iter().map(|(n, _)| n.clone()).collect();
    let fila = Mutex::new(tarefas.into_iter().enumerate().collect::<VecDeque<_>>());
    let resultados: Mutex<Vec<Option<Option<bool>>>> = Mutex::new(vec![None; total]);
    let rodando: Mutex<Vec<bool>> = Mutex::new(vec![false; total]);
    thread::scope(|sc| {
        for _ in 0..max.clamp(1, total.max(1)) {
            sc.spawn(|| {
                progresso::marcar_thread_paralela();
                loop {
                    let Some((i, (_, tarefa))) = fila.lock().unwrap().pop_front() else { break };
                    if sinal.load(Ordering::SeqCst) {
                        resultados.lock().unwrap()[i] = Some(None);
                        continue;
                    }
                    rodando.lock().unwrap()[i] = true;
                    let ok = tarefa(sinal);
                    rodando.lock().unwrap()[i] = false;
                    resultados.lock().unwrap()[i] = Some(if sinal.load(Ordering::SeqCst) { None } else { Some(ok) });
                }
            });
        }
        loop {
            let feitos = resultados.lock().unwrap().iter().filter(|r| r.is_some()).count();
            let pendentes: Vec<String> =
                rodando.lock().unwrap().iter().enumerate().filter(|(_, r)| **r).map(|(i, _)| nomes[i].clone()).collect();
            progresso::detalhe_sem_atividade(&format!("Em paralelo: {}", pendentes.join(", ")));
            // fração da etapa = tarefas terminadas / total
            progresso::fracao_sem_atividade(feitos as f64 / total.max(1) as f64);
            if feitos >= total {
                break;
            }
            thread::sleep(Duration::from_millis(250));
        }
    });
    let r = resultados.into_inner().unwrap();
    nomes.into_iter().zip(r).map(|(n, v)| (n, v.flatten())).collect()
}

// ---------------------------------------------------------------------------
// Adaptadores do sistema (PowerShell no Windows, Bash no Linux)
// ---------------------------------------------------------------------------

static TRAVA_MSI: Mutex<()> = Mutex::new(());
static TRAVA_EXE: Mutex<()> = Mutex::new(());

#[cfg(windows)]
fn arquivo_script(nome: &str, conteudo: &str) -> PathBuf {
    static ARQUIVOS: Mutex<Vec<(String, PathBuf)>> = Mutex::new(Vec::new());
    let mut lista = ARQUIVOS.lock().unwrap();
    if let Some((_, p)) = lista.iter().find(|(n, _)| n == nome) {
        if p.exists() {
            return p.clone();
        }
    }
    let pasta = std::env::temp_dir().join("AutoTEC");
    let _ = std::fs::create_dir_all(&pasta);
    let caminho = pasta.join(format!("{nome}-{}.ps1", std::process::id()));
    // BOM: o PowerShell 5.1 lê os acentos certo
    let mut bytes = vec![0xEF, 0xBB, 0xBF];
    bytes.extend_from_slice(conteudo.as_bytes());
    let _ = std::fs::write(&caminho, bytes);
    lista.push((nome.to_owned(), caminho.clone()));
    caminho
}

pub fn limpar_temporarios() {
    #[cfg(windows)]
    {
        let pasta = std::env::temp_dir().join("AutoTEC");
        for nome in ["windows", "updates"] {
            let _ = std::fs::remove_file(pasta.join(format!("{nome}-{}.ps1", std::process::id())));
        }
    }
}

#[cfg(windows)]
fn comando_ps(nome: &str, conteudo: &str) -> Command {
    let caminho = arquivo_script(nome, conteudo);
    let mut c = Command::new("powershell.exe");
    c.args(["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]);
    c.arg(caminho);
    c
}

/// Resultado de um adaptador: deu certo? e por qual método (instalações).
struct Adaptador {
    ok: bool,
    metodo: Option<String>,
}

/// Trata as linhas de protocolo dos adaptadores (@@LOG, @@MSG, @@DETALHE...).
fn tratar_protocolo(linha: &str, metodo: &RefCell<Option<String>>) -> bool {
    let Some(resto) = linha.strip_prefix("@@") else { return false };
    let partes: Vec<&str> = resto.splitn(3, '|').collect();
    match partes.as_slice() {
        ["LOG", nivel, texto] => {
            match *nivel {
                "AVISO" => console::aviso(texto),
                "ERRO" => console::erro(texto),
                _ => console::info(texto),
            }
            true
        }
        ["MSG", cor, texto] => {
            let c = match *cor {
                "VERDE" => VERDE,
                "AMARELO" => AMARELO,
                "VERMELHO" => VERMELHO,
                "CIANO" => CIANO,
                "AZUL" => AZUL_CLARO,
                _ => "",
            };
            if c.is_empty() {
                console::imprimir(texto);
            } else {
                console::imprimir(&format!("{c}{texto}{RESET}"));
            }
            true
        }
        ["DETALHE", texto] => {
            progresso::atualizar(None, Some(texto));
            true
        }
        ["METODO", m] => {
            *metodo.borrow_mut() = Some((*m).to_owned());
            true
        }
        ["PASSO", texto, res] => {
            let marca = if *res == "ok" { format!("{VERDE}✓") } else { format!("{VERMELHO}✗") };
            console::imprimir(&format!("{AZUL_CLARO}  • {texto}{RESET} {marca}{RESET}"));
            true
        }
        ["SERVICO", desc, res] => {
            let base = format!("{AZUL_CLARO}  • Desativando {desc}...{RESET}");
            if *res == "ok" {
                console::imprimir(&format!("{base} {VERDE}✓ Desativado com sucesso{RESET}"));
            } else {
                console::imprimir(&format!("{base} {VERMELHO}✗ Falha na desativação{RESET}"));
            }
            true
        }
        _ => false,
    }
}

fn adaptador(acao: &str, sinal: &Sinal, ambiente: &[(&str, &std::ffi::OsStr)], opcoes: Opcoes) -> Adaptador {
    #[cfg(windows)]
    let mut cmd = {
        let mut c = comando_ps("windows", include_str!("windows.ps1"));
        c.env("AUTOTEC_ACTION", acao);
        c
    };
    #[cfg(not(windows))]
    let mut cmd = {
        // No Linux as ações do adaptador são exclusivas do Windows
        let mut c = Command::new("sh");
        c.args(["-c", "echo '@@LOG|ERRO|Ação exclusiva do Windows'; exit 1"]);
        let _ = acao;
        c
    };
    for (k, v) in ambiente {
        cmd.env(k, v);
    }
    let metodo = RefCell::new(None);
    let r = processos::rodar(cmd, sinal, opcoes, |l| tratar_protocolo(l, &metodo));
    Adaptador { ok: r.ok(), metodo: metodo.into_inner() }
}

fn ps(acao: &str, sinal: &Sinal) -> bool {
    adaptador(acao, sinal, &[], processos::MOSTRAR).ok
}

// ---------------------------------------------------------------------------
// Instalação de softwares
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq)]
enum ResultadoApp {
    Instalado,
    JaInstalado,
    Falhou,
    Pulado,
}

fn pasta_temporaria() -> Option<PathBuf> {
    let nanos = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).ok()?.as_nanos();
    let p = std::env::temp_dir().join(format!("autotec_instalador_{}_{nanos}", std::process::id()));
    std::fs::create_dir(&p).ok()?;
    Some(p)
}

/// Instalação no Linux, igual ao instalar_software_linux do Python.
#[cfg(not(windows))]
fn instalar_linux(id: &str, sinal: &Sinal) -> ResultadoApp {
    let nome = nome_app(id);
    let tem = |p: &str| std::env::var_os("PATH").map(|path| std::env::split_paths(&path).any(|d| d.join(p).exists())).unwrap_or(false);
    let Some(pm) = ["apt-get", "pacman", "dnf", "zypper", "flatpak"].into_iter().find(|p| tem(p)) else {
        console::erro("Nenhum gerenciador de pacotes Linux suportado foi encontrado.");
        return ResultadoApp::Falhou;
    };
    let chrome_apt = "wget -q -O /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb && apt-get install -y /tmp/chrome.deb && rm -f /tmp/chrome.deb";
    let opcoes: Vec<(&str, Vec<&str>)> = match id {
        "chrome" => vec![("apt-get", vec!["bash", "-c", chrome_apt]), ("flatpak", vec!["flatpak", "install", "-y", "flathub", "com.google.Chrome"])],
        "firefox" => vec![
            ("apt-get", vec!["apt-get", "install", "-y", "firefox"]),
            ("pacman", vec!["pacman", "-S", "--noconfirm", "firefox"]),
            ("dnf", vec!["dnf", "install", "-y", "firefox"]),
            ("flatpak", vec!["flatpak", "install", "-y", "flathub", "org.mozilla.firefox"]),
        ],
        "vlc" => vec![
            ("apt-get", vec!["apt-get", "install", "-y", "vlc"]),
            ("pacman", vec!["pacman", "-S", "--noconfirm", "vlc"]),
            ("dnf", vec!["dnf", "install", "-y", "vlc"]),
            ("flatpak", vec!["flatpak", "install", "-y", "flathub", "org.videolan.VLC"]),
        ],
        "winrar" => vec![
            ("apt-get", vec!["apt-get", "install", "-y", "unrar", "p7zip-full"]),
            ("pacman", vec!["pacman", "-S", "--noconfirm", "unrar", "p7zip"]),
            ("dnf", vec!["dnf", "install", "-y", "p7zip", "p7zip-plugins"]),
        ],
        "reader" => vec![
            ("apt-get", vec!["apt-get", "install", "-y", "evince"]),
            ("pacman", vec!["pacman", "-S", "--noconfirm", "evince"]),
            ("dnf", vec!["dnf", "install", "-y", "evince"]),
        ],
        "office" => vec![
            ("apt-get", vec!["apt-get", "install", "-y", "libreoffice"]),
            ("pacman", vec!["pacman", "-S", "--noconfirm", "libreoffice-fresh"]),
            ("dnf", vec!["dnf", "install", "-y", "libreoffice"]),
            ("flatpak", vec!["flatpak", "install", "-y", "flathub", "org.libreoffice.LibreOffice"]),
        ],
        _ => vec![],
    };
    if opcoes.is_empty() {
        console::aviso(&format!("'{nome}' não está disponível para instalação automática no Linux."));
        return ResultadoApp::Falhou;
    }
    let Some(cmd) = opcoes.iter().find(|(p, _)| *p == pm).or_else(|| opcoes.iter().find(|(p, _)| *p == "flatpak")).map(|(_, c)| c.clone()) else {
        console::aviso(&format!("{nome} não está disponível para instalação automática nesta distribuição."));
        return ResultadoApp::Falhou;
    };
    if id == "office" {
        console::info("No Linux, o equivalente instalado é o LibreOffice.");
    }
    console::info(&format!("Instalando {nome}..."));
    progresso::atualizar(None, Some(&format!("Instalando {nome}")));
    let mut c = Command::new(cmd[0]);
    c.args(&cmd[1..]).env("DEBIAN_FRONTEND", "noninteractive");
    let r = processos::rodar(c, sinal, processos::OCULTO_COM_PCT, |_| false);
    if r.interrompido {
        return ResultadoApp::Pulado;
    }
    if r.ok() {
        console::info(&format!("{nome} instalado com sucesso."));
        ResultadoApp::Instalado
    } else {
        console::depurar(&format!("{pm} terminou com código {} instalando {nome}.", r.codigo.unwrap_or(-1)));
        console::erro(&format!("Não foi possível instalar {nome}."));
        ResultadoApp::Falhou
    }
}

fn instalar_um(id: &str, sinal: &Sinal) -> ResultadoApp {
    #[cfg(not(windows))]
    {
        // No Linux os gerenciadores (apt/dpkg) não aceitam duas instalações juntas
        let _m = TRAVA_MSI.lock().unwrap();
        return instalar_linux(id, sinal);
    }
    #[allow(unreachable_code)]
    let nome = nome_app(id);
    if instalado(id) {
        console::info(&format!("{nome} já está instalado."));
        return ResultadoApp::JaInstalado;
    }
    // Download direto oficial (Chrome MSI / Firefox EXE) antes da fila dos gerenciadores
    let mut anunciou = false;
    if WINDOWS && (id == "chrome" || id == "firefox") {
        if let Some(pasta) = pasta_temporaria() {
            let amb = [("AUTOTEC_DIR", pasta.as_os_str())];
            console::info(&format!("Instalando {nome}..."));
            anunciou = true;
            let baixou = adaptador(&format!("download-{id}"), sinal, &amb, processos::OCULTO_COM_PCT).ok;
            let r = if baixou {
                let _trava = if id == "chrome" { TRAVA_MSI.lock().unwrap() } else { TRAVA_EXE.lock().unwrap() };
                adaptador(&format!("direct-{id}"), sinal, &amb, processos::OCULTO_COM_PCT)
            } else {
                Adaptador { ok: false, metodo: None }
            };
            let _ = std::fs::remove_dir_all(&pasta);
            if r.ok {
                console::depurar(&format!("{nome} instalado via {}.", r.metodo.as_deref().unwrap_or("download direto")));
                console::info(&format!("{nome} instalado com sucesso."));
                return ResultadoApp::Instalado;
            }
            if sinal.load(Ordering::SeqCst) {
                return ResultadoApp::Pulado;
            }
            console::depurar(&format!("{nome}: instalação direta falhou; tentando gerenciador."));
        }
    }
    let r = {
        // Gerenciadores (winget/choco/MSI) ficam um de cada vez
        let _m = TRAVA_MSI.lock().unwrap();
        let _e = TRAVA_EXE.lock().unwrap();
        // Se o download direto já mostrou "Instalando <programa>...", não repete
        let anunciado = std::ffi::OsStr::new(if anunciou { "1" } else { "" });
        adaptador(&format!("install-{id}"), sinal, &[("AUTOTEC_ANUNCIADO", anunciado)], processos::OCULTO_COM_PCT)
    };
    if sinal.load(Ordering::SeqCst) {
        return ResultadoApp::Pulado;
    }
    if r.ok {
        console::depurar(&format!("{nome} instalado via {}.", r.metodo.as_deref().unwrap_or("gerenciador de pacotes")));
        console::info(&format!("{nome} instalado com sucesso."));
        ResultadoApp::Instalado
    } else {
        ResultadoApp::Falhou
    }
}

fn instalar_softwares(ids: &[String], perfil: &str, sinal: &Sinal) -> bool {
    // Um "resultado" por programa, preenchido pela tarefa paralela dele
    let resultados_app: Vec<Arc<Mutex<ResultadoApp>>> = ids.iter().map(|_| Arc::new(Mutex::new(ResultadoApp::Pulado))).collect();
    let tarefas: Vec<(String, Box<dyn FnOnce(&Sinal) -> bool + Send + '_>)> = ids
        .iter()
        .zip(resultados_app.iter())
        .map(|(id, saida)| {
            let saida = saida.clone();
            (
                nome_app(id).to_owned(),
                Box::new(move |s: &Sinal| {
                    let r = instalar_um(id, s);
                    *saida.lock().unwrap() = r;
                    r != ResultadoApp::Falhou
                }) as Box<dyn FnOnce(&Sinal) -> bool + Send + '_>,
            )
        })
        .collect();
    let respostas = executar_paralelo(tarefas, limite(perfil).max(1), sinal);
    let resultados: Vec<(String, ResultadoApp)> = ids
        .iter()
        .zip(respostas.iter())
        .zip(resultados_app.iter())
        .map(|((id, (_, resp)), saida)| {
            let r = if resp.is_none() { ResultadoApp::Pulado } else { *saida.lock().unwrap() };
            (nome_app(id).to_owned(), r)
        })
        .collect();

    if WINDOWS && !CONTROLE.cancelado() {
        let s = CONTROLE.atual();
        if !adaptador("atalhos", &s, &[], processos::SILENCIOSO).ok {
            console::aviso("Não foi possível organizar os atalhos.");
        }
    }
    let conta = |r: ResultadoApp| resultados.iter().filter(|(_, x)| *x == r).count();
    console::imprimir(&format!(
        "\n{AZUL_CLARO}Resumo da instalação:{RESET} {VERDE}{} instalado(s){RESET}, {VERDE}{} já instalado(s){RESET}, {VERMELHO}{} com falha{RESET}, {AMARELO}{} pulado(s){RESET}",
        conta(ResultadoApp::Instalado),
        conta(ResultadoApp::JaInstalado),
        conta(ResultadoApp::Falhou),
        conta(ResultadoApp::Pulado)
    ));
    for (nome, r) in &resultados {
        if *r == ResultadoApp::Falhou {
            console::imprimir(&format!("{VERMELHO}  ✗ {nome}: não instalado (veja as mensagens acima){RESET}"));
        }
    }
    !resultados.iter().any(|(_, r)| matches!(r, ResultadoApp::Falhou | ResultadoApp::Pulado))
}

// ---------------------------------------------------------------------------
// Windows Update (mesmas mensagens do Python) e atualização do Linux
// ---------------------------------------------------------------------------

#[derive(Default)]
#[cfg_attr(not(windows), allow(dead_code))]
struct EstadoUpdate {
    total: Option<usize>,
    i: usize,
    fase: String,
    titulo: String,
    mb: String,
    inicio_fase: Option<Instant>,
    instaladas: usize,
    falhas: usize,
    reiniciar: bool,
    erro: Option<String>,
    fim: bool,
    avisou_demora: bool,
}

#[cfg_attr(not(windows), allow(dead_code))]
fn windows_update(gate: Option<&std::path::Path>, sinal: &Sinal) -> bool {
    #[cfg(not(windows))]
    {
        let _ = (gate, sinal);
        false
    }
    #[cfg(windows)]
    {
        let mut cmd = comando_ps("updates", include_str!("updates.ps1"));
        match gate {
            Some(g) => {
                cmd.env("AUTOTEC_UPDATE_GATE", g);
            }
            None => {
                cmd.env_remove("AUTOTEC_UPDATE_GATE");
            }
        }
        let est = RefCell::new(EstadoUpdate { fase: "iniciando".into(), inicio_fase: Some(Instant::now()), ..Default::default() });
        let mudar_fase = |e: &mut EstadoUpdate, fase: &str| {
            e.fase = fase.to_owned();
            e.inicio_fase = Some(Instant::now());
            e.avisou_demora = false;
        };
        if !adaptador("internet", sinal, &[], processos::SILENCIOSO).ok && !sinal.load(Ordering::SeqCst) {
            console::aviso("Sem conexão com a internet: as atualizações podem falhar.");
        }
        console::info("Usando a API nativa do Windows Update...");
        let r = processos::rodar_com_espera(
            cmd,
            sinal,
            processos::SILENCIOSO,
            |linha| {
                let linha = linha.trim_start_matches('\u{feff}');
                let Some(resto) = linha.strip_prefix("@@AUTOTEC|") else {
                    console::info(linha.trim());
                    return true;
                };
                let partes: Vec<&str> = resto.trim().split('|').collect();
                let (tipo, campos) = (partes[0], &partes[1..]);
                let mut e = est.borrow_mut();
                match tipo {
                    "FASE" if campos.first() == Some(&"buscando") => {
                        mudar_fase(&mut e, "buscando");
                        console::imprimir(&format!("{AZUL_CLARO}» Procurando atualizações disponíveis (pode levar alguns minutos)...{RESET}"));
                        progresso::atualizar(None, Some("Procurando atualizações"));
                    }
                    "FASE" if campos.first() == Some(&"baixando") => {
                        mudar_fase(&mut e, "baixando");
                        progresso::atualizar(None, Some("Baixando atualizações em lote"));
                    }
                    "FASE" if campos.first() == Some(&"aguardando") => {
                        mudar_fase(&mut e, "aguardando");
                        progresso::atualizar(None, Some("Aguardando a conclusão dos instaladores"));
                    }
                    "POLITICA" => console::info(&campos.join(" ")),
                    "IGNORADA" => console::aviso(&format!(
                        "Atualização ignorada (precisa de interação manual): {}",
                        campos.first().copied().unwrap_or("")
                    )),
                    "TOTAL" => {
                        let t = campos.first().and_then(|c| c.parse().ok()).unwrap_or(0);
                        e.total = Some(t);
                        if t == 0 {
                            console::imprimir(&format!("{VERDE}✓ Nenhuma atualização pendente. O Windows já está atualizado.{RESET}"));
                            progresso::atualizar(Some(1.0), Some("Nada a instalar"));
                        } else {
                            console::imprimir(&format!("{AZUL_CLARO}» {t} atualização(ões) encontrada(s).{RESET}"));
                        }
                    }
                    "ITEM" if campos.len() >= 5 => {
                        e.i = campos[0].parse().unwrap_or(0);
                        e.total = campos[1].parse().ok();
                        e.titulo = campos[3].to_owned();
                        e.mb = campos[4].to_owned();
                        mudar_fase(&mut e, campos[2]);
                        let (n, i) = (e.total.unwrap_or(1).max(1), e.i);
                        if campos[2] == "baixando" {
                            console::imprimir(&format!("{CIANO}↓ [{i}/{n}] Baixando: {} ({} MB){RESET}", e.titulo, e.mb));
                            progresso::atualizar(Some((i as f64 - 1.0) / n as f64), None);
                        } else {
                            console::imprimir(&format!("{CIANO}► [{i}/{n}] Instalando: {}{RESET}", e.titulo));
                            progresso::atualizar(Some((i as f64 - 1.0 + 0.6) / n as f64), None);
                        }
                    }
                    "RESULTADO" if campos.len() >= 4 => {
                        let i: usize = campos[0].parse().unwrap_or(0);
                        let (operacao, codigo, hresult) = (campos[1], campos[2], campos[3]);
                        let n = e.total.unwrap_or(1).max(1);
                        if codigo == "2" || codigo == "3" {
                            if operacao == "instalacao" {
                                e.instaladas += 1;
                                let extra = if codigo == "3" { " (com avisos)" } else { "" };
                                console::imprimir(&format!("{VERDE}✓ [{i}/{n}] Instalada{extra}.{RESET}"));
                                progresso::atualizar(Some(i as f64 / n as f64), None);
                            }
                        } else {
                            e.falhas += 1;
                            let acao = if operacao == "download" { "baixar" } else { "instalar" };
                            console::imprimir(&format!(
                                "{VERMELHO}✗ [{i}/{n}] Não foi possível {acao} (resultado {codigo}, código {hresult}).{RESET}"
                            ));
                            progresso::atualizar(Some(i as f64 / n as f64), None);
                        }
                    }
                    "REINICIAR" => e.reiniciar = true,
                    "FIM" => {
                        e.fim = true;
                        if campos.get(2) == Some(&"1") {
                            e.reiniciar = true;
                        }
                    }
                    "ERRO" => e.erro = Some(campos.join(" ")),
                    _ => {}
                }
                true
            },
            || {
                let mut e = est.borrow_mut();
                let nomes = |f: &str| match f {
                    "buscando" => Some("Procurando atualizações"),
                    "baixando" => Some("Baixando"),
                    "instalando" => Some("Instalando"),
                    _ => None,
                };
                let Some(nome_fase) = nomes(&e.fase) else { return };
                let tempo = e.inicio_fase.map(|t| t.elapsed().as_secs()).unwrap_or(0);
                let (mm, ss) = (tempo / 60, tempo % 60);
                let detalhe = if e.fase == "buscando" {
                    format!("Procurando atualizações • {mm:02}:{ss:02}")
                } else {
                    format!("{nome_fase} {}/{} ({} MB) • {mm:02}:{ss:02}", e.i, e.total.unwrap_or(0), e.mb)
                };
                progresso::detalhe_sem_atividade(&detalhe);
                if tempo > 900 && !e.avisou_demora {
                    e.avisou_demora = true;
                    console::aviso(&format!(
                        "{nome_fase} está demorando mais de 15 minutos. Se quiser, use 'Pular' para seguir sem esta etapa."
                    ));
                }
            },
        );
        let e = est.into_inner();
        if e.erro.is_some() || !r.ok() {
            if !r.interrompido {
                console::erro(&format!(
                    "O Windows Update retornou erro: {}",
                    e.erro.clone().unwrap_or_else(|| format!("código {}", r.codigo.unwrap_or(-1)))
                ));
            }
            return false;
        }
        let total = e.total.unwrap_or(0);
        if total > 0 {
            let cor = if e.falhas == 0 { VERDE } else { AMARELO };
            console::imprimir(&format!(
                "{cor}Resumo do Windows Update: {} de {total} instalada(s), {} com falha.{RESET}",
                e.instaladas, e.falhas
            ));
        }
        if e.reiniciar {
            console::imprimir(&format!("{AMARELO}⚠ Reinicie o computador para concluir a instalação das atualizações.{RESET}"));
        }
        e.fim && e.falhas == 0
    }
}

#[cfg(windows)]
fn localizar_winget() -> Option<PathBuf> {
    if let Some(path) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path) {
            let c = dir.join("winget.exe");
            if c.exists() {
                return Some(c);
            }
        }
    }
    let local = std::env::var_os("LOCALAPPDATA").map(PathBuf::from)?;
    let c = local.join(r"Microsoft\WindowsApps\winget.exe");
    c.exists().then_some(c)
}

fn atualizar_sistema(sinal_acao: &Sinal) -> bool {
    let _ = sinal_acao;
    #[cfg(windows)]
    {
        let winget = localizar_winget();
        let total = if winget.is_some() { 2 } else { 1 };
        let ok = etapa("Windows Update", Some(1), Some(total), true, |s| windows_update(None, s)).unwrap_or(false);
        if CONTROLE.cancelado() {
            return false;
        }
        if let Some(w) = winget {
            etapa("Atualização dos aplicativos (Winget)", Some(2), Some(2), true, |s| {
                let mut c = Command::new(w);
                c.args(["upgrade", "--all", "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity"]);
                let r = processos::rodar(c, s, processos::MOSTRAR_COM_PCT, |_| false);
                if r.ok() {
                    console::imprimir(&format!("{VERDE}✓ Aplicativos atualizados pelo Winget.{RESET}"));
                } else if !r.interrompido {
                    console::aviso(&format!(
                        "O Winget terminou com código {} (alguns aplicativos podem não ter sido atualizados).",
                        r.codigo.unwrap_or(-1)
                    ));
                }
            });
        } else {
            console::aviso("Winget não encontrado: atualização de aplicativos ignorada.");
        }
        ok
    }
    #[cfg(not(windows))]
    {
        let tem = |p: &str| {
            std::env::var_os("PATH")
                .map(|path| std::env::split_paths(&path).any(|d| d.join(p).exists()))
                .unwrap_or(false)
        };
        let mut comandos: Vec<(&str, Vec<&str>)> = Vec::new();
        if tem("apt-get") {
            comandos.push(("Atualizando lista de pacotes (APT)", vec!["apt-get", "update"]));
            comandos.push(("Atualizando todos os pacotes (APT full-upgrade)", vec!["apt-get", "full-upgrade", "-y"]));
            comandos.push(("Removendo pacotes obsoletos (APT autoremove)", vec!["apt-get", "autoremove", "-y"]));
        } else if tem("pacman") {
            comandos.push(("Atualizando sistema completo (Pacman)", vec!["pacman", "-Syu", "--noconfirm"]));
        } else if tem("dnf") {
            comandos.push(("Atualizando sistema completo (DNF)", vec!["dnf", "upgrade", "--refresh", "-y"]));
        } else if tem("zypper") {
            comandos.push(("Atualizando sistema completo (Zypper)", vec!["zypper", "--non-interactive", "dup"]));
        }
        if tem("flatpak") {
            comandos.push(("Atualizando aplicativos Flatpak", vec!["flatpak", "update", "-y", "--noninteractive"]));
        }
        if comandos.is_empty() {
            console::erro("Nenhum gerenciador de pacotes suportado encontrado neste Linux.");
            return false;
        }
        let total = comandos.len();
        let mut sucesso = true;
        for (i, (desc, cmd)) in comandos.into_iter().enumerate() {
            let r = etapa(desc, Some(i + 1), Some(total), true, |s| {
                let mut c = Command::new(cmd[0]);
                c.args(&cmd[1..]).env("DEBIAN_FRONTEND", "noninteractive");
                processos::rodar(c, s, processos::MOSTRAR_COM_PCT, |_| false)
            });
            if CONTROLE.cancelado() {
                return false;
            }
            match r {
                Some(r) if r.ok() => console::imprimir(&format!("{VERDE}✓ Concluído: {desc}{RESET}")),
                Some(r) => {
                    sucesso = false;
                    console::erro(&format!("Erro em '{desc}' (código {}).", r.codigo.unwrap_or(-1)));
                }
                None => {} // etapa pulada: o Python também segue sem marcar falha
            }
        }
        sucesso
    }
}

// ---------------------------------------------------------------------------
// Ações completas
// ---------------------------------------------------------------------------

pub fn mostrar_banner() {
    let admin = if plataforma::eh_admin() { "privilégios de administrador" } else { "privilégios limitados" };
    let linhas = [
        format!("{CIANO}╔══════════════════════════════════════════════════════════════╗"),
        format!("{CIANO}║ {AMARELO} █████╗ ██╗   ██╗████████╗ ██████╗ ████████╗███████╗ ██████╗ {CIANO}║"),
        format!("{CIANO}║ {AMARELO}██╔══██╗██║   ██║╚══██╔══╝██╔═══██╗╚══██╔══╝██╔════╝██╔════╝ {CIANO}║"),
        format!("{CIANO}║ {AMARELO}███████║██║   ██║   ██║   ██║   ██║   ██║   █████╗  ██║      {CIANO}║"),
        format!("{CIANO}║ {AMARELO}██╔══██║██║   ██║   ██║   ██║   ██║   ██║   ██╔══╝  ██║      {CIANO}║"),
        format!("{CIANO}║ {AMARELO}██║  ██║╚██████╔╝   ██║   ╚██████╔╝   ██║   ███████╗╚██████╗ {CIANO}║"),
        format!("{CIANO}║ {AMARELO}╚═╝  ╚═╝ ╚═════╝    ╚═╝    ╚═════╝    ╚═╝   ╚══════╝ ╚═════╝ {CIANO}║"),
        format!("{CIANO}╚══════════════════════════════════════════════════════════════╝"),
        format!("{VERDE}    Sistema de Otimização e Automação Multiplataforma v{}", crate::VERSAO),
        format!("{AMARELO}            Executando com {VERMELHO}{admin}"),
        format!("{CIANO}══════════════════════════════════════════════════════════"),
    ];
    for l in linhas {
        console::imprimir(&l);
    }
    console::imprimir("");
}

pub fn esperar_usuario() {
    console::imprimir(&format!("\n{AZUL_CLARO}╔══════════════════════════════════════════════════════╗{RESET}"));
    console::imprimir(&format!("{AZUL_CLARO}║{VERDE}{}{AZUL_CLARO}║{RESET}", centralizar("PROCESSO CONCLUÍDO!", 54)));
    console::imprimir(&format!(
        "{AZUL_CLARO}║{BRANCO}{}{AZUL_CLARO}║{RESET}",
        centralizar("Verifique se tudo foi realizado corretamente.", 54)
    ));
    console::imprimir(&format!("{AZUL_CLARO}╚══════════════════════════════════════════════════════╝{RESET}"));
}

fn script_completo(perfil: &str, acao: &Sinal) -> bool {
    mostrar_banner();
    let total = Some(7);
    let preflight = etapa("Verificação do sistema", Some(1), total, true, |s| ps("preflight", s));
    if CONTROLE.cancelado() {
        return false;
    }
    if preflight == Some(false) {
        console::aviso("Espaço insuficiente: operação completa interrompida para proteger o sistema.");
        return false;
    }
    let apps: Vec<String> = APPS.iter().map(|(id, _)| id.to_string()).filter(|id| id != "vlc").collect();
    let resultados = etapa("Etapas 2–4 em paralelo", Some(2), total, true, |s| {
        let Some(pasta) = pasta_temporaria() else { return vec![] };
        let gate = pasta.join("instalacoes_finalizadas");
        let apps_ref = &apps;
        let gate_ref = &gate;
        let tarefas: Vec<(String, Box<dyn FnOnce(&Sinal) -> bool + Send + '_>)> = vec![
            ("2. Licença do Windows".to_owned(), Box::new(|s: &Sinal| ps("licenca", s))),
            (
                "3. Instalação de softwares".to_owned(),
                Box::new(move |s: &Sinal| {
                    let r = instalar_softwares(apps_ref, perfil, s);
                    // Libera o Windows Update só depois da fila de instaladores
                    let _ = std::fs::write(gate_ref, b"ok");
                    r
                }),
            ),
            (
                "4. Windows Update (inclui opcionais e drivers)".to_owned(),
                Box::new(move |s: &Sinal| windows_update(Some(gate_ref), s)),
            ),
        ];
        let r = executar_paralelo(tarefas, 3, s);
        let _ = std::fs::remove_dir_all(&pasta);
        r
    });
    if CONTROLE.cancelado() {
        return false;
    }
    let s5 = etapa("Desativação de serviços", Some(5), total, true, |s| ps("desativar_servicos", s));
    if CONTROLE.cancelado() {
        return false;
    }
    let s6 = etapa("Aparência e desempenho", Some(6), total, true, |s| ps("aparencia", s));
    if CONTROLE.cancelado() {
        return false;
    }
    etapa("Organização dos atalhos", Some(7), total, true, |s| {
        let ok = adaptador("atalhos", s, &[], processos::SILENCIOSO).ok;
        if ok {
            console::imprimir(&format!("{VERDE}✓ Atalhos organizados.{RESET}"));
        }
        ok
    });
    let _ = acao;
    esperar_usuario();
    let paralelo_ok = resultados.map(|r| r.iter().all(|(_, v)| *v == Some(true))).unwrap_or(false);
    paralelo_ok && s5 != Some(false) && s6 != Some(false)
}

fn desempenho_completo() -> bool {
    let a = etapa("Desativação de serviços", Some(1), Some(2), true, |s| ps("desativar_servicos", s));
    if CONTROLE.cancelado() {
        return false;
    }
    let b = etapa("Aparência e desempenho", Some(2), Some(2), true, |s| ps("aparencia", s));
    a != Some(false) && b != Some(false)
}

/// Roda a função da ação (sem as mensagens de início/fim).
fn funcao(acao: &str, apps: &[String], perfil: &str) -> bool {
    let sinal = CONTROLE.entrar();
    let ok = match acao {
        "script_completo" => script_completo(perfil, &sinal),
        "instalar_softwares" => instalar_softwares(apps, perfil, &sinal),
        "atualizar_sistema" => atualizar_sistema(&sinal),
        "desempenho_completo" => desempenho_completo(),
        "ativar_windows" | "ativar_office" | "desativar_servicos" | "aparencia" => ps(acao, &sinal),
        _ => false,
    };
    let pulada = sinal.load(Ordering::SeqCst) && !CONTROLE.cancelado();
    CONTROLE.sair(&sinal);
    if pulada {
        console::aviso("Etapa pulada pelo usuário.");
    }
    ok
}

// ---------------------------------------------------------------------------
// Executor comum (Terminal e interfaces gráficas), igual ao executar_acao do Python
// ---------------------------------------------------------------------------

pub struct Final {
    pub estado: &'static str,
    pub mensagem: String,
    pub tempo: f64,
}

pub fn executar_acao(acao: &str, apps: &[String], perfil: &str) -> Final {
    let titulo = titulo(acao);
    CONTROLE.iniciar();
    progresso::iniciar_acao(titulo);
    let teclado = if console::modo_gui() { None } else { crate::terminal::Teclado::iniciar() };
    if teclado.is_some() {
        console::imprimir(&format!(
            "{}Dica: [P] pula a etapa atual • [ESC] ou Ctrl+C cancela a ação e volta ao menu.{RESET}",
            console::CINZA
        ));
    }
    let relogio = progresso::Relogio::iniciar();
    let resultado = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| funcao(acao, apps, perfil)));
    let (mut estado, mut mensagem) = match resultado {
        Ok(true) => ("concluido", String::new()),
        Ok(false) => ("aviso", "Terminou com falhas em alguma etapa (veja as mensagens acima).".to_owned()),
        Err(e) => {
            let txt = e
                .downcast_ref::<String>()
                .cloned()
                .or_else(|| e.downcast_ref::<&str>().map(|s| s.to_string()))
                .unwrap_or_else(|| "erro interno".into());
            ("erro", format!("RuntimeError: {txt}"))
        }
    };
    if CONTROLE.cancelado() {
        estado = "cancelado";
        mensagem = "Ação cancelada pelo usuário.".into();
    }
    let tempo = progresso::instantaneo().tempo_total;
    relogio.parar();
    if let Some(t) = teclado {
        t.parar();
    }
    CONTROLE.finalizar();
    progresso::finalizar_acao(estado, &mensagem);
    console::definir_status(None);
    let t = progresso::formatar_tempo(tempo);
    match estado {
        "concluido" => console::imprimir(&format!("{VERDE}✓ {titulo} finalizado em {t}.{RESET}")),
        "aviso" => console::imprimir(&format!("{AMARELO}⚠ {titulo} finalizado em {t}, mas com falhas: veja as mensagens acima.{RESET}")),
        "cancelado" => console::imprimir(&format!("{AMARELO}■ {titulo}: {mensagem}{RESET}")),
        _ => console::imprimir(&format!("{VERMELHO}✗ {titulo} falhou: {mensagem}{RESET}")),
    }
    Final { estado, mensagem, tempo }
}

/// Som de conclusão (só no Windows), com a mesma mensagem do Python.
pub fn som_conclusao(esperar: bool) {
    if WINDOWS && plataforma::tocar_som_conclusao(esperar) {
        console::imprimir(&format!("{VERDE}♪ Som de conclusão reproduzido{RESET}"));
    }
}
