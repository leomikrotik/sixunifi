# UniFi Auto Adopt

Ferramenta de linha de comando em Python para **adoção em lote de Access Points Ubiquiti UniFi** via SSH.

Ela varre uma sub-rede e acessa por SSH cada AP com a porta 22 aberta. Em cada um, executa `set-inform` apontando para a sua controladora UniFi.

**Autor:** Leonardo Vieira de Albuquerque - SIXCORE Treinamentos

## Download (Windows)

Baixe o executável pronto. Não precisa de Python instalado:

- **[⬇ unifi-auto-adopt.exe (versão mais recente)](https://github.com/leomikrotik/sixunifi/releases/latest/download/unifi-auto-adopt.exe)**
- Notas e histórico de versões: [Releases](https://github.com/leomikrotik/sixunifi/releases). Versão atual: [v1.0.0](https://github.com/leomikrotik/sixunifi/releases/tag/v1.0.0).

Depois é só rodar no `cmd` ou dar duplo clique. Veja [Usando o .exe](#usando-o-exe).

---

## Como funciona

1. **Port scan rápido:** testa a porta TCP/22 de todos os hosts da rede em paralelo (timeout de 1s). Uma `/24` leva poucos segundos.
2. **SSH:** conecta somente nos IPs com a porta 22 aberta (usuário e senha padrão `ubnt`/`ubnt`).
3. **Adoção:** executa `mca-cli-op set-inform <URL>`. Se esse comando não existir no dispositivo, tenta `set-inform <URL>`.
4. **Relatório:** grava um `.txt` com data/hora e o status de cada IP:
   - `[SUCESSO]`: login feito e `set-inform` executado (o retorno do comando vai no relatório)
   - `[FALHA DE AUTENTICAÇÃO / NÃO-UNIFI]`: porta 22 aberta, mas as credenciais foram recusadas ou o dispositivo não é UniFi
   - `[INACESSÍVEL / PORTA 22 FECHADA]`: sem resposta na porta 22

## Instalação

Requer Python 3.8 ou superior.

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Uso

Com todos os argumentos:

```bash
python3 unifi_auto_adopt.py \
  --network 192.168.1.0/24 \
  --inform-url http://unifi.seudominio.com:8080/inform
```

Com credenciais e arquivo de saída personalizados:

```bash
python3 unifi_auto_adopt.py \
  --network 10.0.50.0/24 \
  --inform-url http://203.0.113.10:8080/inform \
  --user admin --password MinhaSenha \
  --output adocao_cliente_x.txt
```

Modo interativo: sem `--network` ou `--inform-url`, o script pergunta os valores no terminal.

```bash
python3 unifi_auto_adopt.py
```

### Opções

| Opção | Padrão | Descrição |
|---|---|---|
| `--network` | *(pergunta)* | Sub-rede em CIDR, ex: `192.168.1.0/24` |
| `--inform-url` | *(pergunta)* | URL de inform da controladora |
| `--user` | `ubnt` | Usuário SSH |
| `--password` | `ubnt` | Senha SSH |
| `--output` | `resultado_adocao.txt` | Arquivo do relatório |
| `--port` | `22` | Porta TCP do SSH |
| `--scan-timeout` | `1.0` | Timeout (s) do teste da porta SSH |
| `--ssh-timeout` | `10` | Timeout (s) da conexão e do comando SSH |
| `--scan-workers` | `256` | Threads paralelas no port scan |
| `--ssh-workers` | `10` | Conexões SSH simultâneas |
| `-y`, `--yes` | — | Não pede confirmação em redes com mais de 4096 hosts |

## Gerar executável (.exe) para Windows

O projeto gera um **arquivo único** `unifi-auto-adopt.exe`. Ele roda em máquinas Windows sem Python instalado.

> O PyInstaller não faz cross-compile. O `.exe` precisa ser gerado **em uma máquina Windows** ou pelo GitHub Actions.

### Opção 1: no Windows (`build_exe.bat`)

Com o Python 3.8+ instalado, dê dois cliques em `build_exe.bat` ou rode no `cmd`:

```bat
build_exe.bat
```

O script cria o `venv\`, instala `paramiko` e `pyinstaller` (veja `requirements-build.txt`), gera e valida o executável:

```
dist\unifi-auto-adopt.exe
```

Comando de build usado:

```bat
pyinstaller --onefile --console --clean --noconfirm --name unifi-auto-adopt ^
  --collect-all paramiko --collect-all cryptography ^
  --collect-all bcrypt --collect-all nacl unifi_auto_adopt.py
```

Os `--collect-all` garantem que os módulos e bibliotecas nativas do `paramiko` entrem no `.exe`. Isso vale também para as dependências dele (`cryptography`, `bcrypt`, `PyNaCl`) e evita erros de importação em máquinas Windows limpas.

### Opção 2: GitHub Actions

O workflow `.github/workflows/build-windows.yml` gera o `.exe` em um runner Windows e o publica como artefato. Dispare em **Actions › Build Windows EXE › Run workflow**, ou crie uma tag `v*`.

### macOS / Linux

`./build.sh` gera o binário nativo `dist/unifi-auto-adopt`, com as mesmas opções.

### Usando o .exe

```bat
unifi-auto-adopt.exe --network 192.168.1.0/24 --inform-url http://203.0.113.10:8080/inform
```

Aberto com **duplo clique**, o programa pergunta a rede e a URL. No final, espera um Enter antes de fechar a janela.

## Exemplo de relatório

```
==============================================================================
 RELATÓRIO DE ADOÇÃO EM LOTE - UNIFI AUTO ADOPT
 Autor da ferramenta: Leonardo Vieira de Albuquerque - SIXCORE Treinamentos
==============================================================================
 Início da execução : 30/11/2026 23:40:12
 ...
[SUCESSO] (2)
------------------------------------------------------------------------------
  192.168.1.20    Comando: mca-cli-op set-inform http://... | Retorno: Adoption request sent to 'http://...'
  192.168.1.21    Comando: mca-cli-op set-inform http://... | Retorno: Adoption request sent to 'http://...'
```

## Observações

- Os APs precisam estar com as **credenciais de fábrica** (reset) ou com as credenciais informadas em `--user`/`--password`.
- Depois do `set-inform`, o AP aparece como **"Pending Adoption"** na controladora. Clique em **Adopt** para concluir. Em alguns casos é preciso rodar o script novamente depois de aprovar a adoção.
- A verificação de host key SSH é desativada de propósito (`AutoAddPolicy`), porque APs resetados geram chaves novas.
- Use apenas em redes que você administra ou tem autorização para gerenciar.

---

Autor: **Leonardo Vieira de Albuquerque - SIXCORE Treinamentos**
