//! Progresso da ação atual (etapas, porcentagem, detalhe e tempos), igual à
//! classe Progresso do execucao.py, e a linha de status do terminal (barra
//! verde + etapa + tempo + teclas), igual ao formatar_status do Python.

use std::cell::Cell;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use crate::console::{self, AMARELO, BRANCO_CLARO, CINZA, RESET, VERDE};
use crate::plataforma;

struct Quadro {
    nome: String,
    indice: Option<usize>,
    total: Option<usize>,
    fracao: Option<f64>,
    detalhe: String,
    inicio: Instant,
}

struct Progresso {
    titulo: String,
    estado: &'static str, // ocioso | executando | concluido | aviso | cancelado | erro
    inicio: Option<Instant>,
    fim: Option<Instant>,
    ultima_atividade: Option<Instant>,
    pilha: Vec<Quadro>,
    mensagem_final: String,
}

static PROGRESSO: Mutex<Progresso> = Mutex::new(Progresso {
    titulo: String::new(),
    estado: "ocioso",
    inicio: None,
    fim: None,
    ultima_atividade: None,
    pilha: Vec::new(),
    mensagem_final: String::new(),
});

thread_local! {
    /// Tarefas em paralelo têm o progresso próprio (invisível), como no Python.
    static EM_PARALELO: Cell<bool> = const { Cell::new(false) };
}

pub fn marcar_thread_paralela() {
    EM_PARALELO.with(|c| c.set(true));
}

fn em_paralelo() -> bool {
    EM_PARALELO.with(|c| c.get())
}

pub struct Instantaneo {
    pub titulo: String,
    pub estado: &'static str,
    pub porcentagem: Option<f64>,
    pub caminho: Vec<String>,
    pub detalhe: String,
    pub tempo_total: f64,
    pub tempo_etapa: f64,
    pub sem_atividade: f64,
}

pub fn iniciar_acao(titulo: &str) {
    let mut p = PROGRESSO.lock().unwrap();
    p.pilha.clear();
    p.titulo = titulo.to_owned();
    p.estado = "executando";
    let agora = Instant::now();
    p.inicio = Some(agora);
    p.ultima_atividade = Some(agora);
    p.fim = None;
    p.mensagem_final.clear();
}

pub fn finalizar_acao(estado: &'static str, mensagem: &str) {
    let mut p = PROGRESSO.lock().unwrap();
    p.estado = estado;
    p.mensagem_final = mensagem.to_owned();
    p.fim = Some(Instant::now());
    p.pilha.clear();
}

/// Entra numa etapa. Retorna a profundidade (para sair dela depois).
pub fn entrar(nome: &str, indice: Option<usize>, total: Option<usize>) -> Option<usize> {
    if em_paralelo() {
        return None;
    }
    let mut p = PROGRESSO.lock().unwrap();
    p.pilha.push(Quadro { nome: nome.to_owned(), indice, total, fracao: None, detalhe: String::new(), inicio: Instant::now() });
    p.ultima_atividade = Some(Instant::now());
    Some(p.pilha.len() - 1)
}

pub fn sair(posicao: Option<usize>) {
    let Some(pos) = posicao else { return };
    let mut p = PROGRESSO.lock().unwrap();
    if pos < p.pilha.len() {
        let (indice, total) = (p.pilha[pos].indice, p.pilha[pos].total);
        p.pilha.truncate(pos);
        if pos > 0 {
            if let (Some(i), Some(t)) = (indice, total) {
                p.pilha[pos - 1].fracao = Some((i as f64 / t as f64).min(1.0));
            }
        }
    }
    p.ultima_atividade = Some(Instant::now());
}

/// Atualiza a etapa mais interna (fração de 0 a 1 e/ou texto de detalhe).
pub fn atualizar(fracao: Option<f64>, detalhe: Option<&str>) {
    if em_paralelo() {
        atividade();
        return;
    }
    let mut p = PROGRESSO.lock().unwrap();
    let agora = Instant::now();
    if let Some(q) = p.pilha.last_mut() {
        if let Some(f) = fracao {
            q.fracao = Some(f.clamp(0.0, 1.0));
        }
        if let Some(d) = detalhe {
            q.detalhe = d.to_owned();
        }
    }
    p.ultima_atividade = Some(agora);
}

/// Atualiza o detalhe sem marcar atividade (relógios de espera).
pub fn detalhe_sem_atividade(detalhe: &str) {
    if em_paralelo() {
        return;
    }
    let mut p = PROGRESSO.lock().unwrap();
    if let Some(q) = p.pilha.last_mut() {
        q.detalhe = detalhe.to_owned();
    }
}

pub fn atividade() {
    PROGRESSO.lock().unwrap().ultima_atividade = Some(Instant::now());
}

fn porcentagem(pilha: &[Quadro]) -> Option<f64> {
    let mut pct = 0.0;
    let mut escala = 1.0;
    let mut conhecido = false;
    for (i, q) in pilha.iter().enumerate() {
        let ultimo = i + 1 == pilha.len();
        if let (Some(ind), Some(tot)) = (q.indice, q.total) {
            if tot > 0 {
                pct += escala * (ind as f64 - 1.0) / tot as f64;
                escala /= tot as f64;
                conhecido = true;
            }
        }
        if ultimo {
            if let Some(f) = q.fracao {
                pct += escala * f;
                conhecido = true;
            }
        }
    }
    if conhecido {
        Some((pct * 100.0).min(100.0))
    } else {
        None
    }
}

pub fn instantaneo() -> Instantaneo {
    let p = PROGRESSO.lock().unwrap();
    let agora = Instant::now();
    let caminho = p
        .pilha
        .iter()
        .enumerate()
        .map(|(i, q)| match (q.indice, q.total) {
            (Some(ind), Some(tot)) if i > 0 => format!("{} ({ind}/{tot})", q.nome),
            (Some(ind), Some(tot)) => format!("Etapa {ind}/{tot}: {}", q.nome),
            _ => q.nome.clone(),
        })
        .collect();
    let topo = p.pilha.last();
    let porcentagem = match p.estado {
        "executando" => porcentagem(&p.pilha),
        "concluido" | "aviso" => Some(100.0),
        _ => None,
    };
    Instantaneo {
        titulo: p.titulo.clone(),
        estado: p.estado,
        porcentagem,
        caminho,
        detalhe: topo.map(|q| q.detalhe.clone()).unwrap_or_default(),
        tempo_total: p.inicio.map(|i| p.fim.unwrap_or(agora).duration_since(i).as_secs_f64()).unwrap_or(0.0),
        tempo_etapa: topo.map(|q| agora.duration_since(q.inicio).as_secs_f64()).unwrap_or(0.0),
        sem_atividade: if p.estado == "executando" {
            p.ultima_atividade.map(|u| agora.duration_since(u).as_secs_f64()).unwrap_or(0.0)
        } else {
            0.0
        },
    }
}

pub fn formatar_tempo(segundos: f64) -> String {
    let s = segundos.max(0.0) as u64;
    let (h, resto) = (s / 3600, s % 3600);
    let (m, s) = (resto / 60, resto % 60);
    if h > 0 {
        format!("{h:02}:{m:02}:{s:02}")
    } else {
        format!("{m:02}:{s:02}")
    }
}

// No console do Windows (fonte Consolas) os caracteres braille viram quadradinhos
const GIRO: &[char] = if cfg!(windows) { &['|', '/', '-', '\\'] } else { &['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'] };

/// Linha de status do terminal: barra verde + etapa + tempo (+ teclas).
pub fn formatar_status(snap: &Instantaneo, quadro: usize, com_dicas: bool) -> String {
    let largura_total = plataforma::largura_terminal().saturating_sub(1).clamp(60, 200);
    let tamanho_barra = 22usize;
    let (barra, pct_txt) = match snap.porcentagem {
        None => {
            let pos = quadro % tamanho_barra;
            let mut b: String = "░".repeat(pos) + "███" + &"░".repeat(tamanho_barra.saturating_sub(pos + 3));
            b = b.chars().take(tamanho_barra).collect();
            (b, " ...%".to_owned())
        }
        Some(pct) => {
            let cheio = ((tamanho_barra as f64 * pct / 100.0).round() as usize).min(tamanho_barra);
            ("█".repeat(cheio) + &"░".repeat(tamanho_barra - cheio), format!("{pct:4.0}%"))
        }
    };
    let giro = GIRO[quadro % GIRO.len()];
    let tempo = formatar_tempo(snap.tempo_total);
    let mut caminho = if snap.caminho.is_empty() { snap.titulo.clone() } else { snap.caminho.join(" › ") };
    if !snap.detalhe.is_empty() {
        caminho = format!("{caminho} › {}", snap.detalhe);
    }
    let aviso = if snap.sem_atividade >= 30.0 { format!(" (sem saída há {})", formatar_tempo(snap.sem_atividade)) } else { String::new() };
    let dicas = if com_dicas { "  [P] pular  [ESC] cancelar" } else { "" };
    let esquerda = format!("{giro} {pct_txt} [{barra}] ");
    let esq_len = esquerda.chars().count();
    let mut escolha = ("", "");
    let mut espaco = 0i64;
    for (a, d) in [(aviso.as_str(), dicas), (aviso.as_str(), ""), ("", "")] {
        let direita = format!(" │ {tempo}{a}{d}");
        espaco = largura_total as i64 - esq_len as i64 - direita.chars().count() as i64;
        escolha = (a, d);
        if espaco >= 14 {
            break;
        }
    }
    let espaco = espaco.max(0) as usize;
    let n = caminho.chars().count();
    let caminho = if n > espaco {
        if espaco > 1 {
            let fim: String = caminho.chars().skip(n - (espaco - 1)).collect();
            format!("…{fim}")
        } else {
            String::new()
        }
    } else {
        format!("{caminho}{}", " ".repeat(espaco - n))
    };
    let cor_tempo = if escolha.0.is_empty() { CINZA } else { AMARELO };
    format!(
        "{VERDE}{giro} {pct_txt} [{barra}]{RESET} {BRANCO_CLARO}{caminho}{RESET}{cor_tempo} │ {tempo}{}{RESET}{CINZA}{}{RESET}",
        escolha.0, escolha.1
    )
}

fn limpar(texto: &str) -> String {
    texto.replace(['|', '\r', '\n'], " ")
}

/// Linha "@@STATUS|..." para o painel de progresso das interfaces gráficas.
pub fn linha_status_gui(s: &Instantaneo) -> String {
    format!(
        "@@STATUS|{}|{}|{}|{}|{:.0}|{:.0}|{:.0}|{}",
        s.estado,
        s.porcentagem.map(|p| format!("{p:.1}")).unwrap_or_default(),
        limpar(&s.caminho.join(" › ")),
        limpar(&s.detalhe),
        s.tempo_total,
        s.tempo_etapa,
        s.sem_atividade,
        limpar(&s.titulo)
    )
}

/// Atualiza a linha de status várias vezes por segundo enquanto a ação roda.
pub struct Relogio {
    parar: Arc<AtomicBool>,
    thread: Option<thread::JoinHandle<()>>,
}

impl Relogio {
    pub fn iniciar() -> Self {
        let parar = Arc::new(AtomicBool::new(false));
        let p = parar.clone();
        let thread = thread::spawn(move || {
            let mut quadro = 0usize;
            let mut ultimo_gui = String::new();
            let mut ultimo_envio = Instant::now() - Duration::from_secs(10);
            while !p.load(Ordering::SeqCst) {
                thread::sleep(Duration::from_millis(250));
                if p.load(Ordering::SeqCst) {
                    break;
                }
                let snap = instantaneo();
                if snap.estado != "executando" {
                    continue;
                }
                if console::modo_gui() {
                    let linha = linha_status_gui(&snap);
                    if linha != ultimo_gui || ultimo_envio.elapsed() >= Duration::from_secs(1) {
                        console::protocolo(&linha);
                        ultimo_gui = linha;
                        ultimo_envio = Instant::now();
                    }
                } else {
                    console::definir_status(Some(formatar_status(&snap, quadro, true)));
                }
                quadro += 1;
            }
        });
        Self { parar, thread: Some(thread) }
    }

    pub fn parar(mut self) {
        self.parar.store(true, Ordering::SeqCst);
        if let Some(t) = self.thread.take() {
            let _ = t.join();
        }
    }
}

/// Fração da etapa atual sem contar como "atividade" (o contador "sem saída
/// há..." só zera com a saída real dos programas).
pub fn fracao_sem_atividade(fracao: f64) {
    if em_paralelo() {
        return;
    }
    let mut p = PROGRESSO.lock().unwrap();
    if let Some(q) = p.pilha.last_mut() {
        q.fracao = Some(fracao.clamp(0.0, 1.0));
    }
}
