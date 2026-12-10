use std::{env,fs,io::{self,BufRead,Write},path::PathBuf,process::{Command,Stdio},sync::{Arc,Mutex,OnceLock,atomic::{AtomicBool,Ordering}},thread,time::{Duration,SystemTime,UNIX_EPOCH}};
use sysinfo::{System,Disks};
const APPS:[&str;6]=["reader","chrome","firefox","winrar","vlc","office"];
const ACTIONS:[&str;8]=["script_completo","instalar_softwares","atualizar_sistema","ativar_windows","ativar_office","desempenho_completo","desativar_servicos","aparencia"];
type Flag=Arc<AtomicBool>;
#[derive(Clone)]
struct Control{cancelled:Flag,stage:Arc<Mutex<Flag>>}
impl Control{
 fn new()->Self{Self{cancelled:Arc::new(AtomicBool::new(false)),stage:Arc::new(Mutex::new(Arc::new(AtomicBool::new(false))))}}
 fn cancel(&self){self.cancelled.store(true,Ordering::SeqCst);self.skip();}
 fn skip(&self){self.stage.lock().unwrap().store(true,Ordering::SeqCst);}
 fn next(&self)->Flag{let mut current=self.stage.lock().unwrap();let f=Arc::new(AtomicBool::new(self.cancelled.load(Ordering::SeqCst)));*current=f.clone();f}
 fn cancelled(&self)->bool{self.cancelled.load(Ordering::SeqCst)}
}
static LOG:OnceLock<Mutex<fs::File>>=OnceLock::new();
fn say(s:&str){println!("{s}");let _=io::stdout().flush();if let Some(log)=LOG.get(){if let Ok(mut f)=log.lock(){let _=writeln!(f,"{s}");}}}
fn start_log(){
 let folder=if cfg!(windows){env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(env::temp_dir).join("AutoTEC Plus").join("logs")}else{PathBuf::from("/var/log/autotec-plus")};
 if fs::create_dir_all(&folder).is_err(){say("Aviso: pasta de logs indisponível.");return;}
 let stamp=SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_millis();
 let path=folder.join(format!("acao-{stamp}-{}.log",std::process::id()));
 match fs::OpenOptions::new().create_new(true).write(true).open(&path){Ok(f)=>{let _=LOG.set(Mutex::new(f));say(&format!("Log: {}",path.display()));},Err(e)=>say(&format!("Aviso: {e}"))}
}
#[cfg(windows)]
fn finish_sound(){
 #[link(name="winmm")]
 extern "system" { fn PlaySoundW(sound:*const u16,module:isize,flags:u32)->i32; }
 let wav=include_bytes!("../../../audio_conclusao.wav");
 unsafe {let _=PlaySoundW(wav.as_ptr().cast(),0,0x0004);}
}
#[cfg(not(windows))]
fn finish_sound(){let _=io::stdout().write_all(b"\x07");let _=io::stdout().flush();}

fn progress(n:u8,s:&str){say(&format!("@@PROGRESS|{n}|{s}"));}
fn system_metrics()->System{let mut s=System::new();s.refresh_memory();s.refresh_cpu_all();s}
fn recommend(s:&System)->&'static str{if s.total_memory()<6*1024u64.pow(3)||s.cpus().len()<4{"economico"}else if s.total_memory()>=16*1024u64.pow(3)&&s.cpus().len()>=8{"turbo"}else{"equilibrado"}}
fn limit(p:&str)->usize{match p{"economico"=>2,"equilibrado"=>3,"turbo"=>6,"automatico"=>{let mut s=system_metrics();s.refresh_cpu_usage();if s.used_memory().saturating_mul(100)/s.total_memory().max(1)>=85||s.global_cpu_usage()>=85.0{2}else{limit(recommend(&s))}},_=>0}}
fn metrics(){let mut s=system_metrics();thread::sleep(Duration::from_millis(250));s.refresh_cpu_usage();let d=Disks::new_with_refreshed_list();let(t,f)=d.list().iter().fold((0u64,0u64),|(t,f),d|(t.saturating_add(d.total_space()),f.saturating_add(d.available_space())));say(&format!("@@METRICS|{:.0}|{}|{}|{}",s.global_cpu_usage(),s.used_memory().saturating_mul(100)/s.total_memory().max(1),if t==0{0}else{100-f.saturating_mul(100)/t},recommend(&s)));}
fn ps(code:&str)->Command{let mut c=Command::new("powershell.exe");c.args(["-NoProfile","-NonInteractive","-Command",code]);c}
fn command(mut c:Command,stop:&Flag)->bool{
 if stop.load(Ordering::SeqCst){return false;}
 c.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
 #[cfg(unix)]{use std::os::unix::process::CommandExt;c.process_group(0);}
 #[cfg(windows)]{use std::os::windows::process::CommandExt;c.creation_flags(0x08000000);}
 let mut ch=match c.spawn(){Ok(c)=>c,Err(e)=>{say(&format!("Falha: {e}"));return false;}};
 let o=ch.stdout.take().map(|r|thread::spawn(move||{for l in io::BufReader::new(r).lines().map_while(Result::ok){say(&l);}}));
 let e=ch.stderr.take().map(|r|thread::spawn(move||{for l in io::BufReader::new(r).lines().map_while(Result::ok){say(&l);}}));
 let ok=loop{match ch.try_wait(){Ok(Some(s))=>break s.success(),Err(_)=>{let _=ch.kill();let _=ch.wait();break false;},_=>{}}
 if stop.load(Ordering::SeqCst){
 #[cfg(windows)]{let _=Command::new("taskkill").args(["/PID",&ch.id().to_string(),"/T","/F"]).stdout(Stdio::null()).stderr(Stdio::null()).status();}
 #[cfg(unix)]{let _=Command::new("kill").args(["-TERM","--",&format!("-{}",ch.id())]).status();}
 let _=ch.kill();let _=ch.wait();break false;}thread::sleep(Duration::from_millis(150));};
 if let Some(t)=o{let _=t.join();}if let Some(t)=e{let _=t.join();}ok&&!stop.load(Ordering::SeqCst)
}
fn admin()->bool{if cfg!(windows){ps("if (([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){exit 0}else{exit 1}").status().map(|s|s.success()).unwrap_or(false)}else{Command::new("id").arg("-u").output().map(|o|String::from_utf8_lossy(&o.stdout).trim()=="0").unwrap_or(false)}}
fn task(a:&str,stop:&Flag)->bool{if cfg!(windows){command(ps(&format!("$env:AUTOTEC_ACTION='{}';\n{}",a,include_str!("windows.ps1"))),stop)}else{let mut c=Command::new("bash");c.args(["-c",include_str!("linux.sh"),"autotec",a]);command(c,stop)}}
fn update(stop:&Flag,gate:Option<&PathBuf>)->bool{if !cfg!(windows){return task("atualizar_sistema",stop);}let mut c=ps(include_str!("updates.ps1"));if let Some(g)=gate{c.env("AUTOTEC_UPDATE_GATE",g);}else{c.env_remove("AUTOTEC_UPDATE_GATE");}command(c,stop)}
fn temp()->Option<PathBuf>{let p=env::temp_dir().join(format!("autotec-{}-{}",std::process::id(),SystemTime::now().duration_since(UNIX_EPOCH).ok()?.as_nanos()));fs::create_dir(&p).ok()?;Some(p)}
fn install(apps:&[String],workers:usize,stop:&Flag)->bool{
 let q=Arc::new(Mutex::new(apps.to_vec().into_iter()));let m=Arc::new(Mutex::new(()));let e=Arc::new(Mutex::new(()));let ok=Arc::new(AtomicBool::new(true));
 thread::scope(|sc|{for _ in 0..workers.min(apps.len()).max(1){let(q,m,e,ok,stop)=(q.clone(),m.clone(),e.clone(),ok.clone(),stop.clone());sc.spawn(move||loop{
 if stop.load(Ordering::SeqCst){break;}let a=match q.lock().unwrap().next(){Some(a)=>a,None=>break};say(&format!("Iniciando {a}"));
 let direct=if cfg!(windows)&&["chrome","firefox"].contains(&a.as_str()){if let Some(p)=temp(){let mut d=ps(&format!("$env:AUTOTEC_ACTION='download-{a}';\n{}",include_str!("windows.ps1")));d.env("AUTOTEC_DIR",&p);let r=if command(d,&stop){let _g=if a=="chrome"{m.lock().unwrap()}else{e.lock().unwrap()};let mut c=ps(&format!("$env:AUTOTEC_ACTION='direct-{a}';\n{}",include_str!("windows.ps1")));c.env("AUTOTEC_DIR",&p);command(c,&stop)}else{false};let _=fs::remove_dir_all(p);r}else{false}}else{false};
 let r=if direct{true}else{let _m=m.lock().unwrap();let _e=e.lock().unwrap();task(&format!("install-{a}"),&stop)};
 if !r{ok.store(false,Ordering::SeqCst);say(&format!("Falha: {a}"));}else{say(&format!("Concluído: {a}"));}
 });}});ok.load(Ordering::SeqCst)&&!stop.load(Ordering::SeqCst)
}
fn full(apps:&[String],workers:usize,control:&Control)->bool{
 let first=control.next();progress(5,"1. Verificação");if !task("preflight",&first){return false;}
 if !cfg!(windows){let a=install(apps,workers,&control.next());let b=!control.cancelled()&&update(&control.next(),None);return a&&b;}
 let group=control.next();let stop=&group;
 let dir=match temp(){Some(p)=>p,None=>return false};let gate=dir.join("software-done");
 progress(15,"2–4. Licença, programas e atualizações");
 let(a,b,c)=thread::scope(|sc|{let l=sc.spawn(||task("ativar_windows",stop));let u=sc.spawn(||update(stop,Some(&gate)));let s=install(apps,workers,stop);if fs::write(&gate,b"done").is_err(){stop.store(true,Ordering::SeqCst);} (l.join().unwrap_or(false),s,u.join().unwrap_or(false))});
 let _=fs::remove_dir_all(dir);if control.cancelled(){return false;}
 progress(65,"5. Serviços");let d=task("desativar_servicos",&control.next());if control.cancelled(){return false;}progress(80,"6. Aparência");let e=task("aparencia",&control.next());if control.cancelled(){return false;}progress(95,"7. Atalhos");let f=task("atalhos",&control.next());a&&b&&c&&d&&e&&f
}
fn execute(a:&str,p:&str,apps:&[String],control:&Control)->bool{
 let stage=control.next();let stop=&stage;
 let n=limit(p);if n==0||!ACTIONS.contains(&a)||apps.iter().any(|a|!APPS.contains(&a.as_str())){say("Ação, perfil ou programa inválido.");return false;}
 if !admin(){say("Execute como administrador (Windows) ou root (Linux).");return false;}
 start_log();progress(0,"Iniciando");let ok=match a{"script_completo"=>full(apps,n,control),"instalar_softwares"=>{let r=install(apps,n,stop);if cfg!(windows)&&!stop.load(Ordering::SeqCst){let b=task("atalhos",stop);r&&b}else{r}},"atualizar_sistema"=>{let r=update(stop,None);if cfg!(windows)&&!stop.load(Ordering::SeqCst){let b=task("atualizar_apps",stop);r&&b}else{r}},"desempenho_completo"=>{let x=task("desativar_servicos",stop);let y=task("aparencia",stop);x&&y},_=>task(a,stop)};
 if ok{progress(100,"Concluído");finish_sound();}else{say("Ação não concluída integralmente.");}ok
}
fn input(s:&str)->String{print!("{s}");let _=io::stdout().flush();let mut r=String::new();let _=io::stdin().read_line(&mut r);r.trim().to_owned()}
fn main(){
 let args:Vec<String>=env::args().skip(1).collect();match args.first().map(String::as_str){Some("--version")=>{say("5.0.1");return;},Some("--metrics")=>{metrics();return;},Some("--self-test")=>{assert_eq!(limit("economico"),2);assert_eq!(limit("equilibrado"),3);assert_eq!(limit("turbo"),6);assert_eq!(limit("invalid"),0);assert!(include_str!("updates.ps1").contains("BrowseOnly=1"));let c=Control::new();let stage=c.next();c.skip();assert!(stage.load(Ordering::SeqCst));assert!(!c.next().load(Ordering::SeqCst));c.cancel();assert!(c.next().load(Ordering::SeqCst));say("OK");return;},_=>{}}
 let(a,p,mut apps)=if args.len()>=2&&args[0]!="--terminal"{(args[0].clone(),args[1].clone(),args.get(2).map(|s|s.split(',').filter(|x|!x.is_empty()).map(str::to_owned).collect::<Vec<_>>()).unwrap_or_else(||APPS.iter().map(|s|s.to_string()).collect()))}else{
 say("AutoTEC Plus v5.0.1 — Terminal");for(i,a)in ACTIONS.iter().enumerate(){say(&format!("{}. {a}",i+1));}let i=input("Ação (1–8): ").parse::<usize>().unwrap_or(0);if !(1..=8).contains(&i){return;}metrics();say("1. Econômico  2. Equilibrado  3. Turbo  4. Automático");let p=match input("Modo: ").as_str(){"1"=>"economico","2"=>"equilibrado","3"=>"turbo","4"=>"automatico",_=>return};
 let mut apps=APPS.iter().map(|s|s.to_string()).collect::<Vec<_>>();if ACTIONS[i-1]=="instalar_softwares"{say("reader,chrome,firefox,winrar,vlc,office");let v=input("IDs por vírgula (vazio = todos): ");if !v.is_empty(){apps=v.split(',').map(|s|s.trim().to_owned()).collect();}}(ACTIONS[i-1].to_owned(),p.to_owned(),apps)};
 if a=="script_completo"{apps.retain(|x|x!="vlc");}
 let control=Control::new();let ctl=control.clone();
 thread::spawn(move||{for l in io::stdin().lock().lines().map_while(Result::ok){match l.trim(){"cancel"|"cancelar"=>{ctl.cancel();break;},"skip"|"pular"=>ctl.skip(),_=>{}}}});
 if !execute(&a,&p,&apps,&control){std::process::exit(1);}
}
