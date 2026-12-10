//! Console do motor: escreve exatamente o mesmo texto (cores, ícones, molduras)
//! do modo Terminal da versão Python e mantém a linha de status (barra de
//! progresso) sempre na última linha, como o ConsoleDinamico do execucao.py.
//!
//! No modo das interfaces gráficas (C#, C++ e Rust) o texto é o mesmo, mas a
//! linha de status vira linhas "@@STATUS|..." que a interface desenha no painel
//! de progresso.

use std::fs;
use std::io::{self, Write};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

use crate::plataforma;

// Cores ANSI (os mesmos códigos do colorama usados no Python)
pub const RESET: &str = "\x1b[0m";
pub const VERDE: &str = "\x1b[32m";
pub const AMARELO: &str = "\x1b[33m";
pub const VERMELHO: &str = "\x1b[31m";
pub const CIANO: &str = "\x1b[36m";
pub const BRANCO: &str = "\x1b[37m";
pub const AZUL_CLARO: &str = "\x1b[94m";
pub const BRANCO_CLARO: &str = "\x1b[97m";
pub const CINZA: &str = "\x1b[90m";

static MODO_GUI: AtomicBool = AtomicBool::new(false);

pub fn ativar_modo_gui() {
    MODO_GUI.store(true, Ordering::SeqCst);
}

pub fn modo_gui() -> bool {
    MODO_GUI.load(Ordering::SeqCst)
}

struct Estado {
    status: String,
    desenhado: String,
    visivel: bool,
    inicio_de_linha: bool,
}

static ESTADO: Mutex<Estado> = Mutex::new(Estado {
    status: String::new(),
    desenhado: String::new(),
    visivel: false,
    inicio_de_linha: true,
});

static LOG: OnceLock<Mutex<fs::File>> = OnceLock::new();

/// Remove as sequências ANSI (para o arquivo de log e para medir a largura).
pub fn sem_ansi(texto: &str) -> String {
    let mut saida = String::with_capacity(texto.len());
    let mut chars = texto.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '\x1b' && chars.peek() == Some(&'[') {
            chars.next();
            for d in chars.by_ref() {
                if d.is_ascii_alphabetic() {
                    break;
                }
            }
        } else {
            saida.push(c);
        }
    }
    saida
}

pub fn largura_visivel(texto: &str) -> usize {
    sem_ansi(texto).chars().count()
}

fn emitir(texto: &str) {
    let mut o = io::stdout().lock();
    let _ = o.write_all(texto.as_bytes());
    let _ = o.flush();
}

fn registrar_no_log(texto: &str) {
    if let Some(log) = LOG.get() {
        if let Ok(mut f) = log.lock() {
            let _ = f.write_all(sem_ansi(texto).replace('\r', "").as_bytes());
        }
    }
}

fn apagar_status(e: &mut Estado) {
    let largura = largura_visivel(&e.desenhado);
    emitir(&format!("\r{}\r", " ".repeat(largura)));
    e.visivel = false;
}

fn desenhar_status(e: &mut Estado) {
    e.desenhado = e.status.clone();
    emitir(&format!("\r{}", e.status));
    e.visivel = true;
}

/// Igual ao ConsoleDinamico.escrever: apaga a linha de status, escreve o texto e
/// redesenha o status por último.
pub fn escrever(texto: &str) {
    if texto.is_empty() {
        return;
    }
    let mut texto = texto.to_owned();
    if texto.contains("\x1b[") && !texto.ends_with(RESET) {
        texto.push_str(RESET); // igual ao autoreset do colorama
    }
    let mut e = ESTADO.lock().unwrap();
    if e.visivel {
        apagar_status(&mut e);
    }
    emitir(&texto);
    registrar_no_log(&texto);
    e.inicio_de_linha = texto.ends_with('\n') || texto.ends_with('\r');
    if e.inicio_de_linha && !e.status.is_empty() {
        desenhar_status(&mut e);
    }
}

/// print() do Python: o texto e depois a quebra de linha.
pub fn imprimir(texto: &str) {
    escrever(texto);
    escrever("\n");
}

/// Linha de status fixa no fim do terminal (None apaga).
pub fn definir_status(texto: Option<String>) {
    let texto = texto.unwrap_or_default();
    let mut e = ESTADO.lock().unwrap();
    if texto == e.status && (e.visivel || texto.is_empty()) {
        return;
    }
    if e.visivel && !texto.is_empty() {
        // Reescreve por cima (sem apagar antes): não pisca no console
        let antes = largura_visivel(&e.desenhado);
        let agora = largura_visivel(&texto);
        let sobra = antes.saturating_sub(agora);
        e.status = texto.clone();
        e.desenhado = texto.clone();
        let extra = if sobra > 0 { format!("{}{}", " ".repeat(sobra), "\x08".repeat(sobra)) } else { String::new() };
        emitir(&format!("\r{texto}{extra}"));
        return;
    }
    if e.visivel {
        apagar_status(&mut e);
    }
    e.status = texto;
    if !e.status.is_empty() && e.inicio_de_linha {
        desenhar_status(&mut e);
    }
}

/// Linha de protocolo para as interfaces gráficas (só no início de uma linha).
pub fn protocolo(linha: &str) {
    let e = ESTADO.lock().unwrap();
    if !e.inicio_de_linha {
        emitir("\n");
    }
    emitir(&format!("{linha}\n"));
    drop(e);
}

// ---------------------------------------------------------------------------
// Log com cores, igual ao ColoredConsoleHandler do Python:
// hora em verde, " - " e a mensagem (branca, amarela em aviso, vermelha em erro)
// ---------------------------------------------------------------------------

/// Só no arquivo de log (como o logging.debug do Python): não aparece no console.
pub fn depurar(msg: &str) {
    registrar_no_log(&format!("{} - DEBUG - {msg}\n", plataforma::hora_local()));
}

pub fn info(msg: &str) {
    imprimir(&format!("{VERDE}{}{RESET} - {BRANCO_CLARO}{msg}{RESET}", plataforma::hora_local()));
}

pub fn aviso(msg: &str) {
    imprimir(&format!("{VERDE}{}{RESET} - {AMARELO}{msg}{RESET}", plataforma::hora_local()));
}

pub fn erro(msg: &str) {
    imprimir(&format!("{VERDE}{}{RESET} - {VERMELHO}{msg}{RESET}", plataforma::hora_local()));
}

/// Arquivo de log por execução (sem cores), como o meu_script.log do Python.
pub fn iniciar_arquivo_de_log() {
    let pasta = if cfg!(windows) {
        std::env::var_os("LOCALAPPDATA")
            .map(PathBuf::from)
            .unwrap_or_else(std::env::temp_dir)
            .join("AutoTEC Plus")
            .join("logs")
    } else if plataforma::eh_admin() {
        PathBuf::from("/var/log/autotec-plus")
    } else {
        std::env::temp_dir().join("autotec-plus-logs")
    };
    if fs::create_dir_all(&pasta).is_err() {
        return;
    }
    let carimbo = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_millis();
    let caminho = pasta.join(format!("acao-{carimbo}-{}.log", std::process::id()));
    if let Ok(f) = fs::OpenOptions::new().create_new(true).write(true).open(caminho) {
        let _ = LOG.set(Mutex::new(f));
    }
}

/// Lê uma linha do teclado mostrando o prompt (igual ao input() do Python).
/// Retorna None quando não há mais entrada (console fechado/redirecionado).
pub fn perguntar(prompt: &str) -> Option<String> {
    escrever(prompt);
    let mut resposta = String::new();
    match io::stdin().read_line(&mut resposta) {
        Ok(0) | Err(_) => None,
        Ok(_) => {
            // No terminal de verdade o eco já pulou a linha; com entrada
            // redirecionada (arquivo/pipe) nada aparece, então registra no log.
            registrar_no_log(&resposta);
            let mut e = ESTADO.lock().unwrap();
            e.inicio_de_linha = true;
            Some(resposta.trim().to_owned())
        }
    }
}
