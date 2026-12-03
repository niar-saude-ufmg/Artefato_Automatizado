# FIAR / CIIA UFMG — Meta 1: Artefatos Automatizados (Model Cards & Data Cards)

Pipeline em Python + LaTeX para geração automatizada e padronizada de **Data Cards** e **Model Cards** (PT/EN) em PDF a partir de payloads JSON.

## Estrutura do Projeto

```text
.
├── latex/                  # Templates LaTeX fonte da verdade (PT/EN)
│   ├── datacard_template_pt.tex
│   ├── datacard_template_en.tex
│   ├── modelcard_template_pt.tex
│   └── modelcard_template_en.tex
├── payloads/               # Dados estruturados em JSON (1 payload unificado por tipo)
│   ├── datacard/
│   │   └── datacard.json
│   └── modelcard/
│       └── modelcard.json
├── output/
│   ├── tex/                # Arquivos .tex preenchidos gerados pelo pipeline
│   ├── pdf/                # PDFs compilados gerados pelo pipeline
│   └── convert_docx_to_tex.py  # Script legado de migração única (.docx -> .tex)
├── tests/
│   └── test_pipeline.py    # Testes automatizados (unittest)
├── render_latex.py         # Motor de sanitização, tabelas dinâmicas, renderização e compilação
├── main.py                 # CLI principal para geração em lote ou individual
└── requirements.txt        # Dependências Python opcionais/legadas e instruções do TeX Live
```

> **Nota sobre templates:** os arquivos `latex/*_template_*.tex` são a fonte da verdade. O script `output/convert_docx_to_tex.py` (e os arquivos em `templates/` e `originais/`) refere-se apenas à migração inicial legada a partir de DOCX.

## Pré-requisitos

- **Python 3.10+** (biblioteca padrão apenas para o pipeline principal `main.py` / `render_latex.py`)
- **`pdflatex` (TeX Live)** para compilação de PDF:
  - Arch Linux: `sudo pacman -S texlive-basic texlive-latexextra texlive-fontsrecommended`
  - Ubuntu/Debian: `sudo apt install texlive-latex-base texlive-latex-extra texlive-fonts-recommended`
  - Fedora/RHEL: `sudo dnf install texlive-scheme-medium`
  - macOS: `brew install --cask mactex-no-gui`

## Uso

### Gerar todos os artefatos (`payloads/*/*.json`)

```bash
python3 main.py --all --strict
```

### Gerar um artefato específico

```bash
python3 main.py payloads/datacard/datacard.json --strict
python3 main.py payloads/modelcard/modelcard.json --lang en --no-pdf
python3 main.py payloads/modelcard/modelcard.json --lang pt --strict
```

Opções do `main.py`:
- `--all`: processa todos os arquivos `payloads/*/*.json` (gerando PT e EN para cada payload unificado).
- `--lang {pt,en,both}`: define o idioma de geração (`pt`, `en` ou `both`). Por padrão, auto-detecta pelo sufixo `_pt`/`_en` no nome do JSON ou gera ambos (`pt` e `en`).
- `--strict`: encerra com código diferente de zero se alguma variável `\var{...}` não for substituída.
- `--no-pdf`: gera apenas os arquivos `.tex`, sem chamar o `pdflatex`.
- `--templates-dir`: diretório dos templates `.tex` (padrão: `latex`).
- `--output-dir`: diretório de saída (padrão: `output`).

### Uso direto do `render_latex.py`

```bash
python3 render_latex.py latex/modelcard_template_pt.tex payloads/modelcard/modelcard.json -o output/tex/modelcard/modelcard_pt.tex -c --strict
```

## Estrutura JSON para Tabelas Dinâmicas

As tabelas multi-linha aceitam listas estruturadas (e mantêm retrocompatibilidade com chaves planas indexadas em PT e EN):

1. **`resultados_gerais`** (Model Card §4.2, 4 colunas):
   Lista de objetos com `metrica`, `descricao`, `resultado`, `ci` (ou equivalentes em inglês `metric`, `description`, `result`, `confidence_interval`).
2. **`desempenho_subgrupos`** (Model Card §4.3, 5 colunas):
   Lista de objetos com `subgrupo`, `categoria`, `metrica`, `resultado`, `delta` (ou `group`, `category`, `metric`, `result`, `delta`).
3. **`campos_sensiveis`** (Data Card §3.2, 4 colunas):
   Lista de objetos com `campo`, `tipo`, `intencional`, `protecao` (ou `field`, `type`, `intentional`, `protection`).
4. **`glossario`** (Data Card §8, 3 colunas):
   Lista de objetos com `termo`, `definicao`, `fonte` (ou `term`, `definition`, `source`).
5. **`reflexoes`** (Data Card §9, 2 colunas):
   Lista de strings ou objetos `{"titulo": ..., "texto": ...}` (fallback para `reflexao_1..N` / `reflection_1..N`).

Listas vazias ou ausentes geram automaticamente uma linha de fallback válida (`- & - ... \\ \hline`), garantindo compilação limpa sem `\var{tabela_*}` residuais.

## Testes

```bash
python3 -m unittest discover -s tests -v
```
