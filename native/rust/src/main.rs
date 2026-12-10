use slint::{SharedString,ComponentHandle};
use std::{io::{BufRead,Write},process::{Command,Stdio,ChildStdin},sync::{Arc,Mutex,atomic::{AtomicBool,Ordering}},thread,time::Duration,path::PathBuf};
slint::include_modules!();
fn engine_command()->Command{let mut cmd=Command::new(engine());#[cfg(windows)] {use std::os::windows::process::CommandExt;cmd.creation_flags(0x08000000);}cmd}
static ENGINE_BYTES:&[u8]=include_bytes!("autotec-engine.bin");fn engine()->PathBuf{let name=if cfg!(windows){"autotec-engine.exe"}else{"autotec-engine"};let sibling=std::env::current_exe().unwrap().with_file_name(name);if sibling.exists()&&std::fs::metadata(&sibling).map(|m|m.len()>1024).unwrap_or(false){return sibling;}let dir=std::env::temp_dir().join("AutoTEC");let _=std::fs::create_dir_all(&dir);let dest=dir.join(name);if !dest.exists()||std::fs::metadata(&dest).map(|m|m.len()<=1024).unwrap_or(true){let _=std::fs::write(&dest,ENGINE_BYTES);}#[cfg(unix)]{use std::os::unix::fs::PermissionsExt;let _=std::fs::set_permissions(&dest,std::fs::Permissions::from_mode(0o755));}dest}
#[cfg(windows)]
fn elevate(terminal:bool)->bool{
 use std::os::windows::ffi::OsStrExt;
 #[link(name="shell32")]
 extern "system" {fn IsUserAnAdmin()->i32;fn ShellExecuteW(hwnd:isize,op:*const u16,file:*const u16,params:*const u16,dir:*const u16,show:i32)->isize;}
 unsafe{if IsUserAnAdmin()!=0{return true;}}
 let path=std::env::current_exe().expect("executável");let path:Vec<u16>=path.as_os_str().encode_wide().chain(Some(0)).collect();
 let op:Vec<u16>="runas".encode_utf16().chain(Some(0)).collect();
 let params:Vec<u16>=(if terminal{"--terminal"}else{""}).encode_utf16().chain(Some(0)).collect();
 let result=unsafe{ShellExecuteW(0,op.as_ptr(),path.as_ptr(),params.as_ptr(),std::ptr::null(),1)};
 std::process::exit(if result>32{0}else{1});
}
#[cfg(not(windows))]
fn elevate(_terminal:bool)->bool{true}
fn main()->Result<(),slint::PlatformError>{
 let a:Vec<String>=std::env::args().collect();if a.iter().any(|x|x=="--version"){println!("5.1.0");return Ok(());}
 let _=elevate(a.iter().any(|x|x=="--terminal"));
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
