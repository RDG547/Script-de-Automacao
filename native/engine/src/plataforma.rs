//! Detalhes de cada sistema operacional usados pelo motor: console do Windows
//! (UTF-8 e cores ANSI), largura do terminal, hora local, administrador, som de
//! conclusão e leitura de teclas sem Enter (P = pular, ESC = cancelar).

#[cfg(windows)]
#[allow(non_snake_case, non_camel_case_types, clippy::upper_case_acronyms)]
mod win {
    pub type HANDLE = isize;
    pub const STD_INPUT_HANDLE: u32 = -10i32 as u32;
    pub const STD_OUTPUT_HANDLE: u32 = -11i32 as u32;
    pub const ENABLE_VIRTUAL_TERMINAL_PROCESSING: u32 = 0x0004;
    pub const KEY_EVENT: u16 = 0x0001;

    #[repr(C)]
    #[derive(Default, Clone, Copy)]
    pub struct COORD {
        pub x: i16,
        pub y: i16,
    }
    #[repr(C)]
    #[derive(Default, Clone, Copy)]
    pub struct SMALL_RECT {
        pub left: i16,
        pub top: i16,
        pub right: i16,
        pub bottom: i16,
    }
    #[repr(C)]
    #[derive(Default, Clone, Copy)]
    pub struct CONSOLE_SCREEN_BUFFER_INFO {
        pub size: COORD,
        pub cursor: COORD,
        pub attributes: u16,
        pub window: SMALL_RECT,
        pub maximum: COORD,
    }
    #[repr(C)]
    #[derive(Default, Clone, Copy)]
    pub struct SYSTEMTIME {
        pub year: u16,
        pub month: u16,
        pub day_of_week: u16,
        pub day: u16,
        pub hour: u16,
        pub minute: u16,
        pub second: u16,
        pub milliseconds: u16,
    }
    /// INPUT_RECORD com o KEY_EVENT_RECORD por dentro (20 bytes, igual ao C).
    #[repr(C)]
    #[derive(Default, Clone, Copy)]
    pub struct INPUT_RECORD {
        pub event_type: u16,
        pub _pad: u16,
        pub key_down: i32,
        pub repeat: u16,
        pub virtual_key: u16,
        pub scan_code: u16,
        pub unicode_char: u16,
        pub control_state: u32,
    }

    #[link(name = "kernel32")]
    extern "system" {
        pub fn GetStdHandle(n: u32) -> HANDLE;
        pub fn GetConsoleMode(h: HANDLE, mode: *mut u32) -> i32;
        pub fn SetConsoleMode(h: HANDLE, mode: u32) -> i32;
        pub fn SetConsoleOutputCP(cp: u32) -> i32;
        pub fn SetConsoleCP(cp: u32) -> i32;
        pub fn GetConsoleScreenBufferInfo(h: HANDLE, info: *mut CONSOLE_SCREEN_BUFFER_INFO) -> i32;
        pub fn GetLocalTime(t: *mut SYSTEMTIME);
        pub fn SetConsoleCtrlHandler(handler: Option<unsafe extern "system" fn(u32) -> i32>, add: i32) -> i32;
        pub fn GetNumberOfConsoleInputEvents(h: HANDLE, n: *mut u32) -> i32;
        pub fn ReadConsoleInputW(h: HANDLE, buf: *mut INPUT_RECORD, len: u32, read: *mut u32) -> i32;
        pub fn FlushConsoleInputBuffer(h: HANDLE) -> i32;
    }
    #[link(name = "shell32")]
    extern "system" {
        pub fn IsUserAnAdmin() -> i32;
    }
    #[link(name = "winmm")]
    extern "system" {
        pub fn PlaySoundW(sound: *const u16, module: isize, flags: u32) -> i32;
    }
}

/// Liga UTF-8 e as cores ANSI no console do Windows (no Linux não precisa).
pub fn preparar_console() {
    #[cfg(windows)]
    unsafe {
        win::SetConsoleOutputCP(65001);
        win::SetConsoleCP(65001);
        let h = win::GetStdHandle(win::STD_OUTPUT_HANDLE);
        let mut modo = 0u32;
        if win::GetConsoleMode(h, &mut modo) != 0 {
            win::SetConsoleMode(h, modo | win::ENABLE_VIRTUAL_TERMINAL_PROCESSING);
        }
        // Sem o "Modo de Edição Rápida": um clique na janela congelava o
        // programa (instalação do Office "travada") até alguém apertar Enter.
        let entrada = win::GetStdHandle(win::STD_INPUT_HANDLE);
        let mut modo_entrada = 0u32;
        if win::GetConsoleMode(entrada, &mut modo_entrada) != 0 {
            const ENABLE_QUICK_EDIT_MODE: u32 = 0x0040;
            const ENABLE_EXTENDED_FLAGS: u32 = 0x0080;
            win::SetConsoleMode(entrada, (modo_entrada | ENABLE_EXTENDED_FLAGS) & !ENABLE_QUICK_EDIT_MODE);
        }
    }
}

/// Largura do terminal (igual ao shutil.get_terminal_size((120, 30)) do Python).
pub fn largura_terminal() -> usize {
    #[cfg(windows)]
    unsafe {
        let h = win::GetStdHandle(win::STD_OUTPUT_HANDLE);
        let mut info = win::CONSOLE_SCREEN_BUFFER_INFO::default();
        if win::GetConsoleScreenBufferInfo(h, &mut info) != 0 {
            let w = (info.window.right - info.window.left + 1) as i32;
            if w > 0 {
                return w as usize;
            }
        }
    }
    #[cfg(unix)]
    unsafe {
        let mut ws: libc::winsize = std::mem::zeroed();
        if libc::ioctl(libc::STDOUT_FILENO, libc::TIOCGWINSZ, &mut ws) == 0 && ws.ws_col > 0 {
            return ws.ws_col as usize;
        }
    }
    std::env::var("COLUMNS").ok().and_then(|c| c.parse().ok()).unwrap_or(120)
}

/// Hora local no formato HH:MM:SS (a mesma do log do Python).
pub fn hora_local() -> String {
    #[cfg(windows)]
    unsafe {
        let mut t = win::SYSTEMTIME::default();
        win::GetLocalTime(&mut t);
        return format!("{:02}:{:02}:{:02}", t.hour, t.minute, t.second);
    }
    #[cfg(unix)]
    unsafe {
        let agora = libc::time(std::ptr::null_mut());
        let mut tm: libc::tm = std::mem::zeroed();
        libc::localtime_r(&agora, &mut tm);
        format!("{:02}:{:02}:{:02}", tm.tm_hour, tm.tm_min, tm.tm_sec)
    }
}

/// Executando como Administrador (Windows) ou root (Linux)?
pub fn eh_admin() -> bool {
    #[cfg(windows)]
    unsafe {
        return win::IsUserAnAdmin() != 0;
    }
    #[cfg(unix)]
    unsafe {
        libc::geteuid() == 0
    }
}

/// Toca o mesmo WAV de conclusão do Python (só no Windows, como no Python).
/// Retorna true se tocou.
pub fn tocar_som_conclusao(esperar: bool) -> bool {
    #[cfg(windows)]
    {
        static WAV: &[u8] = include_bytes!("../../../audio_conclusao.wav");
        const SND_ASYNC: u32 = 0x0001;
        const SND_MEMORY: u32 = 0x0004;
        let flags = SND_MEMORY | if esperar { 0 } else { SND_ASYNC };
        return unsafe { win::PlaySoundW(WAV.as_ptr().cast(), 0, flags) != 0 };
    }
    #[cfg(not(windows))]
    {
        let _ = esperar;
        false
    }
}

/// A entrada padrão é um teclado de verdade (e não um arquivo/pipe)?
pub fn stdin_eh_terminal() -> bool {
    #[cfg(windows)]
    unsafe {
        let h = win::GetStdHandle(win::STD_INPUT_HANDLE);
        let mut modo = 0u32;
        return win::GetConsoleMode(h, &mut modo) != 0;
    }
    #[cfg(unix)]
    unsafe {
        libc::isatty(libc::STDIN_FILENO) == 1
    }
}

// ---------------------------------------------------------------------------
// Ctrl+C: durante uma ação cancela a ação; no menu encerra o programa.
// ---------------------------------------------------------------------------

use std::sync::atomic::{AtomicBool, Ordering};

/// Há uma ação rodando (Ctrl+C cancela em vez de fechar o programa).
pub static ACAO_ATIVA: AtomicBool = AtomicBool::new(false);
/// O usuário apertou Ctrl+C durante uma ação.
pub static CTRL_C: AtomicBool = AtomicBool::new(false);

const MSG_ENCERRADO: &[u8] = "\n\x1b[33mPrograma encerrado pelo usuário.\x1b[0m\n".as_bytes();

#[cfg(windows)]
unsafe extern "system" fn manipulador_ctrl(tipo: u32) -> i32 {
    // 0 = CTRL_C_EVENT, 1 = CTRL_BREAK_EVENT
    if tipo <= 1 {
        if ACAO_ATIVA.load(Ordering::SeqCst) {
            CTRL_C.store(true, Ordering::SeqCst);
            return 1;
        }
        use std::io::Write;
        let mut o = std::io::stdout();
        let _ = o.write_all(MSG_ENCERRADO);
        let _ = o.flush();
        std::process::exit(0);
    }
    0
}

#[cfg(unix)]
extern "C" fn manipulador_sigint(_: libc::c_int) {
    if ACAO_ATIVA.load(Ordering::SeqCst) {
        CTRL_C.store(true, Ordering::SeqCst);
        return;
    }
    unsafe {
        libc::write(libc::STDOUT_FILENO, MSG_ENCERRADO.as_ptr().cast(), MSG_ENCERRADO.len());
        libc::_exit(0);
    }
}

pub fn instalar_ctrl_c() {
    #[cfg(windows)]
    unsafe {
        win::SetConsoleCtrlHandler(Some(manipulador_ctrl), 1);
    }
    #[cfg(unix)]
    unsafe {
        let mut sa: libc::sigaction = std::mem::zeroed();
        sa.sa_sigaction = manipulador_sigint as extern "C" fn(libc::c_int) as *const () as usize;
        libc::sigemptyset(&mut sa.sa_mask);
        sa.sa_flags = libc::SA_RESTART;
        libc::sigaction(libc::SIGINT, &sa, std::ptr::null_mut());
    }
}

// ---------------------------------------------------------------------------
// Teclas sem Enter (modo Terminal, durante uma ação)
// ---------------------------------------------------------------------------

#[cfg(unix)]
static TERMIOS_ANTIGO: std::sync::Mutex<Option<libc::termios>> = std::sync::Mutex::new(None);

/// Coloca o terminal em modo "cbreak" (tecla chega sem Enter, sem eco).
pub fn teclado_modo_direto(ligar: bool) {
    #[cfg(unix)]
    unsafe {
        let mut guarda = TERMIOS_ANTIGO.lock().unwrap();
        if ligar {
            if guarda.is_none() {
                let mut t: libc::termios = std::mem::zeroed();
                if libc::tcgetattr(libc::STDIN_FILENO, &mut t) == 0 {
                    *guarda = Some(t);
                    let mut novo = t;
                    novo.c_lflag &= !(libc::ICANON | libc::ECHO);
                    novo.c_cc[libc::VMIN] = 1;
                    novo.c_cc[libc::VTIME] = 0;
                    libc::tcsetattr(libc::STDIN_FILENO, libc::TCSANOW, &novo);
                }
            }
        } else if let Some(t) = guarda.take() {
            libc::tcsetattr(libc::STDIN_FILENO, libc::TCSADRAIN, &t);
        }
    }
    #[cfg(windows)]
    {
        let _ = ligar;
    }
}

/// Espera até `ms` milissegundos por uma tecla. Retorna o caractere (ESC = '\x1b').
/// Descarta teclas digitadas durante a ação (P, ESC, Enter...), para que
/// não sejam lidas como resposta do menu.
pub fn descartar_entrada_pendente() {
    if !stdin_eh_terminal() {
        return;
    }
    #[cfg(windows)]
    unsafe {
        win::FlushConsoleInputBuffer(win::GetStdHandle(win::STD_INPUT_HANDLE));
    }
    #[cfg(unix)]
    unsafe {
        libc::tcflush(libc::STDIN_FILENO, libc::TCIFLUSH);
    }
}

pub fn ler_tecla(ms: u32) -> Option<char> {
    #[cfg(windows)]
    unsafe {
        let h = win::GetStdHandle(win::STD_INPUT_HANDLE);
        let fim = std::time::Instant::now() + std::time::Duration::from_millis(ms as u64);
        loop {
            let mut n = 0u32;
            if win::GetNumberOfConsoleInputEvents(h, &mut n) != 0 && n > 0 {
                let mut rec = win::INPUT_RECORD::default();
                let mut lidos = 0u32;
                if win::ReadConsoleInputW(h, &mut rec, 1, &mut lidos) != 0
                    && lidos == 1
                    && rec.event_type == win::KEY_EVENT
                    && rec.key_down != 0
                    && rec.unicode_char != 0
                {
                    return char::from_u32(rec.unicode_char as u32);
                }
                continue;
            }
            if std::time::Instant::now() >= fim {
                return None;
            }
            std::thread::sleep(std::time::Duration::from_millis(30));
        }
    }
    #[cfg(unix)]
    unsafe {
        let mut pfd = libc::pollfd { fd: libc::STDIN_FILENO, events: libc::POLLIN, revents: 0 };
        if libc::poll(&mut pfd, 1, ms as i32) <= 0 {
            return None;
        }
        let mut b = [0u8; 1];
        if libc::read(libc::STDIN_FILENO, b.as_mut_ptr().cast(), 1) != 1 {
            return None;
        }
        if b[0] == 0x1b {
            // Setas mandam "\x1b[A": só é ESC se vier sozinho
            let mut pfd = libc::pollfd { fd: libc::STDIN_FILENO, events: libc::POLLIN, revents: 0 };
            if libc::poll(&mut pfd, 1, 50) > 0 {
                let mut resto = [0u8; 8];
                libc::read(libc::STDIN_FILENO, resto.as_mut_ptr().cast(), resto.len());
                return None;
            }
        }
        Some(b[0] as char)
    }
}
