# SevenKeep

Programa gratuito para baixar e organizar vídeos e músicas usados pelas equipes de sonoplastia e mídia das igrejas — sem anúncios, sem sites duvidosos.

Cole o link (YouTube, Instagram, Facebook, TikTok e outros), escolha a qualidade e pronto: o arquivo fica no computador, pronto para tocar no telão mesmo sem internet.

## O que ele faz

- Baixa vídeo na resolução escolhida (mostrando o tamanho de cada opção) ou só o áudio em MP3/M4A
- Baixa playlists e tem fila de downloads
- Biblioteca com busca, seleção múltipla e envio para a Lixeira
- Converte arquivos do computador entre MP4, MOV, MKV, AVI, WMV, MP3, M4A, WAV, WMA, OGG e FLAC
- Separa Vídeos e Áudios em pastas
- Nome da igreja configurável, tema claro, escuro ou automático
- Windows e macOS

## Baixar

Os instaladores ficam em **[Releases](../../releases)**.

- **Windows:** baixe `SevenKeep-Instalador-<versão>.exe`. Se aparecer "O Windows protegeu o computador", clique em *Mais informações › Executar assim mesmo* (o programa não tem assinatura digital paga).
- **Mac (Apple Silicon):** abra o `.dmg` e arraste o SevenKeep para Aplicativos. Na primeira vez: *Ajustes do Sistema › Privacidade e Segurança › Abrir Mesmo Assim*.

## Privacidade

Sem cadastro, sem telemetria, sem anúncios e sem servidor próprio. O programa só se conecta aos sites dos links que você cola e ao GitHub, para atualizar o yt-dlp (dá para desligar). Detalhes em [`legal/PRIVACY_POLICY.txt`](legal/PRIVACY_POLICY.txt).

## Use com responsabilidade

O SevenKeep é só uma ferramenta. Baixe apenas conteúdos que você tem autorização para usar e respeite os termos de cada plataforma. Uso religioso ou sem fins lucrativos não dispensa, por si só, os direitos autorais. Veja [`legal/TERMS_OF_USE.txt`](legal/TERMS_OF_USE.txt).

O SevenKeep não tem vínculo com YouTube, Instagram, Facebook, TikTok ou outras plataformas, nem é um produto oficial da Igreja Adventista do Sétimo Dia.

## Gerar o programa a partir do código

O símbolo oficial da Igreja Adventista **não** faz parte deste repositório (é marca registrada da Igreja). Antes de gerar, coloque ícones seus nestes caminhos:

- `assets/icone.ico` (Windows) e `assets/icone.png` (Mac), 256×256 ou maior
- `assets/splash.png` (tela de abertura do .exe único, opcional)
- `web/assets/simbolo-branco.png` (símbolo branco da barra lateral, opcional)

**Windows** (Python 3.12 com "Add python.exe to PATH"):

1. `1_instalar_e_gerar_exe.bat` — instala as bibliotecas, baixa yt-dlp e FFmpeg, gera o inventário de licenças e o programa em `dist\SevenKeep`
2. `4_gerar_instalador.bat` — gera o instalador em `instalador\`
3. Opcional: `3_gerar_exe_unico.bat` — um único `.exe` para pendrive

**Mac:** dois cliques em `Gerar SevenKeep.command` (ou `bash build_mac.sh`). O `.dmg` sai em `instalador/`.

Cada build roda `gerar_inventario.py`, que registra as versões exatas e as licenças de tudo o que vai no instalador e monta `legal/THIRD_PARTY_LICENSES.txt`.

## Como funciona

- `app.py` — janela (pywebview), fila de downloads, conversão e configurações
- `web/` — interface em HTML, CSS e JavaScript
- `bin/` — yt-dlp e FFmpeg/FFprobe, baixados pelos scripts de build e executados como programas separados
- `legal/` — licença, termos de uso, política de privacidade e licenças de terceiros

## Licença

SevenKeep — Copyright (C) 2026 Projeto SevenKeep.
Software livre sob a **GNU General Public License v3.0 ou posterior** — veja [`LICENSE`](LICENSE).

Componentes de terceiros mantêm as suas licenças: yt-dlp (Unlicense; executáveis sob GPL-3.0+), FFmpeg (GPL-3.0+ nas compilações usadas), Python (PSF), pywebview e Send2Trash (BSD-3-Clause), entre outros. Lista completa e códigos-fonte correspondentes: [`legal/THIRD_PARTY_LICENSES.base.txt`](legal/THIRD_PARTY_LICENSES.base.txt) e o arquivo `THIRD_PARTY_LICENSES.txt` gerado em cada versão (incluído nos instaladores e em cada Release).

## Contato

Sugestões, problemas ou pedidos de código-fonte: **sevenkeep.app@gmail.com** ou abra uma [issue](../../issues).
