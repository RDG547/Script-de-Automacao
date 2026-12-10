//! Motor nativo do AutoTEC Plus (usado pelas versões C#, C++ e Rust).
//!
//! - `--terminal` (ou sem argumentos): modo Terminal / CMD, com o mesmo banner,
//!   menus, cores, ícones e barra de progresso da versão Python.
//! - `<ação> <perfil> [programas]`: roda uma ação para uma interface gráfica.
//!   O texto é o mesmo do Terminal (com cores ANSI) e o progresso chega em
//!   linhas "@@STATUS|..." e "@@DONE|...". Comandos pela entrada padrão:
//!   "pular" (ou "skip") e "cancelar" (ou "cancel").
//! - `--metrics`, `--metrics-stream`, `--info`, `--banner`: dados para as interfaces.

mod acoes;
mod console;
mod controle;
mod metricas;
mod plataforma;
mod processos;
mod progresso;
mod terminal;

use std::io::BufRead;
use std::sync::atomic::Ordering;

use console::{AMARELO, RESET, VERMELHO};
use controle::CONTROLE;

pub const VERSAO: &str = "5.1.1";

/// Comandos vindos da interface gráfica (botões Pular etapa / Cancelar).
fn ouvir_interface() {
    std::thread::spawn(|| {
        let entrada = std::io::stdin();
        for linha in entrada.lock().lines().map_while(Result::ok) {
            match linha.trim() {
                "pular" | "skip" => {
                    if CONTROLE.pedir_pular() {
                        console::imprimir(&format!("{AMARELO}» Pulando a etapa atual...{RESET}"));
                    }
                }
                "cancelar" | "cancel" => {
                    if CONTROLE.pedir_cancelar() {
                        console::imprimir(&format!("{AMARELO}■ Cancelando a ação...{RESET}"));
                    }
                }
                _ => {}
            }
        }
        // A interface fechou: não deixa programas rodando sozinhos
        CONTROLE.pedir_cancelar();
    });
}

fn modo_interface(args: &[String]) -> i32 {
    console::ativar_modo_gui();
    console::iniciar_arquivo_de_log();
    let acao = args[0].as_str();
    let perfil = args.get(1).map(String::as_str).unwrap_or("equilibrado");
    let apps: Vec<String> = match args.get(2) {
        Some(lista) => lista.split(',').map(str::trim).filter(|x| !x.is_empty()).map(str::to_owned).collect(),
        None => acoes::APPS.iter().map(|(id, _)| id.to_string()).collect(),
    };
    let fim = |estado: &str, msg: &str, tempo: f64| {
        console::protocolo(&format!("@@DONE|{estado}|{}|{tempo:.0}", msg.replace('|', " ")));
    };
    let valido = acoes::ACOES.contains(&acao)
        && acoes::PERFIS.iter().any(|(id, _, _)| *id == perfil)
        && apps.iter().all(|a| acoes::APPS.iter().any(|(id, _)| id == a));
    if !valido {
        console::imprimir(&format!("{VERMELHO}✗ Ação, perfil ou programa inválido.{RESET}"));
        fim("erro", "Ação, perfil ou programa inválido.", 0.0);
        return 2;
    }
    let titulo = acoes::titulo(acao);
    if acoes::so_windows(acao) && !acoes::WINDOWS {
        console::imprimir(&format!("{AMARELO}⚠ '{titulo}' depende de recursos exclusivos do Windows.{RESET}"));
        fim("erro", "Recurso exclusivo do Windows", 0.0);
        return 1;
    }
    if !plataforma::eh_admin() {
        console::imprimir(&format!(
            "{VERMELHO}✗ Execute como administrador (Windows) ou root (Linux).{RESET}"
        ));
        fim("erro", "Execute como administrador (Windows) ou root (Linux).", 0.0);
        return 1;
    }
    if acoes::usa_perfil(acao) {
        console::imprimir(&format!("Modo escolhido: {}", acoes::nome_perfil(perfil)));
    }
    ouvir_interface();
    let resultado = acoes::executar_acao(acao, &apps, perfil);
    let tocar = resultado.estado == "concluido" || resultado.estado == "aviso";
    if tocar && acoes::WINDOWS {
        console::imprimir(&format!("{}♪ Som de conclusão reproduzido{RESET}", console::VERDE));
    }
    fim(resultado.estado, &resultado.mensagem, resultado.tempo);
    if tocar {
        // Toca até o fim antes de sair (a interface já recebeu o @@DONE)
        plataforma::tocar_som_conclusao(true);
    }
    acoes::limpar_temporarios();
    if resultado.estado == "concluido" {
        0
    } else {
        1
    }
}

fn autoteste() {
    assert_eq!(acoes::limite("economico"), 2);
    assert_eq!(acoes::limite("equilibrado"), 3);
    assert_eq!(acoes::limite("turbo"), 6);
    assert_eq!(acoes::limite("invalido"), 0);
    assert!(include_str!("updates.ps1").contains("BrowseOnly=1"));
    assert_eq!(acoes::centralizar("PROCESSO CONCLUÍDO!", 54).chars().count(), 54);
    assert_eq!(acoes::centralizar("ab", 5), "  ab ");
    assert_eq!(acoes::centralizar("abc", 6), " abc  ");
    // Pular encerra só a etapa atual; cancelar encerra todas
    CONTROLE.iniciar();
    let externa = CONTROLE.entrar();
    let interna = CONTROLE.entrar();
    assert!(CONTROLE.pedir_pular());
    assert!(interna.load(Ordering::SeqCst));
    assert!(!externa.load(Ordering::SeqCst));
    CONTROLE.sair(&interna);
    assert!(CONTROLE.pedir_cancelar());
    assert!(externa.load(Ordering::SeqCst));
    assert!(CONTROLE.entrar().load(Ordering::SeqCst));
    CONTROLE.finalizar();
    let s = progresso::Instantaneo {
        titulo: "Teste".into(),
        estado: "executando",
        porcentagem: Some(50.0),
        caminho: vec!["Etapa 1/2: A".into()],
        detalhe: String::new(),
        tempo_total: 61.0,
        tempo_etapa: 1.0,
        sem_atividade: 0.0,
    };
    let status = progresso::formatar_status(&s, 0, true);
    assert!(status.contains("[P] pular") && status.contains("01:01") && status.contains("50%"));
    println!("OK");
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let codigo = match args.first().map(String::as_str) {
        Some("--version") => {
            println!("{VERSAO}");
            0
        }
        Some("--metrics") => {
            metricas::uma_vez();
            0
        }
        Some("--metrics-stream") => {
            metricas::continuo();
            0
        }
        Some("--info") => {
            metricas::info();
            0
        }
        Some("--banner") => {
            plataforma::preparar_console();
            acoes::mostrar_banner();
            0
        }
        Some("--self-test") => {
            autoteste();
            0
        }
        None | Some("--terminal") => terminal::main(),
        Some(_) => modo_interface(&args),
    };
    std::process::exit(codigo);
}
