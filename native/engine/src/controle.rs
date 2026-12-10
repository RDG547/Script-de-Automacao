//! "Pular etapa" e "Cancelar ação", iguais aos do Python: pular encerra só a
//! etapa atual (e os programas que ela abriu); cancelar encerra a ação inteira.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

/// Sinal de parada de uma etapa: quando fica true, os programas dela são encerrados.
pub type Sinal = Arc<AtomicBool>;

pub struct Controle {
    cancelado: AtomicBool,
    pilha: Mutex<Vec<Sinal>>,
    ativo: AtomicBool,
}

pub static CONTROLE: Controle = Controle { cancelado: AtomicBool::new(false), pilha: Mutex::new(Vec::new()), ativo: AtomicBool::new(false) };

impl Controle {
    pub fn iniciar(&self) {
        self.cancelado.store(false, Ordering::SeqCst);
        self.pilha.lock().unwrap().clear();
        self.ativo.store(true, Ordering::SeqCst);
        crate::plataforma::ACAO_ATIVA.store(true, Ordering::SeqCst);
        crate::plataforma::CTRL_C.store(false, Ordering::SeqCst);
    }

    pub fn finalizar(&self) {
        self.ativo.store(false, Ordering::SeqCst);
        self.pilha.lock().unwrap().clear();
        crate::plataforma::ACAO_ATIVA.store(false, Ordering::SeqCst);
    }

    pub fn ativo(&self) -> bool {
        self.ativo.load(Ordering::SeqCst)
    }

    pub fn cancelado(&self) -> bool {
        self.cancelado.load(Ordering::SeqCst) || crate::plataforma::CTRL_C.load(Ordering::SeqCst)
    }

    /// Entra numa etapa: devolve o sinal dela (já ligado se a ação foi cancelada).
    pub fn entrar(&self) -> Sinal {
        let s = Arc::new(AtomicBool::new(self.cancelado()));
        self.pilha.lock().unwrap().push(s.clone());
        s
    }

    pub fn sair(&self, sinal: &Sinal) {
        let mut p = self.pilha.lock().unwrap();
        if let Some(pos) = p.iter().position(|s| Arc::ptr_eq(s, sinal)) {
            p.truncate(pos);
        }
    }

    /// Sinal da etapa atual (para programas abertos fora de uma etapa nova).
    pub fn atual(&self) -> Sinal {
        let p = self.pilha.lock().unwrap();
        p.last().cloned().unwrap_or_else(|| Arc::new(AtomicBool::new(self.cancelado())))
    }

    pub fn pedir_pular(&self) -> bool {
        if !self.ativo() {
            return false;
        }
        if let Some(s) = self.pilha.lock().unwrap().last() {
            s.store(true, Ordering::SeqCst);
        }
        true
    }

    pub fn pedir_cancelar(&self) -> bool {
        if !self.ativo() {
            return false;
        }
        self.cancelado.store(true, Ordering::SeqCst);
        for s in self.pilha.lock().unwrap().iter() {
            s.store(true, Ordering::SeqCst);
        }
        true
    }
}
