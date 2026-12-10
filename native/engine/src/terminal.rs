//! Modo Terminal / CMD: banner, menus, submenus e escolha do modo de execução
//! com exatamente o mesmo texto, cores, molduras e espaçamentos do script.py.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;

use crate::acoes::{self, centralizar, APPS, PERFIS};
use crate::console::{self, AMARELO, AZUL_CLARO, BRANCO, CINZA, RESET, VERDE, VERMELHO};
use crate::controle::CONTROLE;
use crate::metricas;
use crate::plataforma;

/// Sem entrada de teclado (console fechado ou redirecionado).
pub struct SemEntrada;

fn perguntar(prompt: &str) -> Result<String, SemEntrada> {
    console::perguntar(prompt).ok_or(SemEntrada)
}

// ---------------------------------------------------------------------------
// Teclas durante uma ação: P = pular etapa, ESC (ou Ctrl+C) = cancelar
// ---------------------------------------------------------------------------

pub struct Teclado {
    ativo: Arc<AtomicBool>,
    thread: Option<thread::JoinHandle<()>>,
}

impl Teclado {
    pub fn iniciar() -> Option<Self> {
        if !plataforma::stdin_eh_terminal() {
            return None;
        }
        let ativo = Arc::new(AtomicBool::new(true));
        let a = ativo.clone();
        let thread = thread::spawn(move || {
            plataforma::teclado_modo_direto(true);
            while a.load(Ordering::SeqCst) {
                if plataforma::CTRL_C.swap(false, Ordering::SeqCst) {
                    CONTROLE.pedir_cancelar();
                }
                match plataforma::ler_tecla(100) {
                    Some('p') | Some('P') => {
                        if CONTROLE.pedir_pular() {
                            console::imprimir(&format!("{AMARELO}» Pulando a etapa atual...{RESET}"));
                        }
                    }
                    Some('\x1b') => {
                        if CONTROLE.pedir_cancelar() {
                            console::imprimir(&format!("{AMARELO}■ Cancelando a ação...{RESET}"));
                        }
                    }
                    _ => {}
                }
            }
            plataforma::teclado_modo_direto(false);
        });
        Some(Self { ativo, thread: Some(thread) })
    }

    pub fn parar(mut self) {
        self.ativo.store(false, Ordering::SeqCst);
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}

// ---------------------------------------------------------------------------
// Escolha do modo de execução (igual ao perfis.escolher_terminal)
// ---------------------------------------------------------------------------

fn escolher_perfil() -> Result<Option<&'static str>, SemEntrada> {
    let rec = metricas::recomendado();
    console::imprimir("\nEscolha o modo de execução (nenhum selecionado automaticamente):");
    for (n, (id, nome, maximo)) in PERFIS.iter().enumerate() {
        let max = maximo.map(|m| m.to_string()).unwrap_or_else(|| "adaptável".into());
        let sufixo = if *id == rec { " — recomendado" } else { "" };
        console::imprimir(&format!("{}. {nome} ({max} tarefas de software){sufixo}", n + 1));
    }
    console::imprimir("0. Voltar");
    loop {
        let escolha = perguntar("Modo: ")?;
        match escolha.as_str() {
            "0" => return Ok(None),
            "1" | "2" | "3" | "4" => return Ok(Some(PERFIS[escolha.parse::<usize>().unwrap() - 1].0)),
            _ => console::imprimir("Selecione uma opção válida."),
        }
    }
}

/// Igual ao executar_acao_por_id do Python.
fn executar_acao_por_id(acao: &str, apps: &[String]) -> Result<&'static str, SemEntrada> {
    let titulo = acoes::titulo(acao);
    if acoes::so_windows(acao) && !acoes::WINDOWS {
        console::imprimir(&format!("{AMARELO}⚠ '{titulo}' depende de recursos exclusivos do Windows.{RESET}"));
        return Ok("erro");
    }
    let mut perfil = "equilibrado";
    if acoes::usa_perfil(acao) {
        match escolher_perfil()? {
            None => return Ok("voltou"),
            Some(p) => perfil = p,
        }
        console::imprimir(&format!("Modo escolhido: {}", acoes::nome_perfil(perfil)));
    }
    let fim = acoes::executar_acao(acao, apps, perfil);
    if fim.estado == "concluido" || fim.estado == "aviso" {
        acoes::som_conclusao(false);
    }
    Ok(fim.estado)
}

/// Roda a ação escolhida no menu e, se ela chegou a rodar, volta ao MENU
/// PRINCIPAL (inclusive quando veio de um submenu). Igual ao script.py.
fn acao_do_menu(acao: &str, apps: &[String]) -> Result<bool, SemEntrada> {
    if executar_acao_por_id(acao, apps)? == "voltou" {
        return Ok(false);
    }
    plataforma::descartar_entrada_pendente();
    console::imprimir(&format!("\n{CINZA}↩ Voltando ao menu principal...{RESET}"));
    Ok(true)
}

fn todos_os_apps() -> Vec<String> {
    APPS.iter().map(|(id, _)| id.to_string()).collect()
}

// ---------------------------------------------------------------------------
// Menus (mesmo texto e molduras do script.py)
// ---------------------------------------------------------------------------

fn menu_interativo() -> Result<(), SemEntrada> {
    acoes::mostrar_banner();
    loop {
        let lb = AZUL_CLARO;
        console::imprimir(&format!("\n{lb}╔══════════════════════════════════════════════════════╗{RESET}"));
        console::imprimir(&format!("{lb}║ {AMARELO}                 MENU PRINCIPAL                 {lb}     ║{RESET}"));
        console::imprimir(&format!("{lb}╠══════════════════════════════════════════════════════╣{RESET}"));
        console::imprimir(&format!("{lb}║ {VERDE}1. Executar o script completo{lb}                        ║{RESET}"));
        console::imprimir(&format!("{lb}║ {BRANCO}2. Ativar o Windows{lb}                                  ║{RESET}"));
        console::imprimir(&format!("{lb}║ {BRANCO}3. Ativar o Office{lb}                                   ║{RESET}"));
        console::imprimir(&format!("{lb}║ {BRANCO}4. Instalar softwares (inclui Office){lb}                ║{RESET}"));
        console::imprimir(&format!("{lb}║ {BRANCO}5. Atualizar Sistema{lb}                                 ║{RESET}"));
        console::imprimir(&format!("{lb}║ {BRANCO}6. Configurações de desempenho{lb}                       ║{RESET}"));
        console::imprimir(&format!("{lb}║ {VERMELHO}7. Sair{lb}                                              ║{RESET}"));
        console::imprimir(&format!("{lb}╚══════════════════════════════════════════════════════╝{RESET}"));

        let opcao = perguntar(&format!("{lb}Escolha uma opção (1-7): {RESET}"))?;
        match opcao.as_str() {
            "1" => {
                acao_do_menu("script_completo", &[])?;
            }
            "2" => {
                acao_do_menu("ativar_windows", &[])?;
            }
            "3" => {
                acao_do_menu("ativar_office", &[])?;
            }
            "4" => menu_softwares()?,
            "5" => {
                acao_do_menu("atualizar_sistema", &[])?;
            }
            "6" => menu_desempenho()?,
            "7" => {
                console::imprimir(&format!("{AMARELO}Encerrando...{RESET}"));
                return Ok(());
            }
            _ => console::imprimir(&format!("{VERMELHO}✗ Opção inválida. Por favor, escolha novamente.{RESET}")),
        }
    }
}

fn ljust(texto: &str, largura: usize) -> String {
    let n = texto.chars().count();
    if n >= largura {
        texto.to_owned()
    } else {
        format!("{texto}{}", " ".repeat(largura - n))
    }
}

fn menu_softwares() -> Result<(), SemEntrada> {
    let lb = AZUL_CLARO;
    loop {
        console::imprimir(&format!("\n{lb}╔══════════════════════════════════════════════╗{RESET}"));
        console::imprimir(&format!("{lb}║{AMARELO}{}{lb}║{RESET}", centralizar("INSTALAÇÃO DE SOFTWARES", 46)));
        console::imprimir(&format!("{lb}╠══════════════════════════════════════════════╣{RESET}"));
        console::imprimir(&format!("{lb}║ {VERDE}{}{lb}║{RESET}", ljust("1. Instalar todos os softwares", 45)));
        console::imprimir(&format!("{lb}║ {BRANCO}{}{lb}║{RESET}", ljust("2. Escolher um ou mais softwares", 45)));
        console::imprimir(&format!("{lb}║ {VERMELHO}{}{lb}║{RESET}", ljust("3. Voltar", 45)));
        console::imprimir(&format!("{lb}╚══════════════════════════════════════════════╝{RESET}"));

        let sub = perguntar(&format!("{lb}Escolha uma opção (1-3): {RESET}"))?;
        match sub.as_str() {
            "1" => {
                if acao_do_menu("instalar_softwares", &todos_os_apps())? {
                    return Ok(());
                }
            }
            "2" => {
                console::imprimir(&format!("\n{lb}Softwares disponíveis:{RESET}"));
                for (i, (id, nome)) in APPS.iter().enumerate() {
                    let situacao = if acoes::instalado(id) { format!(" {VERDE}(instalado){RESET}") } else { String::new() };
                    console::imprimir(&format!("{lb}{}. {AMARELO}{nome}{RESET}{situacao}", i + 1));
                }
                console::imprimir(&format!("{lb}{}. {VERMELHO}Voltar{RESET}", APPS.len() + 1));
                let resposta = perguntar(&format!(
                    "{lb}Número(s) do(s) software(s), separados por vírgula (ex.: 1,3): {RESET}"
                ))?;
                let mut escolhidos: Vec<String> = Vec::new();
                let mut invalido = false;
                for parte in resposta.replace(';', ",").split(',') {
                    let parte = parte.trim();
                    if parte.is_empty() {
                        continue;
                    }
                    match parte.parse::<usize>() {
                        Ok(n) if n == APPS.len() + 1 => {
                            escolhidos.clear();
                            break;
                        }
                        Ok(n) if (1..=APPS.len()).contains(&n) => {
                            let id = APPS[n - 1].0.to_owned();
                            if !escolhidos.contains(&id) {
                                escolhidos.push(id);
                            }
                        }
                        _ => {
                            invalido = true;
                            break;
                        }
                    }
                }
                if invalido {
                    console::imprimir(&format!(
                        "{VERMELHO}✗ Opção inválida. Use números de 1 a {}.{RESET}",
                        APPS.len() + 1
                    ));
                    continue;
                }
                if !escolhidos.is_empty() {
                    if acao_do_menu("instalar_softwares", &escolhidos)? {
                        return Ok(());
                    }
                }
            }
            "3" => return Ok(()),
            _ => console::imprimir(&format!("{VERMELHO}✗ Opção inválida. Por favor, tente novamente.{RESET}")),
        }
    }
}

fn menu_desempenho() -> Result<(), SemEntrada> {
    let lb = AZUL_CLARO;
    loop {
        console::imprimir(&format!("\n{lb}╔═══════════════════════════════════════════════╗{RESET}"));
        console::imprimir(&format!("{lb}║{AMARELO}{}{lb}║{RESET}", centralizar("CONFIGURAÇÕES DE DESEMPENHO", 47)));
        console::imprimir(&format!("{lb}╠═══════════════════════════════════════════════╣{RESET}"));
        console::imprimir(&format!("{lb}║ {VERDE}{}{lb}║{RESET}", ljust("1. Aplicar todas as configurações", 46)));
        console::imprimir(&format!("{lb}║ {BRANCO}{}{lb}║{RESET}", ljust("2. Desativar serviços do Windows", 46)));
        console::imprimir(&format!("{lb}║ {BRANCO}{}{lb}║{RESET}", ljust("3. Configurar aparência para melhor desempenho", 46)));
        console::imprimir(&format!("{lb}║ {VERMELHO}{}{lb}║{RESET}", ljust("4. Voltar", 46)));
        console::imprimir(&format!("{lb}╚═══════════════════════════════════════════════╝{RESET}"));

        let opcao = perguntar(&format!("{lb}Escolha uma opção (1-4): {RESET}"))?;
        match opcao.as_str() {
            "1" => {
                if acao_do_menu("desempenho_completo", &[])? {
                    return Ok(());
                }
            }
            "2" => {
                if acao_do_menu("desativar_servicos", &[])? {
                    return Ok(());
                }
            }
            "3" => {
                if acao_do_menu("aparencia", &[])? {
                    return Ok(());
                }
            }
            "4" => return Ok(()),
            _ => console::imprimir(&format!("{VERMELHO}✗ Opção inválida. Por favor, tente novamente.{RESET}")),
        }
    }
}

/// Ponto de entrada do modo Terminal (igual ao script.main do Python).
pub fn main() -> i32 {
    plataforma::preparar_console();
    plataforma::instalar_ctrl_c();
    console::iniciar_arquivo_de_log();
    if menu_interativo().is_err() {
        // Sem entrada de teclado (console fechado/redirecionado)
        console::imprimir(&format!(
            "\n{VERMELHO}✗ Entrada do teclado indisponível. Execute o programa em um terminal/CMD.{RESET}"
        ));
    }
    let _ = CINZA;
    acoes::limpar_temporarios();
    0
}
