#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
unifi_auto_adopt.py
===================

Ferramenta CLI para adoção em lote de Access Points Ubiquiti UniFi via SSH.

Fluxo de execução:
    1. Recebe a sub-rede (CIDR) e a URL de inform da controladora
       (via argumentos ou prompt interativo).
    2. Faz um "port scan" rápido e paralelo na porta TCP/22 de todos os
       hosts da sub-rede, descartando os IPs que não respondem.
    3. Para cada IP com a porta 22 aberta, conecta via SSH (paramiko) e
       executa `mca-cli-op set-inform <URL>` (com fallback para
       `set-inform <URL>`).
    4. Exibe o progresso em tempo real e grava um relatório .txt com o
       status detalhado de cada IP.

Autor: Leonardo Vieira de Albuquerque - SIXCORE Treinamentos
"""

import argparse
import concurrent.futures
import ipaddress
import socket
import sys
import threading
from datetime import datetime
from typing import Dict, List, Optional, Tuple

try:
    import paramiko
except ImportError as _exc:  # pragma: no cover - mensagem amigável
    sys.stderr.write(
        "Erro: não foi possível carregar a biblioteca 'paramiko'.\n"
        f"Detalhe: {_exc}\n"
        "Instale com: pip install -r requirements.txt\n"
    )
    sys.exit(1)

__author__ = "Leonardo Vieira de Albuquerque - SIXCORE Treinamentos"
__version__ = "1.0.0"

# ---------------------------------------------------------------------------
# Constantes de status (usadas no terminal e no relatório .txt)
# ---------------------------------------------------------------------------
STATUS_OK = "[SUCESSO]"
STATUS_AUTH = "[FALHA DE AUTENTICAÇÃO / NÃO-UNIFI]"
STATUS_CLOSED = "[INACESSÍVEL / PORTA 22 FECHADA]"

# Limite de segurança: acima disso pede confirmação (ex.: /16 = 65.534 hosts)
MAX_HOSTS_SEM_CONFIRMACAO = 4096

# Lock para que as threads não "embaralhem" as linhas impressas no terminal
_print_lock = threading.Lock()


def log(msg: str) -> None:
    """Imprime no terminal de forma thread-safe e sem buffer."""
    with _print_lock:
        print(msg, flush=True)


# ---------------------------------------------------------------------------
# Etapa 1: Port scan rápido na porta 22
# ---------------------------------------------------------------------------
def porta_aberta(ip: str, porta: int = 22, timeout: float = 1.0) -> bool:
    """
    Tenta abrir uma conexão TCP em ip:porta.
    Retorna True se o handshake TCP for concluído dentro do timeout.
    """
    try:
        with socket.create_connection((ip, porta), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


def varrer_rede(hosts: List[str], timeout: float, workers: int,
                porta: int = 22) -> List[str]:
    """
    Varre todos os hosts em paralelo (ThreadPoolExecutor) e devolve,
    em ordem numérica, a lista de IPs com a porta SSH aberta.
    """
    abertos: List[str] = []
    total = len(hosts)
    concluidos = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futuros = {pool.submit(porta_aberta, ip, porta, timeout): ip for ip in hosts}
        for fut in concurrent.futures.as_completed(futuros):
            ip = futuros[fut]
            concluidos += 1
            if fut.result():
                abertos.append(ip)
                log(f"  [+] {ip:<15} porta {porta} ABERTA")
            # Barra de progresso simples na mesma linha
            with _print_lock:
                sys.stdout.write(f"\r  Varredura: {concluidos}/{total} hosts testados")
                sys.stdout.flush()

    with _print_lock:
        sys.stdout.write("\n")
    abertos.sort(key=lambda x: ipaddress.ip_address(x))
    return abertos


# ---------------------------------------------------------------------------
# Etapa 2: SSH + set-inform
# ---------------------------------------------------------------------------
def _executar(cliente: "paramiko.SSHClient", comando: str, timeout: float) -> Tuple[int, str]:
    """
    Executa um comando remoto e retorna (exit_status, saída combinada stdout+stderr).
    """
    _stdin, stdout, stderr = cliente.exec_command(comando, timeout=timeout)
    saida = stdout.read().decode("utf-8", errors="replace")
    erro = stderr.read().decode("utf-8", errors="replace")
    status = stdout.channel.recv_exit_status()
    return status, (saida + erro).strip()


def _comando_inexistente(status: int, saida: str) -> bool:
    """Detecta se o shell remoto informou que o comando não existe."""
    texto = saida.lower()
    return status == 127 or "not found" in texto or "no such file" in texto


def adotar_ap(ip: str, inform_url: str, usuario: str, senha: str,
              timeout: float, porta: int = 22) -> Tuple[str, str]:
    """
    Conecta via SSH no IP e executa o set-inform.

    Retorna uma tupla (status, detalhe), onde status é uma das constantes
    STATUS_OK ou STATUS_AUTH.
    """
    cliente = paramiko.SSHClient()
    # Ignora verificação de host key (APs de fábrica geram chaves novas)
    cliente.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        cliente.connect(
            hostname=ip,
            port=porta,
            username=usuario,
            password=senha,
            timeout=timeout,
            banner_timeout=timeout,
            auth_timeout=timeout,
            look_for_keys=False,   # usa somente usuário/senha informados
            allow_agent=False,
        )
    except paramiko.AuthenticationException:
        return STATUS_AUTH, "Credenciais recusadas pelo dispositivo."
    except paramiko.SSHException as exc:
        return STATUS_AUTH, f"Erro de protocolo SSH: {exc}"
    except (socket.timeout, OSError) as exc:
        return STATUS_AUTH, f"Falha de conexão SSH: {exc}"

    try:
        # 1ª tentativa: comando padrão dos dispositivos UniFi
        comando = f"mca-cli-op set-inform {inform_url}"
        status, saida = _executar(cliente, comando, timeout)

        # 2ª tentativa (fallback): alias 'set-inform'
        if _comando_inexistente(status, saida):
            comando = f"set-inform {inform_url}"
            status, saida = _executar(cliente, comando, timeout)

        if _comando_inexistente(status, saida):
            return STATUS_AUTH, ("Login OK, mas os comandos 'mca-cli-op' / 'set-inform' "
                                 "não existem (dispositivo não-UniFi?). "
                                 f"Saída: {saida or '(vazia)'}")

        if status != 0:
            return STATUS_AUTH, (f"Comando '{comando}' retornou código {status}. "
                                 f"Saída: {saida or '(vazia)'}")

        return STATUS_OK, f"Comando: {comando} | Retorno: {saida or '(sem saída)'}"

    except (paramiko.SSHException, socket.timeout, OSError) as exc:
        return STATUS_AUTH, f"Erro ao executar o comando: {exc}"
    finally:
        # Fecha a conexão de forma limpa em qualquer cenário
        cliente.close()


# ---------------------------------------------------------------------------
# Relatório .txt
# ---------------------------------------------------------------------------
def gravar_relatorio(arquivo: str, rede: str, inform_url: str, usuario: str,
                     inicio: datetime, fim: datetime,
                     resultados: Dict[str, Tuple[str, str]]) -> None:
    """Grava o relatório estruturado com todos os IPs testados."""
    contagem = {STATUS_OK: 0, STATUS_AUTH: 0, STATUS_CLOSED: 0}
    for status, _ in resultados.values():
        contagem[status] += 1

    linhas = [
        "=" * 78,
        " RELATÓRIO DE ADOÇÃO EM LOTE - UNIFI AUTO ADOPT",
        f" Autor da ferramenta: {__author__}",
        "=" * 78,
        f" Início da execução : {inicio:%d/%m/%Y %H:%M:%S}",
        f" Fim da execução    : {fim:%d/%m/%Y %H:%M:%S}",
        f" Duração            : {(fim - inicio).total_seconds():.1f}s",
        f" Rede varrida       : {rede}",
        f" Inform URL         : {inform_url}",
        f" Usuário SSH        : {usuario}",
        "-" * 78,
        " RESUMO",
        f"   {STATUS_OK:<38} {contagem[STATUS_OK]}",
        f"   {STATUS_AUTH:<38} {contagem[STATUS_AUTH]}",
        f"   {STATUS_CLOSED:<38} {contagem[STATUS_CLOSED]}",
        f"   {'TOTAL DE IPs TESTADOS':<38} {len(resultados)}",
        "=" * 78,
        "",
    ]

    # Seções agrupadas por status, na ordem de importância
    for titulo in (STATUS_OK, STATUS_AUTH, STATUS_CLOSED):
        ips = sorted((ip for ip, (st, _) in resultados.items() if st == titulo),
                     key=lambda x: ipaddress.ip_address(x))
        linhas.append(f"{titulo} ({len(ips)})")
        linhas.append("-" * 78)
        if not ips:
            linhas.append("  (nenhum)")
        for ip in ips:
            detalhe = resultados[ip][1]
            linhas.append(f"  {ip:<15} {detalhe}" if detalhe else f"  {ip}")
        linhas.append("")

    with open(arquivo, "w", encoding="utf-8") as fp:
        fp.write("\n".join(linhas))


# ---------------------------------------------------------------------------
# Entrada de dados (argumentos / prompt interativo)
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="unifi_auto_adopt.py",
        description="Adoção em lote de Access Points UniFi via SSH (set-inform).",
        epilog=f"Autor: {__author__}",
    )
    parser.add_argument("--network", help="Sub-rede em CIDR (ex: 192.168.1.0/24)")
    parser.add_argument("--inform-url",
                        help="URL de inform (ex: http://unifi.seudominio.com:8080/inform)")
    parser.add_argument("--user", default="ubnt", help="Usuário SSH (padrão: ubnt)")
    parser.add_argument("--password", default=None,
                        help="Senha SSH (padrão: ubnt)")
    parser.add_argument("--output", default="resultado_adocao.txt",
                        help="Arquivo de log (padrão: resultado_adocao.txt)")
    parser.add_argument("--scan-timeout", type=float, default=1.0,
                        help="Timeout do teste da porta SSH, em segundos (padrão: 1.0)")
    parser.add_argument("--port", type=int, default=22,
                        help="Porta TCP do SSH (padrão: 22)")
    parser.add_argument("--ssh-timeout", type=float, default=10.0,
                        help="Timeout da conexão/comando SSH, em segundos (padrão: 10)")
    parser.add_argument("--scan-workers", type=int, default=256,
                        help="Threads paralelas no port scan (padrão: 256)")
    parser.add_argument("--ssh-workers", type=int, default=10,
                        help="Conexões SSH simultâneas (padrão: 10)")
    parser.add_argument("-y", "--yes", action="store_true",
                        help="Não pedir confirmação para redes grandes")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args()


def solicitar_rede(valor: Optional[str]) -> ipaddress.IPv4Network:
    """Valida a rede informada; se ausente ou inválida, pergunta ao usuário."""
    while True:
        if not valor:
            valor = input("Sub-rede (CIDR, ex: 192.168.1.0/24): ").strip()
        try:
            rede = ipaddress.ip_network(valor, strict=False)
            if rede.version != 4:
                raise ValueError("somente IPv4 é suportado")
            return rede
        except ValueError as exc:
            log(f"  Rede inválida ({exc}). Tente novamente.")
            valor = None


def solicitar_inform(valor: Optional[str]) -> str:
    """Valida a inform URL; se ausente ou inválida, pergunta ao usuário."""
    while True:
        if not valor:
            valor = input("Inform URL (ex: http://203.0.113.10:8080/inform): ").strip()
        if valor.startswith(("http://", "https://")) and " " not in valor:
            if not valor.rstrip("/").endswith("/inform"):
                log("  Aviso: a URL normalmente termina em '/inform'.")
            return valor
        log("  URL inválida: deve começar com http:// ou https:// e não conter espaços.")
        valor = None


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def main() -> int:
    args = parse_args()

    log("=" * 60)
    log(" UniFi Auto Adopt - adoção em lote via SSH")
    log(f" {__author__}")
    log("=" * 60)

    rede = solicitar_rede(args.network)
    inform_url = solicitar_inform(args.inform_url)
    senha = args.password if args.password is not None else "ubnt"

    # Em /31 e /32 hosts() se comporta de forma especial; garantimos ao menos 1 IP
    hosts = [str(ip) for ip in rede.hosts()] or [str(rede.network_address)]

    if len(hosts) > MAX_HOSTS_SEM_CONFIRMACAO and not args.yes:
        resp = input(f"A rede {rede} possui {len(hosts)} hosts. Continuar? [s/N]: ")
        if resp.strip().lower() not in ("s", "sim", "y", "yes"):
            log("Operação cancelada.")
            return 1

    inicio = datetime.now()
    resultados: Dict[str, Tuple[str, str]] = {}

    # ---- Etapa 1: port scan --------------------------------------------
    log(f"\n[1/2] Varrendo {len(hosts)} hosts de {rede} na porta TCP/{args.port} "
        f"(timeout {args.scan_timeout}s, {args.scan_workers} threads)...")
    abertos = varrer_rede(hosts, args.scan_timeout, args.scan_workers, args.port)
    log(f"  -> {len(abertos)} host(s) com SSH ativo.")

    abertos_set = set(abertos)
    for ip in hosts:
        if ip not in abertos_set:
            resultados[ip] = (STATUS_CLOSED, "")

    # ---- Etapa 2: SSH + set-inform -------------------------------------
    if abertos:
        log(f"\n[2/2] Executando set-inform em {len(abertos)} host(s) "
            f"(usuário '{args.user}', {args.ssh_workers} conexões simultâneas)...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.ssh_workers) as pool:
            futuros = {
                pool.submit(adotar_ap, ip, inform_url, args.user, senha,
                            args.ssh_timeout, args.port): ip
                for ip in abertos
            }
            for fut in concurrent.futures.as_completed(futuros):
                ip = futuros[fut]
                try:
                    status, detalhe = fut.result()
                except Exception as exc:  # proteção contra erros inesperados
                    status, detalhe = STATUS_AUTH, f"Erro inesperado: {exc}"
                resultados[ip] = (status, detalhe)
                log(f"  {status} {ip} - {detalhe}")
    else:
        log(f"\n[2/2] Nenhum host com porta {args.port} aberta. Etapa SSH ignorada.")

    fim = datetime.now()

    # ---- Relatório -------------------------------------------------------
    try:
        gravar_relatorio(args.output, str(rede), inform_url, args.user,
                         inicio, fim, resultados)
    except OSError as exc:
        log(f"\nErro ao gravar o relatório '{args.output}': {exc}")
        return 1

    sucesso = sum(1 for st, _ in resultados.values() if st == STATUS_OK)
    falha = sum(1 for st, _ in resultados.values() if st == STATUS_AUTH)
    log("\n" + "=" * 60)
    log(f" Concluído em {(fim - inicio).total_seconds():.1f}s")
    log(f" {STATUS_OK}: {sucesso} | {STATUS_AUTH}: {falha} | "
        f"{STATUS_CLOSED}: {len(hosts) - len(abertos)}")
    log(f" Relatório salvo em: {args.output}")
    log("=" * 60)
    return 0


def _pausar_se_duplo_clique() -> None:
    """
    No executável (.exe) aberto por duplo clique, a janela do console fecharia
    imediatamente ao final. Se o programa está "congelado" (PyInstaller) e foi
    iniciado sem argumentos, aguarda um Enter antes de sair.
    """
    if getattr(sys, "frozen", False) and len(sys.argv) == 1:
        try:
            input("\nPressione Enter para sair...")
        except (EOFError, KeyboardInterrupt):
            pass


if __name__ == "__main__":
    # Evita erro de encoding ao imprimir acentos em consoles Windows antigos
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(errors="replace")
        except AttributeError:
            pass

    codigo = 0
    try:
        codigo = main()
    except KeyboardInterrupt:
        log("\nInterrompido pelo usuário.")
        codigo = 130
    _pausar_se_duplo_clique()
    sys.exit(codigo)
