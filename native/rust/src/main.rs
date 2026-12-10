use slint::{SharedString,ComponentHandle};
use std::{io::{BufRead,Write},process::{Command,Stdio,ChildStdin},sync::{Arc,Mutex,atomic::{AtomicBool,Ordering}},thread,time::Duration,path::PathBuf};
slint::slint! {
import { Button, CheckBox, TextEdit, ComboBox, ProgressIndicator, ScrollView } from "std-widgets.slint";
export component Dashboard inherits Window {
 title: "AutoTEC Plus v5.0.0 — Rust"; preferred-width: 1200px; preferred-height: 800px; min-width: 800px; min-height: 600px; background: #121324;
 in-out property <int> page: 0;
 in-out property <int> mode: -1;
 in-out property <string> metrics: "CPU • RAM • Armazenamento";
 in-out property <string> recommendation: "Calculando...";
 in-out property <string> status: "Pronto";
 in-out property <float> progress: 0;
 in-out property <string> output: "";
 callback run(string,int,string);
 callback control(string);
 callback terminal();
 HorizontalLayout { padding: 16px; spacing: 16px;
  Rectangle { width: 224px; background: #1e2139; border-radius: 12px;
   VerticalLayout { padding: 12px; spacing: 10px;
    Text { text:"AutoTEC Plus"; color:#00d2ff; font-size:22px; font-weight:700; }
    Text { text:"v5.0.0 • Rust"; color:#9aa0b4; }
    for item[index] in ["Painel de Controle","Instalação de Softwares","Atualizar Sistema","Ativação de Licenças","Otimização e Desempenho"]: Button { text:item; clicked => { root.page=index; } }
    Button { text:"Terminal / CMD"; clicked => { root.terminal(); } }
    Rectangle { vertical-stretch:1; }
   }
  }
  VerticalLayout { spacing: 10px;
   Text { text: ["Painel de Controle","Instalação de Softwares","Atualizar Sistema","Ativação de Licenças","Otimização e Desempenho"][root.page]; color:white; font-size:24px; font-weight:700; }
   Rectangle { background:#1e2139; border-radius:12px; height:60px;
    VerticalLayout { padding:10px; Text { text:root.metrics; color:#00d2ff; font-size:18px; } Text { text:root.recommendation; color:#c4cad9; } }
   }
   HorizontalLayout { Text { text:"Escolha o modo:"; color:white; vertical-alignment:center; } for p[i] in ["Econômico","Equilibrado","Turbo","Automático"]: Button { text: root.mode == i ? "✓ " + p : p; clicked => { root.mode=i; } } }
   if root.page == 0: VerticalLayout {
    Button { text:"Executar Script Completo"; clicked => { root.run("script_completo",root.mode,""); } }
    Button { text:"Atualizar Sistema"; clicked => { root.run("atualizar_sistema",root.mode,""); } }
    Button { text:"Otimizar Desempenho"; clicked => { root.run("desempenho_completo",root.mode,""); } }
   }
   if root.page == 1: VerticalLayout {
    reader := CheckBox { text:"Adobe Acrobat Reader"; checked:true; }
    chrome := CheckBox { text:"Google Chrome"; checked:true; }
    firefox := CheckBox { text:"Mozilla Firefox"; checked:true; }
    rar := CheckBox { text:"WinRAR"; checked:true; }
    vlc := CheckBox { text:"VLC Media Player"; checked:true; }
    office := CheckBox { text:"Microsoft Office"; checked:true; }
    Button { text:"Instalar selecionados"; clicked => { root.run("instalar_softwares",root.mode,(reader.checked?"reader,":"")+(chrome.checked?"chrome,":"")+(firefox.checked?"firefox,":"")+(rar.checked?"winrar,":"")+(vlc.checked?"vlc,":"")+(office.checked?"office,":"")); } }
    Button { text:"Instalar todos"; clicked => { root.run("instalar_softwares",root.mode,"reader,chrome,firefox,winrar,vlc,office"); } }
   }
   if root.page == 2: Button { text:"Atualizar sistema (opcionais e drivers)"; clicked => { root.run("atualizar_sistema",root.mode,""); } }
   if root.page == 3: VerticalLayout {
    Button { text:"Ativar Windows com licença instalada"; clicked => { root.run("ativar_windows",root.mode,""); } }
    Button { text:"Ativar Office com licença instalada"; clicked => { root.run("ativar_office",root.mode,""); } }
   }
   if root.page == 4: VerticalLayout {
    Button { text:"Aplicar todas as configurações"; clicked => { root.run("desempenho_completo",root.mode,""); } }
    Button { text:"Ajustar serviços"; clicked => { root.run("desativar_servicos",root.mode,""); } }
    Button { text:"Configurar aparência"; clicked => { root.run("aparencia",root.mode,""); } }
   }
   Text { text:root.status; color:white; }
   ProgressIndicator { progress:root.progress; }
   HorizontalLayout { Button { text:"Cancelar"; clicked => { root.control("cancel"); } } Button { text:"Pular etapa"; clicked => { root.control("skip"); } } Button { text:"Limpar console"; clicked => { root.output=""; } } }
   TextEdit { text:root.output; read-only:true; vertical-stretch:1; }
  }
 }
}
}
fn engine_command()->Command{let mut cmd=Command::new(engine());#[cfg(windows)] {use std::os::windows::process::CommandExt;cmd.creation_flags(0x08000000);}cmd}
fn engine()->PathBuf{std::env::current_exe().unwrap().with_file_name(if cfg!(windows){"autotec-engine.exe"}else{"autotec-engine"})}
fn main()->Result<(),slint::PlatformError>{
 let a:Vec<String>=std::env::args().collect();if a.iter().any(|x|x=="--version"){println!("5.0.0");return Ok(());}
 if a.iter().any(|x|x=="--terminal"){let r=Command::new(engine()).arg("--terminal").status();std::process::exit(r.ok().and_then(|s|s.code()).unwrap_or(1));}
 let ui=Dashboard::new()?;let active=Arc::new(AtomicBool::new(false));let stdin:Arc<Mutex<Option<ChildStdin>>>=Arc::new(Mutex::new(None));
 let w=ui.as_weak();let running=active.clone();let input=stdin.clone();
 ui.on_run(move|action,mode,apps|{
  let Some(u)=w.upgrade()else{return;};if !(0..4).contains(&mode){u.set_status("Escolha o modo de execução".into());return;}
  if action=="instalar_softwares"&&apps.is_empty(){u.set_status("Selecione um software".into());return;}
  if running.swap(true,Ordering::SeqCst){return;}
  u.set_mode(-1);
  let mut cmd=engine_command();cmd.args([action.as_str(),["economico","equilibrado","turbo","automatico"][mode as usize]]);
  if !apps.is_empty(){cmd.arg(apps.as_str());}
  cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit());
  match cmd.spawn(){
   Ok(mut child)=>{*input.lock().unwrap()=child.stdin.take();let out=child.stdout.take().unwrap();let weak=w.clone();let busy=running.clone();let inp=input.clone();u.set_progress(0.0);u.set_status("Executando...".into());
    thread::spawn(move||{for line in std::io::BufReader::new(out).lines().map_while(Result::ok){let ww=weak.clone();let _=slint::invoke_from_event_loop(move||{if let Some(u)=ww.upgrade(){let parts:Vec<&str>=line.split('|').collect();if parts.len()>=3&&parts[0]=="@@PROGRESS"{u.set_progress(parts[1].parse::<f32>().unwrap_or(0.0)/100.0);u.set_status(parts[2].into());}else{let mut s=u.get_output().to_string();s.push_str(&line);s.push('\n');if s.len()>50000{let mut i=s.len()-50000;while !s.is_char_boundary(i){i+=1;}s=s[i..].to_owned();}u.set_output(s.into());}}});}
    let ok=child.wait().map(|s|s.success()).unwrap_or(false);*inp.lock().unwrap()=None;busy.store(false,Ordering::SeqCst);let _=slint::invoke_from_event_loop(move||{if let Some(u)=weak.upgrade(){u.set_status(if ok{"Concluído".into()}else{"Interrompido ou com falhas".into()});if ok{u.set_progress(1.0);}}});});
   },Err(e)=>{running.store(false,Ordering::SeqCst);u.set_status(e.to_string().into());}
  }
 });
 let input=stdin.clone();ui.on_control(move|s|{if let Some(p)=input.lock().unwrap().as_mut(){let _=writeln!(p,"{s}");let _=p.flush();}});
 let w=ui.as_weak();ui.on_terminal(move||{let r=if cfg!(windows){Command::new("cmd.exe").arg("/k").arg(engine()).arg("--terminal").spawn()}else{Command::new("x-terminal-emulator").arg("-e").arg(engine()).arg("--terminal").spawn()};if r.is_err(){if let Some(u)=w.upgrade(){u.set_status("Use --terminal no executável".into());}}});
 let timer=slint::Timer::default();let weak=ui.as_weak();timer.start(slint::TimerMode::Repeated,Duration::from_secs(5),move||{let w=weak.clone();thread::spawn(move||{if let Ok(r)=engine_command().arg("--metrics").output(){let t=String::from_utf8_lossy(&r.stdout).into_owned();let _=slint::invoke_from_event_loop(move||{if let Some(u)=w.upgrade(){let p:Vec<&str>=t.trim().split('|').collect();if p.len()>=5{u.set_metrics(SharedString::from(format!("CPU {}%  •  RAM {}%  •  Disco {}%",p[1],p[2],p[3])));u.set_recommendation(SharedString::from(format!("Recomendado: {}",p[4])));}}});}});});
 let w=ui.as_weak();let busy=active.clone();let input=stdin.clone();ui.window().on_close_requested(move||{if busy.load(Ordering::SeqCst){if let Some(p)=input.lock().unwrap().as_mut(){let _=writeln!(p,"cancel");let _=p.flush();}if let Some(u)=w.upgrade(){u.set_status("Cancelando. Feche após terminar.".into());}slint::CloseRequestResponse::KeepWindowShown}else{slint::CloseRequestResponse::HideWindow}});
 ui.run()
}
