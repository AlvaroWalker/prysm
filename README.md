# Prysm

**Prysm** é um downloader de mídia do YouTube com interface gráfica moderna — MP3 (áudio) e MP4 (vídeo) em alta qualidade, com pesquisa integrada, gerenciamento de fila, histórico e estatísticas.

> ✨ O nome **Prysm** vem de *Prisma* — assim como um prisma separa a luz em suas cores, o Prysm separa vídeos do YouTube em áudio e vídeo na qualidade que você escolher.

---

## ✨ Funcionalidades

- 🔍 **Pesquisa integrada** no YouTube — busque vídeos direto do app
- ⬇️ **Download MP3** (320 / 256 / 192 / 128 kbps) com capa e tags ID3
- 🎬 **Download MP4** (1080p / 720p / 480p)
- 📋 **Fila de downloads** com múltiplas threads simultâneas
- 📜 **Histórico completo** de downloads
- 📊 **Estatísticas** de uso
- ⚙️ **Configurações** — pasta de destino, limite de velocidade, desempenho
- 🖥️ **Ícone na bandeja** do sistema (fechar para bandeja)
- 📂 **Drag & drop** de URLs e arquivos .txt
- 🎨 **Interface escura cinematográfica** com design system UI/UX Pro Max

---

## 📸 Preview

*Interface com tema escuro OLED, glassmorphism, gradientes dinâmicos e navegação lateral.*

---

## 🚀 Como usar

### Download (usuário final)

Baixe o **Prysm.exe** da [página de releases](https://github.com/SEU_USUARIO/prysm/releases) e execute.  
Certifique-se de ter o **FFmpeg** instalado:

```powershell
winget install ffmpeg
```

### A partir do código-fonte

```bash
# Clone o repositório
git clone https://github.com/SEU_USUARIO/prysm.git
cd prysm

# Instale as dependências
pip install -r requirements.txt

# Execute
python prysm.py
```

---

## 🛠️ Tecnologias

- **Python 3.10+**
- **CustomTkinter** — UI moderna e responsiva
- **yt-dlp** — engine de download (YouTube, SoundCloud, etc.)
- **FFmpeg** — conversão de áudio/vídeo
- **Pillow** — processamento de imagens e gradientes
- **Mutagen** — tags ID3 e metadados
- **PyInstaller** — empacotamento em EXE standalone

---

## 📦 Estrutura do projeto

```
prysm/
├── prysm.py              # Código principal
├── requirements.txt      # Dependências Python
├── build_exe.py          # Script de build (PyInstaller)
├── .gitignore
├── LICENSE
└── README.md
```

---

## 📄 Licença

Este projeto está licenciado sob a **MIT License** — veja o arquivo [LICENSE](LICENSE) para detalhes.

---

<p align="center">
  <strong>Prysm</strong> — Separe sua mídia. Baixe com estilo.
</p>
