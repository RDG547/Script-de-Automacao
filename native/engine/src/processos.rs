//! Programas externos (PowerShell, winget, choco, apt...) que podem ser
//! encerrados na hora por "pular" ou "cancelar" e mostram a saída ao vivo,
//! como o rodar() do execucao.py: linhas normais aparecem em cinza com "   │ ";
//! linhas que o programa reescreve com \r (barras de progresso) viram o detalhe
//! da etapa na linha de status.

use std::io::Read;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::Ordering;
use std::sync::mpsc;
use std::thread;
use std::time::Duration;

use crate::console::{self, CINZA, RESET};
use crate::controle::Sinal;
use crate::progresso;

pub struct Opcoes {
    /// Mostra cada linha em cinza com o prefixo "   │ ".
    pub mostrar: bool,
    /// Usa a porcentagem das linhas de progresso (\r) como fração da etapa.
    pub porcentagem: bool,
}

pub const MOSTRAR: Opcoes = Opcoes { mostrar: true, porcentagem: false };
/// Saída do programa escondida (vai só para o log); a porcentagem continua
/// andando e o detalhe da etapa fica o que o chamador definiu.
pub const OCULTO_COM_PCT: Opcoes = Opcoes { mostrar: false, porcentagem: true };
pub const MOSTRAR_COM_PCT: Opcoes = Opcoes { mostrar: true, porcentagem: true };
#[cfg_attr(not(windows), allow(dead_code))]
pub const SILENCIOSO: Opcoes = Opcoes { mostrar: false, porcentagem: false };

/// Resultado de um programa: código de saída (None = não iniciou ou foi encerrado).
pub struct Resultado {
    pub codigo: Option<i32>,
    pub interrompido: bool,
}

impl Resultado {
    pub fn ok(&self) -> bool {
        self.codigo == Some(0) && !self.interrompido
    }
}

fn decodificar(dados: &[u8]) -> String {
    match std::str::from_utf8(dados) {
        Ok(s) => s.trim_start_matches('\u{feff}').to_owned(),
        // Saída em página de código do Windows (cp1252/latin-1)
        Err(_) => dados.iter().map(|&b| b as char).collect(),
    }
}

fn encerrar_arvore(filho: &mut Child) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let _ = Command::new("taskkill")
            .args(["/PID", &filho.id().to_string(), "/T", "/F"])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(0x0800_0000)
            .status();
    }
    #[cfg(unix)]
    unsafe {
        // Primeiro pede para encerrar (apt/dpkg soltam as travas), depois força.
        let grupo = -(filho.id() as i32);
        libc::kill(grupo, libc::SIGTERM);
        for _ in 0..25 {
            if let Ok(Some(_)) = filho.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(200));
        }
        libc::kill(grupo, libc::SIGKILL);
    }
    let _ = filho.kill();
    let _ = filho.wait();
}

fn ler_linhas(mut leitor: impl Read + Send + 'static, tx: mpsc::Sender<Option<(String, bool)>>) -> thread::JoinHandle<()> {
    thread::spawn(move || {
        let mut buffer: Vec<u8> = Vec::new();
        let mut bloco = [0u8; 4096];
        loop {
            let n = match leitor.read(&mut bloco) {
                Ok(0) | Err(_) => break,
                Ok(n) => n,
            };
            buffer.extend_from_slice(&bloco[..n]);
            loop {
                let Some(pos) = buffer.iter().position(|&b| b == b'\n' || b == b'\r') else { break };
                let transitoria = buffer[pos] == b'\r' && buffer.get(pos + 1) != Some(&b'\n');
                // "\r" sozinho no fim do bloco: espera o próximo para saber se é "\r\n"
                if buffer[pos] == b'\r' && pos + 1 == buffer.len() {
                    break;
                }
                let fim = if buffer[pos] == b'\r' && buffer.get(pos + 1) == Some(&b'\n') { pos + 2 } else { pos + 1 };
                let linha = decodificar(&buffer[..pos]);
                buffer.drain(..fim);
                let _ = tx.send(Some((linha, transitoria)));
            }
        }
        if !buffer.is_empty() {
            let _ = tx.send(Some((decodificar(&buffer), false)));
        }
        let _ = tx.send(None);
    })
}

fn porcentagem_da_linha(linha: &str) -> Option<f64> {
    // Procura "NN%" ou "NN,N %" na linha
    let chars: Vec<char> = linha.chars().collect();
    for (i, &c) in chars.iter().enumerate() {
        if c != '%' {
            continue;
        }
        let mut j = i;
        while j > 0 && chars[j - 1] == ' ' && i - j < 1 {
            j -= 1;
        }
        let fim = j;
        while j > 0 && (chars[j - 1].is_ascii_digit() || chars[j - 1] == '.' || chars[j - 1] == ',') {
            j -= 1;
        }
        if j < fim {
            let num: String = chars[j..fim].iter().collect::<String>().replace(',', ".");
            if let Ok(v) = num.parse::<f64>() {
                if v <= 100.0 {
                    return Some(v / 100.0);
                }
            }
        }
    }
    None
}

/// Roda o programa. `ao_ler_linha` recebe cada linha completa (sem cores);
/// se devolver true, a linha já foi tratada e não é mostrada.
pub fn rodar(cmd: Command, sinal: &Sinal, opcoes: Opcoes, ao_ler_linha: impl FnMut(&str) -> bool) -> Resultado {
    rodar_com_espera(cmd, sinal, opcoes, ao_ler_linha, || {})
}

/// Igual ao rodar(), chamando `ao_aguardar` a cada volta da espera (relógios).
pub fn rodar_com_espera(
    mut cmd: Command,
    sinal: &Sinal,
    opcoes: Opcoes,
    mut ao_ler_linha: impl FnMut(&str) -> bool,
    mut ao_aguardar: impl FnMut(),
) -> Resultado {
    if sinal.load(Ordering::SeqCst) {
        return Resultado { codigo: None, interrompido: true };
    }
    cmd.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(unix)]
    {
        use std::os::unix::process::CommandExt;
        cmd.process_group(0);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let mut filho = match cmd.spawn() {
        Ok(f) => f,
        Err(e) => {
            console::erro(&format!("Não foi possível iniciar {:?}: {e}", cmd.get_program()));
            return Resultado { codigo: None, interrompido: false };
        }
    };
    let (tx, rx) = mpsc::channel();
    let mut leitores = Vec::new();
    if let Some(o) = filho.stdout.take() {
        leitores.push(ler_linhas(o, tx.clone()));
    }
    if let Some(e) = filho.stderr.take() {
        leitores.push(ler_linhas(e, tx.clone()));
    }
    drop(tx);
    let mut abertos = leitores.len();
    let mut interrompido = false;
    let mut saiu_em: Option<std::time::Instant> = None;
    while abertos > 0 {
        // O programa terminou, mas um filho dele (msiexec...) segurou a saída aberta
        if saiu_em.is_none() {
            if let Ok(Some(_)) = filho.try_wait() {
                saiu_em = Some(std::time::Instant::now());
            }
        } else if saiu_em.is_some_and(|t| t.elapsed() > Duration::from_secs(3)) {
            break;
        }
        match rx.recv_timeout(Duration::from_millis(200)) {
            Ok(None) => abertos -= 1,
            Ok(Some((bruta, transitoria))) => {
                let linha = console::sem_ansi(&bruta).trim_end().to_owned();
                if linha.trim().is_empty() {
                    continue;
                }
                progresso::atividade();
                if transitoria {
                    let t = linha.trim();
                    let fr = if opcoes.porcentagem { porcentagem_da_linha(t) } else { None };
                    if opcoes.mostrar {
                        let detalhe: String = t.chars().rev().take(90).collect::<Vec<_>>().into_iter().rev().collect();
                        progresso::atualizar(fr, Some(&detalhe));
                    } else if fr.is_some() {
                        progresso::atualizar(fr, None);
                    }
                } else if !ao_ler_linha(&linha) {
                    if opcoes.mostrar {
                        console::imprimir(&format!("{CINZA}   │ {linha}{RESET}"));
                    } else {
                        if opcoes.porcentagem {
                            if let Some(fr) = porcentagem_da_linha(linha.trim()) {
                                progresso::atualizar(Some(fr), None);
                            }
                        }
                        console::depurar(&linha);
                    }
                }
            }
            Err(mpsc::RecvTimeoutError::Timeout) => {}
            Err(mpsc::RecvTimeoutError::Disconnected) => break,
        }
        ao_aguardar();
        if sinal.load(Ordering::SeqCst) && !interrompido {
            interrompido = true;
            encerrar_arvore(&mut filho);
        }
    }
    if abertos == 0 {
        for l in leitores {
            let _ = l.join();
        }
    }
    let codigo = if interrompido { None } else { filho.wait().ok().and_then(|s| s.code()) };
    if sinal.load(Ordering::SeqCst) {
        interrompido = true;
    }
    Resultado { codigo, interrompido }
}
