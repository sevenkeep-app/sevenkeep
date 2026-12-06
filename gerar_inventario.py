"""
SevenKeep — inventário de componentes de terceiros (roda no build, antes do PyInstaller).

Gera, dentro de legal/gerado/:
  INVENTARIO-<sistema>.txt                 versões, licenças e SHA-256 do que vai no instalador
  ffmpeg-<sistema>-versao.txt              saída de "ffmpeg -version" e "ffmpeg -L" (licença da compilação)
  yt-dlp-THIRD_PARTY_LICENSES-<sistema>.txt  arquivo de licenças embutido no próprio executável do yt-dlp
e copia os textos de licença das bibliotecas Python empacotadas para legal/licenses/python/.

Não usa a internet. Uso:  python gerar_inventario.py
"""
from __future__ import annotations

import hashlib
import platform
import shutil
import struct
import subprocess
import sys
import zlib
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEGAL = ROOT / "legal"
OUT = LEGAL / "gerado"
PYLIC = LEGAL / "licenses" / "python"
BIN = ROOT / "bin"

SYS = {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), platform.system().lower())
EXE = ".exe" if SYS == "windows" else ""
YTDLP = BIN / ("yt-dlp.exe" if SYS == "windows" else "yt-dlp_macos")

# Ferramentas usadas só para gerar o instalador — não vão dentro do programa.
BUILD_ONLY = {
    "pip", "setuptools", "wheel", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph",
    "macholib", "pefile", "pywin32-ctypes", "packaging", "pillow", "importlib-metadata", "zipp",
}


def norm(name: str) -> str:
    return name.lower().replace("_", "-")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=60)
        return (r.stdout + r.stderr).decode("utf-8", "replace").strip()
    except Exception as e:  # noqa: BLE001
        return f"(não foi possível executar: {e})"


def license_of(dist) -> str:
    m = dist.metadata
    lic = m.get("License-Expression") or ""
    if not lic:
        raw = (m.get("License") or "").strip()
        lic = raw.splitlines()[0][:120] if raw and raw != "UNKNOWN" else ""
    if not lic:
        cls = [c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License ::")]
        lic = "; ".join(cls)
    return lic or "ver arquivo de licença"


def python_license() -> Path | None:
    base = Path(sys.base_prefix)
    v = f"python{sys.version_info.major}.{sys.version_info.minor}"
    for c in (base / "LICENSE.txt", base / "lib" / v / "LICENSE.txt", base / "Lib" / "LICENSE.txt",
              base / "share" / "doc" / v / "LICENSE.txt"):
        if c.exists():
            return c
    return None


def ytdlp_embedded_licenses(exe: Path) -> bytes | None:
    """Extrai THIRD_PARTY_LICENSES.txt do executável PyInstaller do yt-dlp (sem executá-lo)."""
    b = exe.read_bytes()
    magic = b"MEI\014\013\012\013\016"
    i = b.rfind(magic)
    if i < 0:
        return None
    pkg_len, toc, toc_len, _pyver = struct.unpack("!iiii", b[i + 8:i + 24])
    start = i + 88 - pkg_len
    t = b[start + toc:start + toc + toc_len]
    p = 0
    while p < len(t):
        el, pos, clen, _ulen, cflag, _typ = struct.unpack("!iiiiBc", t[p:p + 18])
        name = t[p + 18:p + el].split(b"\0")[0].decode("utf-8", "replace")
        p += el
        if name == "THIRD_PARTY_LICENSES.txt":
            d = b[start + pos:start + pos + clen]
            return zlib.decompress(d) if cflag else d
    return None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Textos de licença das bibliotecas: recria do zero para refletir só o que vai neste build.
    # (Os inventários do outro sistema em gerado/ são mantidos.)
    marker = PYLIC / f".{SYS}"
    shutil.rmtree(PYLIC, ignore_errors=True)
    PYLIC.mkdir(parents=True, exist_ok=True)
    marker.write_text(SYS)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"SevenKeep — inventário de componentes de terceiros ({SYS})",
        f"Gerado automaticamente em {now} por gerar_inventario.py durante o build.",
        "=" * 78, "",
        "1. INTÉRPRETE PYTHON EMBUTIDO NO PROGRAMA",
        f"   Python {platform.python_version()} ({sys.executable})",
        "   Licença: PSF-2.0 (Python Software Foundation License Version 2)",
    ]
    lic = python_license()
    if lic:
        shutil.copy2(lic, PYLIC / "Python-LICENSE.txt")
        lines.append("   Texto: licenses/python/Python-LICENSE.txt")
    else:
        lines.append("   Texto: ver yt-dlp-THIRD_PARTY_LICENSES (seção Python) ou https://docs.python.org/3/license.html")

    lines += ["", "2. BIBLIOTECAS PYTHON EMPACOTADAS NO PROGRAMA"]
    for dist in sorted(metadata.distributions(), key=lambda d: norm(d.metadata["Name"] or "")):
        name = dist.metadata["Name"] or "?"
        if norm(name) in BUILD_ONLY:
            continue
        lines.append(f"   - {name} {dist.version} — {license_of(dist)}")
        dest = PYLIC / f"{name}-{dist.version}"
        copied = 0
        for f in dist.files or []:
            fn = f.name.upper()
            if any(k in fn for k in ("LICENSE", "LICENCE", "COPYING", "NOTICE", "AUTHORS")):
                src = Path(dist.locate_file(f))
                if src.is_file():
                    dest.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest / f.name)
                    copied += 1
        lines.append(f"     textos copiados: {copied} (licenses/python/{dest.name}/)" if copied
                     else "     (o pacote não traz arquivo de licença; ver THIRD_PARTY_LICENSES.txt)")

    try:
        pi = metadata.distribution("pyinstaller")
        lines += ["", "3. EMPACOTADOR", f"   PyInstaller {pi.version} — GPL-2.0-or-later com exceção para o bootloader",
                  "   (a exceção permite distribuir o programa gerado sob qualquer licença)"]
        for f in pi.files or []:
            if f.name.upper().startswith("COPYING"):
                d = PYLIC / f"pyinstaller-{pi.version}"
                d.mkdir(parents=True, exist_ok=True)
                shutil.copy2(Path(pi.locate_file(f)), d / f.name)
    except metadata.PackageNotFoundError:
        pass

    lines += ["", "4. PROGRAMAS EXTERNOS (executados como processos separados)"]
    for name in ("ffmpeg", "ffprobe"):
        p = BIN / f"{name}{EXE}"
        if p.exists():
            lines.append(f"   - {p.name}  SHA-256 {sha256(p)}")
    ff = BIN / f"ffmpeg{EXE}"
    if ff.exists():
        ver = run([str(ff), "-hide_banner", "-version"])
        lic_txt = run([str(ff), "-hide_banner", "-L"])
        (OUT / f"ffmpeg-{SYS}-versao.txt").write_text(
            f"Saída de 'ffmpeg -version' e 'ffmpeg -L' da compilação distribuída ({SYS}).\n\n"
            f"{ver}\n\n{'-' * 78}\n{lic_txt}\n", "utf-8")
        first = ver.splitlines()[0] if ver else "?"
        lines.append(f"     {first}")
        lines.append(f"     Configuração completa e licença: gerado/ffmpeg-{SYS}-versao.txt")
    if YTDLP.exists():
        v = run([str(YTDLP), "--version"]) if SYS != "linux" else "?"
        lines.append(f"   - {YTDLP.name} {v}  SHA-256 {sha256(YTDLP)}")
        emb = ytdlp_embedded_licenses(YTDLP)
        if emb:
            (OUT / f"yt-dlp-THIRD_PARTY_LICENSES-{SYS}.txt").write_bytes(emb)
            lines.append(f"     Licenças embutidas no executável: gerado/yt-dlp-THIRD_PARTY_LICENSES-{SYS}.txt")

    lines += ["", "Códigos-fonte correspondentes: ver THIRD_PARTY_LICENSES.txt, seção 'Código-fonte'.", ""]
    (OUT / f"INVENTARIO-{SYS}.txt").write_text("\n".join(lines), "utf-8")
    print("\n".join(lines))
    assemble()


def assemble():
    """Monta legal/THIRD_PARTY_LICENSES.txt: texto-base + inventários + textos integrais."""
    sep = "\n\n" + "=" * 78 + "\n"
    parts = [(LEGAL / "THIRD_PARTY_LICENSES.base.txt").read_text("utf-8-sig")]
    for f in sorted(OUT.glob("INVENTARIO-*.txt")):
        parts.append(sep + f.read_text("utf-8-sig"))
    parts.append(sep + "PARTE E — TEXTOS INTEGRAIS DAS LICENÇAS (idioma original)\n" + "=" * 78)
    files = sorted((LEGAL / "licenses").glob("*.txt"))
    files += sorted(p for p in (LEGAL / "licenses" / "python").rglob("*") if p.is_file())
    files += sorted(OUT.glob("ffmpeg-*-versao.txt")) + sorted(OUT.glob("yt-dlp-THIRD_PARTY_LICENSES-*.txt"))
    for f in files:
        rel = f.relative_to(LEGAL).as_posix()
        parts.append(sep + f"Arquivo: {rel}\n" + "-" * 78 + "\n" + f.read_text("utf-8-sig", "replace"))
    (LEGAL / "THIRD_PARTY_LICENSES.txt").write_text("\ufeff" + "".join(parts) + "\n", "utf-8")


if __name__ == "__main__":
    main()
