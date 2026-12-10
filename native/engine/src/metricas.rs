//! Métricas do sistema em tempo real (CPU, RAM e disco) e informações para as
//! interfaces gráficas, como o obter_metricas_sistema() do interface.py.

use std::io::Write;
use std::thread;
use std::time::Duration;

use sysinfo::{Disks, System};

const GB: f64 = 1024.0 * 1024.0 * 1024.0;

fn sistema() -> System {
    let mut s = System::new();
    s.refresh_memory();
    s.refresh_cpu_usage();
    s
}

/// Perfil sugerido pelo hardware (só uma sugestão; o usuário escolhe).
pub fn recomendado() -> &'static str {
    let s = sistema();
    let memoria = s.total_memory() as f64 / GB;
    let cpus = s.cpus().len();
    if memoria < 6.0 || cpus < 4 {
        "economico"
    } else if memoria >= 16.0 && cpus >= 8 {
        "turbo"
    } else {
        "equilibrado"
    }
}

/// (CPU %, RAM %) agora.
pub fn uso_agora() -> (f64, f64) {
    let mut s = sistema();
    thread::sleep(sysinfo::MINIMUM_CPU_UPDATE_INTERVAL.max(Duration::from_millis(100)));
    s.refresh_cpu_usage();
    let ram = s.used_memory() as f64 * 100.0 / s.total_memory().max(1) as f64;
    (s.global_cpu_usage() as f64, ram)
}

/// Disco do sistema (C:\ no Windows, / no Linux): (usado, total) em bytes,
/// calculado como o shutil.disk_usage do Python (usado = total - livre).
fn disco_do_sistema(discos: &Disks) -> (f64, f64) {
    #[cfg(unix)]
    unsafe {
        let mut st: libc::statvfs = std::mem::zeroed();
        if libc::statvfs(c"/".as_ptr(), &mut st) == 0 {
            let total = st.f_blocks as f64 * st.f_frsize as f64;
            let livre = st.f_bfree as f64 * st.f_frsize as f64;
            return (total - livre, total);
        }
    }
    let alvo = if cfg!(windows) {
        format!("{}\\", std::env::var("SystemDrive").unwrap_or_else(|_| "C:".into()))
    } else {
        "/".to_owned()
    };
    let escolhido = discos
        .list()
        .iter()
        .find(|d| d.mount_point().to_string_lossy().eq_ignore_ascii_case(&alvo))
        .or_else(|| discos.list().first());
    match escolhido {
        Some(d) => {
            let total = d.total_space() as f64;
            (total - d.available_space() as f64, total)
        }
        None => (0.0, 0.0),
    }
}

fn linha(s: &System, discos: &Disks) -> String {
    let total_ram = s.total_memory().max(1) as f64;
    let usada = s.used_memory() as f64;
    let (disco_usado, disco_total) = disco_do_sistema(discos);
    let disco_pct = if disco_total > 0.0 { disco_usado * 100.0 / disco_total } else { 0.0 };
    format!(
        "@@METRICS|{:.0}|{:.0}|{:.0}|{}|{:.1}|{:.1}|{:.1}|{:.1}|{}",
        s.global_cpu_usage(),
        usada * 100.0 / total_ram,
        disco_pct,
        recomendado(),
        usada / GB,
        total_ram / GB,
        disco_usado / GB,
        disco_total / GB,
        s.cpus().len()
    )
}

/// `--metrics`: uma leitura.
pub fn uma_vez() {
    let mut s = sistema();
    thread::sleep(Duration::from_millis(250));
    s.refresh_cpu_usage();
    let discos = Disks::new_with_refreshed_list();
    println!("{}", linha(&s, &discos));
}

/// `--metrics-stream`: uma leitura por segundo até a interface fechar.
pub fn continuo() {
    let mut s = sistema();
    let mut discos = Disks::new_with_refreshed_list();
    let mut voltas = 0u32;
    loop {
        thread::sleep(Duration::from_millis(1000));
        s.refresh_memory();
        s.refresh_cpu_usage();
        voltas += 1;
        if voltas % 10 == 0 {
            discos.refresh(true);
        }
        let mut o = std::io::stdout().lock();
        if writeln!(o, "{}", linha(&s, &discos)).is_err() || o.flush().is_err() {
            break;
        }
    }
}

/// Nome do sistema como no Python (platform.system() + platform.release()).
pub fn nome_do_sistema() -> String {
    if cfg!(windows) {
        System::long_os_version().unwrap_or_else(|| "Windows".into())
    } else {
        format!("Linux {}", System::kernel_version().unwrap_or_default())
    }
}

/// `--info`: administrador, sistema, perfil recomendado, núcleos e instalados.
pub fn info() {
    let s = sistema();
    println!(
        "@@INFO|{}|{}|{}|{}|{}",
        if crate::plataforma::eh_admin() { 1 } else { 0 },
        nome_do_sistema().replace('|', " "),
        recomendado(),
        s.cpus().len(),
        crate::acoes::instalados().join(",")
    );
}
