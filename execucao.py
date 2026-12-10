"""
Infraestrutura comum de execução do AutoTEC Plus (modo Terminal e Interface Gráfica).

- Controle: pular a etapa atual ou cancelar a ação inteira, de qualquer lugar.
- Progresso: etapas (e subetapas) com porcentagem, detalhe, tempo decorrido e
  "última atividade", para nunca ficar sem saber se travou.
- Processos: comandos externos que podem ser interrompidos na hora e mostram a
  saída ao vivo.
- Downloads com porcentagem.
- Console dinâmico: barra de progresso fixa na última linha do terminal. Tudo o
  que sai no terminal também é espelhado, igualzinho, no console da interface.
"""

import contextlib
import io
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import queue
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Callable, List, Optional

IS_WINDOWS = platform.system() == "Windows"

# Cores ANSI (os mesmos códigos do colorama)
RESET = "\x1b[0m"
VERDE = "\x1b[32m"
VERDE_CLARO = "\x1b[92m"
AMARELO = "\x1b[33m"
VERMELHO = "\x1b[31m"
CIANO = "\x1b[36m"
AZUL = "\x1b[94m"
BRANCO = "\x1b[97m"
CINZA = "\x1b[90m"

_RE_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

# Interface gráfica ativa? (muda as dicas de teclado e como as perguntas são feitas)
MODO_GUI = False


def ativar_modo_gui() -> None:
    global MODO_GUI
    MODO_GUI = True


def largura_visivel(texto: str) -> int:
    return len(_RE_ANSI.sub("", texto))


def formatar_tempo(segundos: float) -> str:
    segundos = int(max(0, segundos))
    h, resto = divmod(segundos, 3600)
    m, s = divmod(resto, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


# ---------------------------------------------------------------------------
# Pular / cancelar
# ---------------------------------------------------------------------------

class AcaoCancelada(BaseException):
    """O usuário pediu para cancelar a ação inteira.

    Herda de BaseException (como o KeyboardInterrupt) de propósito: o código
    antigo tem muitos `except Exception` que engoliriam o cancelamento.
    """


class EtapaPulada(BaseException):
    """O usuário pediu para pular a etapa atual."""


def matar_arvore(processo: subprocess.Popen) -> None:
    """Encerra o processo e todos os filhos (choco -> msiexec, powershell -> ...)."""
    if processo is None or processo.poll() is not None:
        return
    try:
        if IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/PID", str(processo.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=15,
            )
        else:
            import signal
            # Primeiro pede para encerrar (apt/dpkg conseguem soltar as travas),
            # depois força.
            try:
                os.killpg(processo.pid, signal.SIGTERM)
                processo.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(processo.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    pass
            except (ProcessLookupError, PermissionError, OSError):
                pass
    except Exception:
        pass
    try:
        if processo.poll() is None:
            processo.kill()
        # Só segue para a próxima etapa depois que o processo saiu de verdade
        processo.wait(timeout=15)
    except Exception:
        pass


class Controle:
    """Sinais de "pular etapa" e "cancelar ação" compartilhados por toda a aplicação."""

    def __init__(self):
        self._lock = threading.RLock()
        self._cancelar = threading.Event()
        self._pular = threading.Event()
        self._processos = set()
        self._workers = threading.local()
        self.thread_acao: Optional[threading.Thread] = None
        self.ativo = False

    def iniciar(self) -> None:
        with self._lock:
            self._cancelar.clear()
            self._pular.clear()
            self.thread_acao = threading.current_thread()
            self.ativo = True

    def finalizar(self) -> None:
        with self._lock:
            self.ativo = False
            self.thread_acao = None
            self._cancelar.clear()
            self._pular.clear()
            self._processos.clear()

    @property
    def cancelado(self) -> bool:
        return self._cancelar.is_set()

    def pedir_pular(self) -> bool:
        with self._lock:
            if not self.ativo:
                return False
            self._pular.set()
        self._matar_processos()
        return True

    def pedir_cancelar(self) -> bool:
        with self._lock:
            if not self.ativo:
                return False
            self._cancelar.set()
        self._matar_processos()
        return True

    def limpar_pulo(self) -> None:
        if not getattr(self._workers, 'ativo', False):
            self._pular.clear()

    def _na_thread_da_acao(self) -> bool:
        return self.ativo and (threading.current_thread() is self.thread_acao or getattr(self._workers, 'ativo', False))

    def checar(self) -> None:
        """Interrompe aqui se o usuário pediu para pular/cancelar."""
        if not self._na_thread_da_acao():
            return
        if self._cancelar.is_set():
            raise AcaoCancelada()
        if self._pular.is_set():
            if not getattr(self._workers, 'ativo', False):
                self._pular.clear()
            raise EtapaPulada()

    def interrupcao_pendente(self) -> bool:
        return self._na_thread_da_acao() and (self._cancelar.is_set() or self._pular.is_set())

    def aguardar(self, segundos: float) -> None:
        """time.sleep() que pode ser interrompido por pular/cancelar."""
        fim = time.monotonic() + max(0.0, float(segundos))
        while True:
            self.checar()
            restante = fim - time.monotonic()
            if restante <= 0:
                return
            time.sleep(min(0.2, restante))

    def registrar_processo(self, processo) -> None:
        with self._lock:
            self._processos.add(processo)

    def remover_processo(self, processo) -> None:
        with self._lock:
            self._processos.discard(processo)

    def _matar_processos(self) -> None:
        with self._lock:
            processos = list(self._processos)
        for p in processos:
            matar_arvore(p)


controle = Controle()
aguardar = controle.aguardar


# ---------------------------------------------------------------------------
# Progresso
# ---------------------------------------------------------------------------

class _Quadro:
    __slots__ = ("nome", "indice", "total", "fracao", "detalhe", "inicio")

    def __init__(self, nome, indice, total):
        self.nome = nome
        self.indice = indice
        self.total = total
        self.fracao = None  # 0..1 dentro desta etapa (quando conhecido)
        self.detalhe = ""
        self.inicio = time.monotonic()


class Progresso:
    """Estado do progresso da ação atual. Lido pelo terminal e pela interface."""

    def __init__(self):
        self._lock = threading.RLock()
        self._pilha: List[_Quadro] = []
        self._local = threading.local()
        self.titulo = ""
        self.estado = "ocioso"  # ocioso | executando | concluido | aviso | cancelado | erro
        self.inicio = None
        self.fim = None
        self.ultima_atividade = None
        self.mensagem_final = ""

    # -- ciclo da ação --
    def iniciar_acao(self, titulo: str) -> None:
        with self._lock:
            self._pilha = []
            self.titulo = titulo
            self.estado = "executando"
            self.inicio = self.ultima_atividade = time.monotonic()
            self.fim = None
            self.mensagem_final = ""

    def finalizar_acao(self, estado: str, mensagem: str = "") -> None:
        with self._lock:
            self.estado = estado
            self.mensagem_final = mensagem
            self.fim = time.monotonic()
            self._pilha = []

    def _pilha_thread(self):
        return getattr(self._local, 'pilha', self._pilha)

    # -- etapas --
    def entrar(self, nome: str, indice: Optional[int] = None, total: Optional[int] = None) -> _Quadro:
        with self._lock:
            q = _Quadro(nome, indice, total)
            self._pilha_thread().append(q)
            self.ultima_atividade = time.monotonic()
            return q

    def sair(self, quadro: _Quadro) -> None:
        with self._lock:
            pilha = self._pilha_thread()
            if quadro in pilha:
                pos = pilha.index(quadro)
                del pilha[pos:]
                if pos > 0 and quadro.indice and quadro.total:
                    pilha[pos - 1].fracao = min(1.0, quadro.indice / quadro.total)
            self.ultima_atividade = time.monotonic()

    def atualizar(self, fracao: Optional[float] = None, detalhe: Optional[str] = None) -> None:
        """Atualiza a etapa mais interna (fracao de 0 a 1 e/ou texto de detalhe)."""
        with self._lock:
            pilha = self._pilha_thread()
            if not pilha:
                return
            q = pilha[-1]
            if fracao is not None:
                q.fracao = max(0.0, min(1.0, float(fracao)))
            if detalhe is not None:
                q.detalhe = detalhe
            self.ultima_atividade = time.monotonic()

    def atividade(self) -> None:
        with self._lock:
            self.ultima_atividade = time.monotonic()

    # -- leitura --
    def _porcentagem(self) -> Optional[float]:
        pct = 0.0
        escala = 1.0
        conhecido = False
        for i, q in enumerate(self._pilha):
            filho = self._pilha[i + 1] if i + 1 < len(self._pilha) else None
            if q.indice and q.total:
                pct += escala * (q.indice - 1) / q.total
                escala /= q.total
                conhecido = True
            if filho is None and q.fracao is not None:
                pct += escala * q.fracao
                conhecido = True
        return min(100.0, pct * 100.0) if conhecido else None

    def instantaneo(self) -> dict:
        with self._lock:
            agora = time.monotonic()
            caminho = []
            for i, q in enumerate(self._pilha):
                nome = q.nome
                if q.indice and q.total:
                    nome = f"{q.nome} ({q.indice}/{q.total})" if i else f"Etapa {q.indice}/{q.total}: {q.nome}"
                caminho.append(nome)
            topo = self._pilha[-1] if self._pilha else None
            return {
                "titulo": self.titulo,
                "estado": self.estado,
                "porcentagem": self._porcentagem() if self.estado == "executando" else (100.0 if self.estado in ("concluido", "aviso") else None),
                "caminho": caminho,
                "detalhe": topo.detalhe if topo else "",
                "tempo_total": (agora if self.fim is None else self.fim) - self.inicio if self.inicio else 0.0,
                "tempo_etapa": agora - topo.inicio if topo else 0.0,
                "sem_atividade": agora - self.ultima_atividade if self.ultima_atividade and self.estado == "executando" else 0.0,
                "mensagem_final": self.mensagem_final,
            }


progresso = Progresso()


@contextlib.contextmanager
def etapa(nome: str, indice: Optional[int] = None, total: Optional[int] = None,
          secao: bool = False, pulavel: bool = True):
    """
    Marca uma etapa da ação. Se o usuário pedir para pular, só esta etapa é
    abandonada e a ação continua na próxima.

        with etapa("Instalação de softwares", 4, 8, secao=True):
            for i, nome in enumerate(lista, 1):
                with etapa(nome, i, len(lista)):
                    ...
    """
    quadro = progresso.entrar(nome, indice, total)
    controle.limpar_pulo()
    if secao:
        prefixo = f"[{indice}/{total}] " if indice and total else ""
        imprimir_secao(f"{prefixo}{nome}")
    try:
        yield quadro
    except EtapaPulada:
        if not pulavel:
            raise
        logging.warning(f"Etapa pulada pelo usuário: {nome}")
    finally:
        progresso.sair(quadro)


def executar_paralelo(tarefas, max_workers):
    """Tarefas nomeadas, progresso agregado e cancelamento do grupo inteiro.
    Cada worker possui sua própria pilha de progresso. Nunca deixa workers órfãos.
    """
    resultados = {}
    def worker(nome, funcao):
        controle._workers.ativo = True
        progresso._local.pilha = []
        com = None
        try:
            if IS_WINDOWS:
                import pythoncom
                pythoncom.CoInitialize()
                com = pythoncom
            controle.checar()
            with etapa(nome, pulavel=False):
                return funcao()
        finally:
            if com:
                com.CoUninitialize()
            controle._workers.ativo = False
            del progresso._local.pilha
    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(tarefas) or 1))) as pool:
        pendentes = {pool.submit(worker, nome, fn): nome for nome, fn in tarefas.items()}
        try:
            while pendentes:
                feitos, _ = wait(pendentes, timeout=0.25)
                for f in feitos:
                    nome = pendentes.pop(f)
                    try:
                        resultados[nome] = f.result()
                    except (EtapaPulada, AcaoCancelada):
                        resultados[nome] = 'pulado'
                    except Exception as exc:
                        logging.error(f'{nome}: {exc}')
                        resultados[nome] = False
                progresso.atualizar(fracao=len(resultados)/max(1,len(tarefas)), detalhe='Em paralelo: ' + ', '.join(pendentes.values()))
                if controle._cancelar.is_set() or controle._pular.is_set():
                    for f in pendentes:
                        f.cancel()
            controle.checar()
        except KeyboardInterrupt:
            controle.pedir_cancelar()
            raise
    return resultados


def imprimir_secao(titulo: str, cor: str = AZUL) -> None:
    largura = 56
    texto = titulo.upper()
    if len(texto) > largura - 2:
        texto = texto[: largura - 3] + "…"
    print(f"\n{cor}╔{'═' * largura}╗{RESET}")
    print(f"{cor}║{AMARELO}{texto.center(largura)}{cor}║{RESET}")
    print(f"{cor}╚{'═' * largura}╝{RESET}")


# ---------------------------------------------------------------------------
# Processos externos
# ---------------------------------------------------------------------------

def _decodificar(dados: bytes) -> str:
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        pass
    if IS_WINDOWS:
        for cod in ("cp850", "cp1252"):
            try:
                return dados.decode(cod)
            except UnicodeDecodeError:
                continue
    return dados.decode("latin-1", errors="replace")


_RE_PCT = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s?%")


def rodar(cmd, *, capture_output: bool = False, text: bool = False, timeout: Optional[float] = None,
          check: bool = False, stdin=None, stdout=None, stderr=None, env=None, cwd=None,
          shell: bool = False, encoding=None, errors=None, input=None,
          ao_ler_linha: Optional[Callable[[str], None]] = None, mostrar_saida: bool = False,
          prefixo_saida: str = "   │ ", porcentagem_da_saida: bool = False,
          ao_aguardar: Optional[Callable[[], None]] = None,
          detalhe_fixo: Optional[str] = None) -> subprocess.CompletedProcess:
    """
    Substituto do subprocess.run que pode ser interrompido por "pular" ou
    "cancelar" (mata o processo e os filhos na hora).

    Com `mostrar_saida=True` ou `ao_ler_linha`, a saída aparece ao vivo, linha a
    linha (e conta como "atividade" no progresso). Linhas que o programa
    sobrescreve com \\r (barras de progresso de choco/winget/apt) viram o detalhe
    da etapa em vez de encher o console. Com `detalhe_fixo`, o detalhe mostra
    esse texto (e não a linha do programa), mas a porcentagem continua andando.
    """
    ao_vivo = mostrar_saida or ao_ler_linha is not None
    kwargs = {"cwd": cwd, "env": env, "shell": shell}
    if IS_WINDOWS:
        # Grupo próprio: o Ctrl+C do console não derruba o filho pela metade;
        # quem decide o que encerrar é o cancelamento (que mata a árvore toda).
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True

    if input is not None:
        kwargs["stdin"] = subprocess.PIPE
    else:
        kwargs["stdin"] = stdin if stdin is not None else subprocess.DEVNULL

    if ao_vivo:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.STDOUT
    else:
        if capture_output:
            kwargs["stdout"] = subprocess.PIPE
            kwargs["stderr"] = subprocess.PIPE
        else:
            kwargs["stdout"] = stdout
            kwargs["stderr"] = stderr
        if text or encoding or errors:
            kwargs["text"] = True
            kwargs["encoding"] = encoding
            kwargs["errors"] = errors or "replace"

    controle.checar()
    processo = subprocess.Popen(cmd, **kwargs)
    controle.registrar_processo(processo)
    inicio = time.monotonic()
    try:
        if controle.interrupcao_pendente():
            matar_arvore(processo)
            controle.checar()
        if ao_vivo:
            saida = _acompanhar_ao_vivo(processo, inicio, timeout, ao_ler_linha, mostrar_saida,
                                        prefixo_saida, porcentagem_da_saida, ao_aguardar, detalhe_fixo)
            if text or encoding or capture_output:
                out = saida
            else:
                out = saida.encode("utf-8", errors="replace")
            resultado = subprocess.CompletedProcess(cmd, processo.returncode, out, "" if (text or encoding) else b"")
        else:
            entrada = input
            while True:
                try:
                    out, err = processo.communicate(input=entrada, timeout=0.25)
                    break
                except subprocess.TimeoutExpired:
                    entrada = None
                    if controle.interrupcao_pendente():
                        matar_arvore(processo)
                        processo.communicate()
                        controle.checar()
                    if timeout is not None and time.monotonic() - inicio > timeout:
                        matar_arvore(processo)
                        processo.communicate()
                        raise subprocess.TimeoutExpired(cmd, timeout)
            resultado = subprocess.CompletedProcess(cmd, processo.returncode, out, err)
    except KeyboardInterrupt:
        matar_arvore(processo)
        raise
    finally:
        controle.remover_processo(processo)

    # Interrompido por pular/cancelar enquanto rodava: avisa quem chamou
    controle.checar()
    if check and resultado.returncode != 0:
        raise subprocess.CalledProcessError(resultado.returncode, cmd, resultado.stdout, resultado.stderr)
    return resultado


def _acompanhar_ao_vivo(processo, inicio, timeout, ao_ler_linha, mostrar_saida, prefixo, usar_pct,
                        ao_aguardar=None, detalhe_fixo=None) -> str:
    fila: "queue.Queue" = queue.Queue()

    def leitor():
        buffer = b""
        try:
            while True:
                bloco = processo.stdout.read1(4096) if hasattr(processo.stdout, "read1") else processo.stdout.read(1)
                if not bloco:
                    break
                buffer += bloco
                while True:
                    m = re.search(rb"\r\n|\n|\r", buffer)
                    if not m:
                        break
                    trecho, sep = buffer[: m.start()], m.group(0)
                    buffer = buffer[m.end():]
                    fila.put((trecho, sep == b"\r"))
        finally:
            if buffer:
                fila.put((buffer, False))
            fila.put(None)

    t = threading.Thread(target=leitor, daemon=True)
    t.start()

    linhas = []
    terminou = False
    while not terminou:
        try:
            item = fila.get(timeout=0.2)
        except queue.Empty:
            item = "vazio"
        if item is None:
            terminou = True
        elif item != "vazio":
            bruto, transitoria = item
            linha = _RE_ANSI.sub("", _decodificar(bruto)).rstrip()
            if linha.strip():
                progresso.atividade()
                if transitoria or detalhe_fixo:
                    # Barra de progresso do próprio programa: vira o detalhe da etapa
                    detalhe = detalhe_fixo or linha.strip()[-90:]
                    fr = None
                    if usar_pct:
                        m = _RE_PCT.search(linha)
                        if m:
                            try:
                                fr = float(m.group(1).replace(",", ".")) / 100.0
                            except ValueError:
                                fr = None
                    progresso.atualizar(fracao=fr, detalhe=detalhe)
                if not transitoria:
                    linhas.append(linha)
                    if mostrar_saida:
                        print(f"{CINZA}{prefixo}{linha}{RESET}")
                    if ao_ler_linha:
                        ao_ler_linha(linha)
        if ao_aguardar is not None:
            try:
                ao_aguardar()
            except Exception:
                pass
        if controle.interrupcao_pendente():
            matar_arvore(processo)
            controle.checar()
        if timeout is not None and time.monotonic() - inicio > timeout:
            matar_arvore(processo)
            raise subprocess.TimeoutExpired(processo.args, timeout)
    processo.wait()
    t.join(timeout=2)
    return "\n".join(linhas)


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

def baixar_arquivo(url: str, destino: str, descricao: str = "arquivo") -> bool:
    """Baixa `url` em `destino` mostrando a porcentagem. Pode ser pulado/cancelado."""
    try:
        import requests
    except ImportError:
        requests = None

    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)
    temporario = destino + ".parcial"
    baixado = 0
    total = 0
    ultimo_aviso = 0.0
    try:
        logging.info(f"Baixando {descricao}...")
        if requests is not None:
            resposta = requests.get(url, stream=True, timeout=(15, 60), allow_redirects=True,
                                    headers={"User-Agent": "Mozilla/5.0 AutoTEC-Plus"})
            if resposta.status_code != 200:
                logging.error(f"Falha ao baixar {descricao}: HTTP {resposta.status_code}")
                return False
            total = int(resposta.headers.get("Content-Length") or 0)
            blocos = resposta.iter_content(chunk_size=256 * 1024)
        else:
            import urllib.request
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 AutoTEC-Plus"})
            resposta = urllib.request.urlopen(req, timeout=60)
            total = int(resposta.headers.get("Content-Length") or 0)
            blocos = iter(lambda: resposta.read(256 * 1024), b"")

        with open(temporario, "wb") as arq:
            for bloco in blocos:
                controle.checar()
                if not bloco:
                    continue
                arq.write(bloco)
                baixado += len(bloco)
                agora = time.monotonic()
                if agora - ultimo_aviso > 0.25:
                    ultimo_aviso = agora
                    mb = baixado / (1024 * 1024)
                    if total:
                        progresso.atualizar(fracao=baixado / total,
                                            detalhe=f"Baixando {descricao}: {mb:.1f} de {total / (1024 * 1024):.1f} MB ({baixado * 100 // total}%)")
                    else:
                        progresso.atualizar(detalhe=f"Baixando {descricao}: {mb:.1f} MB")
        if os.path.exists(destino):
            os.remove(destino)
        os.replace(temporario, destino)
        logging.info(f"Download concluído: {descricao} ({baixado / (1024 * 1024):.1f} MB)")
        return True
    except (AcaoCancelada, EtapaPulada):
        raise
    except Exception as e:
        logging.error(f"Erro ao baixar {descricao}: {e}")
        return False
    finally:
        if os.path.exists(temporario):
            try:
                os.remove(temporario)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Console dinâmico (barra fixa na última linha + espelho para a interface)
# ---------------------------------------------------------------------------

class ConsoleDinamico:
    """Coordena o que é escrito no terminal para manter a linha de status sempre por último."""

    def __init__(self):
        self.lock = threading.RLock()
        self.espelhos: List[Callable[[str], None]] = []
        self.status = ""
        self.status_desenhado = ""
        self.status_visivel = False
        self.inicio_de_linha = True
        self.destino_status = None

    def adicionar_espelho(self, funcao: Callable[[str], None]) -> None:
        with self.lock:
            if funcao not in self.espelhos:
                self.espelhos.append(funcao)

    def remover_espelho(self, funcao) -> None:
        with self.lock:
            if funcao in self.espelhos:
                self.espelhos.remove(funcao)

    def _emitir(self, destino, texto: str) -> None:
        try:
            destino.write(texto)
            destino.flush()
        except Exception:
            pass
        for espelho in list(self.espelhos):
            try:
                espelho(texto)
            except Exception:
                pass

    def escrever(self, destino, texto: str) -> None:
        if not texto:
            return
        if "\x1b[" in texto and not texto.endswith(RESET):
            texto += RESET  # igual ao autoreset do colorama: a cor não "vaza" para a próxima linha
        with self.lock:
            if self.status_visivel:
                self._apagar_status()
            self._emitir(destino, texto)
            self.inicio_de_linha = texto.endswith("\n") or texto.endswith("\r")
            if self.inicio_de_linha and self.status:
                self._desenhar_status()

    def definir_status(self, texto: Optional[str]) -> None:
        with self.lock:
            texto = texto or ""
            if texto == self.status and (self.status_visivel or not texto):
                return
            if self.status_visivel and texto:
                # Reescreve por cima (sem apagar antes): não pisca no console
                sobra = largura_visivel(self.status_desenhado) - largura_visivel(texto)
                self.status = texto
                self.status_desenhado = texto
                self._emitir(self.destino_status, "\r" + texto + (" " * sobra + "\b" * sobra if sobra > 0 else ""))
                return
            if self.status_visivel:
                self._apagar_status()
            self.status = texto
            if texto and self.inicio_de_linha:
                self._desenhar_status()

    def _apagar_status(self) -> None:
        largura = largura_visivel(self.status_desenhado)
        self._emitir(self.destino_status, "\r" + " " * largura + "\r")
        self.status_visivel = False

    def _desenhar_status(self) -> None:
        self.status_desenhado = self.status
        self._emitir(self.destino_status, "\r" + self.status)
        self.status_visivel = True


class _SaidaConsole(io.TextIOBase):
    """Substitui sys.stdout / sys.stderr, passando tudo pelo ConsoleDinamico."""

    def __init__(self, console: ConsoleDinamico, destino):
        self._console = console
        self._destino = destino

    def write(self, texto):
        if not isinstance(texto, str):
            texto = str(texto)
        self._console.escrever(self._destino, texto)
        return len(texto)

    def flush(self):
        try:
            self._destino.flush()
        except Exception:
            pass

    def isatty(self):
        try:
            return self._destino.isatty()
        except Exception:
            return False

    @property
    def encoding(self):
        return getattr(self._destino, "encoding", "utf-8")

    def writable(self):
        return True


console = ConsoleDinamico()
_console_instalado = False


def instalar_console() -> None:
    """Coloca o ConsoleDinamico na frente do stdout/stderr (uma única vez)."""
    global _console_instalado
    if _console_instalado:
        return
    _console_instalado = True
    # As cores ANSI são tratadas só no console de verdade (no Windows o colorama
    # liga o modo de cores do console ou converte). Se o colorama ficasse por
    # cima do console dinâmico, ele apagaria as cores antes de chegarem ao
    # espelho da interface gráfica.
    try:
        import colorama
        if hasattr(colorama, "just_fix_windows_console"):
            colorama.just_fix_windows_console()
        elif IS_WINDOWS:
            colorama.init(autoreset=False)
    except Exception:
        pass
    destino_out = sys.stdout if sys.stdout is not None else open(os.devnull, "w")
    destino_err = sys.stderr if sys.stderr is not None else destino_out
    console.destino_status = destino_out
    sys.stdout = _SaidaConsole(console, destino_out)
    sys.stderr = _SaidaConsole(console, destino_err)


# No console do Windows (fonte Consolas) os caracteres braille viram quadradinhos
_GIRO = "|/-\\" if IS_WINDOWS else "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


def formatar_status(snap: dict, quadro: int = 0, com_dicas: bool = True) -> str:
    """Linha de status do terminal: barra verde + etapa + tempo (+ teclas)."""
    try:
        largura_total = shutil.get_terminal_size((120, 30)).columns - 1
    except Exception:
        largura_total = 119
    largura_total = max(60, min(largura_total, 200))

    pct = snap.get("porcentagem")
    tamanho_barra = 22
    if pct is None:
        pos = quadro % tamanho_barra
        barra = "░" * pos + "███" + "░" * max(0, tamanho_barra - pos - 3)
        barra = barra[:tamanho_barra]
        pct_txt = " ...%"
    else:
        cheio = int(round(tamanho_barra * pct / 100.0))
        barra = "█" * cheio + "░" * (tamanho_barra - cheio)
        pct_txt = f"{pct:4.0f}%"

    giro = _GIRO[quadro % len(_GIRO)]
    tempo = formatar_tempo(snap.get("tempo_total", 0))
    caminho = " › ".join(snap.get("caminho") or [snap.get("titulo", "")])
    detalhe = snap.get("detalhe") or ""
    if detalhe:
        caminho = f"{caminho} › {detalhe}"
    sem_atividade = snap.get("sem_atividade", 0)
    aviso = f" (sem saída há {formatar_tempo(sem_atividade)})" if sem_atividade >= 30 else ""
    dicas = "  [P] pular  [ESC] cancelar" if com_dicas else ""

    esquerda = f"{giro} {pct_txt} [{barra}] "
    # Do mais completo para o mais enxuto, até caber na largura do terminal
    for aviso_usado, dicas_usadas in ((aviso, dicas), (aviso, ""), ("", "")):
        direita = f" │ {tempo}{aviso_usado}{dicas_usadas}"
        espaco = largura_total - len(esquerda) - len(direita)
        if espaco >= 14:
            break
    if len(caminho) > espaco:
        caminho = ("…" + caminho[-(espaco - 1):]) if espaco > 1 else ""
    else:
        caminho = caminho.ljust(espaco)

    cor_tempo = AMARELO if aviso_usado else CINZA
    return (f"{VERDE}{giro} {pct_txt} [{barra}]{RESET} {BRANCO}{caminho}{RESET}"
            f"{cor_tempo} │ {tempo}{aviso_usado}{RESET}{CINZA}{dicas_usadas}{RESET}")


class _Relogio:
    """Atualiza a linha de status várias vezes por segundo enquanto há ação rodando."""

    def __init__(self):
        self._thread = None
        self._parar = threading.Event()

    def iniciar(self):
        self.parar()
        self._parar.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def parar(self):
        self._parar.set()
        if self._thread and self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)
        self._thread = None

    def _loop(self):
        quadro = 0
        while not self._parar.wait(0.25):
            snap = progresso.instantaneo()
            if snap["estado"] != "executando":
                continue
            console.definir_status(formatar_status(snap, quadro, com_dicas=not MODO_GUI))
            quadro += 1


relogio = _Relogio()


# ---------------------------------------------------------------------------
# Teclado no modo Terminal: P = pular etapa, ESC = cancelar ação
# ---------------------------------------------------------------------------

class TecladoAcao:
    def __init__(self):
        self._thread = None
        self._ativo = threading.Event()
        self._pausado = threading.Event()
        self._termios_antigo = None

    def disponivel(self) -> bool:
        try:
            return sys.__stdin__ is not None and sys.__stdin__.isatty()
        except Exception:
            return False

    def iniciar(self) -> None:
        if not self.disponivel():
            return
        self._ativo.set()
        self._pausado.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._ativo.clear()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1)
        self._thread = None
        self._restaurar_terminal()

    def pausar(self) -> None:
        self._pausado.set()
        time.sleep(0.15)
        self._restaurar_terminal()

    def retomar(self) -> None:
        self._pausado.clear()

    def _tecla(self, tecla: str) -> None:
        if tecla.lower() == "p":
            if controle.pedir_pular():
                print(f"{AMARELO}» Pulando a etapa atual...{RESET}")
        elif tecla == "\x1b":
            if controle.pedir_cancelar():
                print(f"{AMARELO}■ Cancelando a ação...{RESET}")

    def _loop(self) -> None:
        if IS_WINDOWS:
            import msvcrt
            while self._ativo.is_set():
                if self._pausado.is_set():
                    time.sleep(0.1)
                    continue
                try:
                    if msvcrt.kbhit():
                        ch = msvcrt.getwch()
                        if ch in ("\x00", "\xe0"):
                            msvcrt.getwch()  # tecla especial (setas, F1...): ignora
                            continue
                        self._tecla(ch)
                except Exception:
                    pass
                time.sleep(0.05)
        else:
            import select
            import termios
            import tty
            fd = sys.__stdin__.fileno()
            while self._ativo.is_set():
                if self._pausado.is_set():
                    time.sleep(0.1)
                    continue
                try:
                    if self._termios_antigo is None:
                        self._termios_antigo = termios.tcgetattr(fd)
                        tty.setcbreak(fd)
                    pronto, _, _ = select.select([fd], [], [], 0.1)
                    if pronto:
                        ch = os.read(fd, 1).decode(errors="ignore")
                        if ch == "\x1b":
                            # Setas mandam "\x1b[A": só é ESC se vier sozinho
                            mais, _, _ = select.select([fd], [], [], 0.05)
                            if mais:
                                os.read(fd, 8)
                                continue
                        self._tecla(ch)
                except Exception:
                    time.sleep(0.1)
            self._restaurar_terminal()

    def _restaurar_terminal(self) -> None:
        if IS_WINDOWS or self._termios_antigo is None:
            return
        try:
            import termios
            termios.tcsetattr(sys.__stdin__.fileno(), termios.TCSADRAIN, self._termios_antigo)
        except Exception:
            pass
        self._termios_antigo = None


teclado = TecladoAcao()


# ---------------------------------------------------------------------------
# Perguntas ao usuário (terminal ou janela da interface)
# ---------------------------------------------------------------------------

_manipulador_perguntas: Optional[Callable[[str, bool], bool]] = None


def registrar_manipulador_perguntas(funcao: Optional[Callable[[str, bool], bool]]) -> None:
    """A interface gráfica registra aqui uma função que mostra um diálogo Sim/Não."""
    global _manipulador_perguntas
    _manipulador_perguntas = funcao


def perguntar_sim_nao(pergunta: str, padrao: bool = False) -> bool:
    if _manipulador_perguntas is not None:
        return bool(_manipulador_perguntas(pergunta, padrao))
    teclado.pausar()
    console.definir_status(None)
    try:
        sufixo = "(S/n)" if padrao else "(s/N)"
        resposta = input(f"{CIANO}{pergunta} {sufixo}: {RESET}").strip().lower()
    except (EOFError, RuntimeError):
        resposta = ""
    finally:
        teclado.retomar()
    if not resposta:
        return padrao
    return resposta.startswith("s") or resposta.startswith("y")


# ---------------------------------------------------------------------------
# Executor comum das ações (menu do terminal e botões da interface)
# ---------------------------------------------------------------------------

_trava_acao = threading.Lock()


def acao_em_andamento() -> bool:
    return controle.ativo


def executar_acao(titulo: str, funcao: Callable, *args, **kwargs) -> str:
    """
    Roda uma ação com progresso, pular/cancelar e tratamento de erro.
    Retorna "concluido", "aviso" (terminou, mas algo falhou), "cancelado" ou "erro".
    """
    if not _trava_acao.acquire(blocking=False):
        logging.warning("Já existe uma ação em andamento. Aguarde ou cancele antes de iniciar outra.")
        return "erro"

    estado = "concluido"
    mensagem = ""
    controle.iniciar()
    progresso.iniciar_acao(titulo)
    usar_teclado = not MODO_GUI
    if usar_teclado:
        teclado.iniciar()
        if teclado.disponivel():
            print(f"{CINZA}Dica: [P] pula a etapa atual • [ESC] ou Ctrl+C cancela a ação e volta ao menu.{RESET}")
    relogio.iniciar()
    try:
        retorno = funcao(*args, **kwargs)
        if retorno is False or (isinstance(retorno, dict) and "falhou" in retorno.values()):
            estado = "aviso"
            mensagem = "Terminou com falhas em alguma etapa (veja as mensagens acima)."
    except EtapaPulada:
        logging.warning("Etapa pulada pelo usuário.")
    except (AcaoCancelada, KeyboardInterrupt):
        controle.pedir_cancelar()
        estado = "cancelado"
        mensagem = "Ação cancelada pelo usuário."
    except Exception as exc:
        estado = "erro"
        mensagem = f"{type(exc).__name__}: {exc}"
        try:
            from utils import registrar_erro_em_arquivo
            caminho = registrar_erro_em_arquivo(exc, titulo)
            if caminho:
                mensagem += f" (detalhes em {caminho})"
        except Exception:
            pass
    finally:
        tempo = progresso.instantaneo().get("tempo_total", 0)
        relogio.parar()
        if usar_teclado:
            teclado.parar()
        controle.finalizar()
        progresso.finalizar_acao(estado, mensagem)
        console.definir_status(None)
        _trava_acao.release()

    if estado == "concluido":
        print(f"{VERDE}✓ {titulo} finalizado em {formatar_tempo(tempo)}.{RESET}")
    elif estado == "aviso":
        print(f"{AMARELO}⚠ {titulo} finalizado em {formatar_tempo(tempo)}, mas com falhas: veja as mensagens acima.{RESET}")
    elif estado == "cancelado":
        print(f"{AMARELO}■ {titulo}: {mensagem}{RESET}")
    else:
        print(f"{VERMELHO}✗ {titulo} falhou: {mensagem}{RESET}")
    return estado
