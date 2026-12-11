"""Janela nativa de "Abrir arquivo" do sistema, chamada pelo servidor local.

O navegador nao entrega o caminho completo de um arquivo escolhido numa pagina, entao quem abre a janela e o
servidor (que roda no mesmo computador). Cada sistema usa a sua ferramenta, sempre num processo separado para
nao travar o servidor:
- Windows: PowerShell com System.Windows.Forms.OpenFileDialog (vem com o Windows);
- Mac: osascript (`choose file`);
- Linux: zenity ou kdialog, se houver; senao tkinter.
Devolve o caminho escolhido, None se a pessoa cancelou, e levanta IndisponivelErro se nao ha como abrir a janela.
"""
import os
import shutil
import subprocess
import sys

TIPOS = {
    "nuvem": ("Nuvens de pontos", ["e57", "las", "laz", "xyz", "pts", "txt", "csv"]),
    "planilha": ("Planilhas de campo", ["xlsx", "csv"]),
}


class IndisponivelErro(RuntimeError):
    pass


def script_windows(titulo, nome, exts, inicial):
    """Script do PowerShell que abre a janela "Abrir" do Windows (separado para o teste checar a sintaxe)."""
    filtro = f"{nome} ({';'.join('*.' + e for e in exts)})|{';'.join('*.' + e for e in exts)}|Todos os arquivos (*.*)|*.*"
    pasta = (inicial or "").replace("'", "''")
    return (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "[System.Windows.Forms.Application]::EnableVisualStyles();"
        "$f = New-Object System.Windows.Forms.Form -Property @{TopMost=$true; ShowInTaskbar=$false};"
        "$d = New-Object System.Windows.Forms.OpenFileDialog;"
        f"$d.Title = '{titulo}'; $d.Filter = '{filtro}';"
        f"if ('{pasta}' -and (Test-Path '{pasta}')) {{ $d.InitialDirectory = '{pasta}' }};"
        "if ($d.ShowDialog($f) -eq 'OK') { [Console]::OutputEncoding = [Text.Encoding]::UTF8; Write-Output $d.FileName }"
    )


def _windows(titulo, nome, exts, inicial):
    script = script_windows(titulo, nome, exts, inicial)
    exe = shutil.which("powershell") or shutil.which("powershell.exe") or r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    r = subprocess.run([exe, "-NoProfile", "-STA", "-NonInteractive", "-Command", script],
                       capture_output=True, timeout=1800, creationflags=0x08000000)
    out = r.stdout.decode("utf-8", errors="replace").strip()
    if r.returncode != 0 and not out:
        raise IndisponivelErro("Nao consegui abrir a janela de arquivos do Windows: " + r.stderr.decode(errors="replace").strip()[-300:])
    return out or None


def _mac(titulo, nome, exts, inicial):
    # sem "of type": o Mac nao conhece a extensao .e57 e deixaria esses arquivos cinza; o servidor checa o formato depois
    local = f' default location (POSIX file "{inicial}")' if inicial and os.path.isdir(inicial) else ""
    r = subprocess.run(["osascript", "-e", f'POSIX path of (choose file with prompt "{titulo}"{local})'],
                       capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        if "-128" in r.stderr:  # cancelado pela pessoa
            return None
        raise IndisponivelErro("Nao consegui abrir a janela de arquivos do Mac: " + r.stderr.strip()[-300:])
    return r.stdout.strip() or None


def _linux(titulo, nome, exts, inicial):
    if shutil.which("zenity"):
        filtro = f"--file-filter={nome} | " + " ".join(f"*.{e} *.{e.upper()}" for e in exts)
        r = subprocess.run(["zenity", "--file-selection", f"--title={titulo}", filtro], capture_output=True, text=True)
        return r.stdout.strip() or None
    if shutil.which("kdialog"):
        r = subprocess.run(["kdialog", "--getopenfilename", inicial or os.path.expanduser("~"), " ".join("*." + e for e in exts)],
                           capture_output=True, text=True)
        return r.stdout.strip() or None
    codigo = ("import tkinter as tk; from tkinter import filedialog; r = tk.Tk(); r.withdraw(); r.attributes('-topmost', True);"
              f"print(filedialog.askopenfilename(title={titulo!r}, filetypes=[({nome!r}, {' '.join('*.' + e for e in exts)!r}), ('Todos', '*')]))")
    try:
        r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True)
    except OSError as e:
        raise IndisponivelErro(str(e))
    if r.returncode != 0:
        raise IndisponivelErro("Instale o zenity para usar a janela de arquivos.")
    return r.stdout.strip() or None


def escolher_arquivo(tipo="nuvem", inicial=None):
    nome, exts = TIPOS.get(tipo, TIPOS["nuvem"])
    titulo = "Escolha a nuvem de pontos" if tipo == "nuvem" else "Escolha a planilha de campo"
    if sys.platform == "win32":
        return _windows(titulo, nome, exts, inicial)
    if sys.platform == "darwin":
        return _mac(titulo, nome, exts, inicial)
    return _linux(titulo, nome, exts, inicial)
