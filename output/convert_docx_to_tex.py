#!/usr/bin/env python3
"""
Conversor de Templates DOCX para LaTeX de Alta Fidelidade
Projeto FIAR / CIIA UFMG - Meta 1 (Artefatos Automatizados)

Preserva a identidade visual corporativa, paleta de cores, tipografia sans-serif,
banners de seção, tabelas estilizadas, badges de obrigatoriedade, callouts de aviso
e notas de rodapé com qualidade de publicação.
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import docx

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def get_node_text(node) -> str:
    """Extrai todo o texto dos elementos w:t preservando a ordem e o conteúdo completo."""
    texts = []
    for t in node.iter(W + "t"):
        if t.text:
            texts.append(t.text)
    return "".join(texts)


def walk_elements(parent):
    """Percorre elementos do corpo do Word tratando de forma recursiva contêineres w:sdt."""
    items = []
    for child in parent:
        tag = child.tag.replace(W, "")
        if tag == "sdt":
            content = child.find(W + "sdtContent")
            if content is not None:
                items.extend(walk_elements(content))
        elif tag in ("tbl", "p"):
            items.append((tag, child))
    return items


def latex_escape(text: str, preserve_vars: bool = True, payload: dict | None = None) -> str:
    """Escapa caracteres especiais do LaTeX e trata variáveis de template."""
    if not text:
        return ""

    if payload:
        def repl_payload(m):
            k = m.group(1).strip()
            return str(payload.get(k, f"{{{{ {k} }}}}"))
        text = re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", repl_payload, text)

    var_map = {}
    if preserve_vars and not payload:
        def repl_var(m):
            v_name = m.group(1).strip()
            key = f"VARTOKEN{len(var_map)}TOKENVAR"
            var_map[key] = v_name
            return key
        text = re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", repl_var, text)

    replacements = [
        ('\\', r'\textbackslash{}'),
        ('&', r'\&'),
        ('%', r'\%'),
        ('$', r'\$'),
        ('#', r'\#'),
        ('_', r'\_'),
        ('{', r'\{'),
        ('}', r'\}'),
        ('~', r'\textasciitilde{}'),
        ('^', r'\textasciicircum{}'),
        ('<', r'\textless{}'),
        ('>', r'\textgreater{}'),
        ('±', r'$\pm$'),
        ('≤', r'$\le$'),
        ('≥', r'$\ge$'),
        ('Δ', r'$\Delta$'),
        ('⚠', r'\faExclamationTriangle{}'),
        ('✦', r'$\blacklozenge$'),
        ('·', r'$\cdot$'),
        ('│', r'\textbar{}'),
        ('\r\n', '\n'),
    ]
    for orig, rep in replacements:
        text = text.replace(orig, rep)

    text = text.replace('\n\n', r'\par\vspace{2pt}')
    text = text.replace('\n', r'\newline ')

    if preserve_vars and not payload:
        for k, v in var_map.items():
            v_escaped = v.replace('_', r'\_')
            text = text.replace(k, rf"\var{{{v_escaped}}}")

    return text


def normalize_payload(data: dict) -> dict:
    """Compatibiliza listas de campos sensíveis e glossário com as chaves do template."""
    d = dict(data)
    if "campos_sensiveis" in d and isinstance(d["campos_sensiveis"], list):
        for idx in range(1, 5):
            item = d["campos_sensiveis"][idx - 1] if idx - 1 < len(d["campos_sensiveis"]) else {}
            d.setdefault(f"sensivel_{idx}_campo", item.get("campo", "-"))
            d.setdefault(f"sensivel_{idx}_tipo", item.get("tipo", "-"))
            d.setdefault(f"sensivel_{idx}_intencional", item.get("intencional", "-"))
            d.setdefault(f"sensivel_{idx}_protecao", item.get("protecao", "-"))

    if "glossario" in d and isinstance(d["glossario"], list):
        for idx in range(1, 4):
            item = d["glossario"][idx - 1] if idx - 1 < len(d["glossario"]) else {}
            d.setdefault(f"termo_{idx}", item.get("termo", "-"))
            d.setdefault(f"definicao_{idx}", item.get("definicao", "-"))
            d.setdefault(f"fonte_{idx}", item.get("fonte", "-"))

    versao_val = d.get("versao") or d.get("versao_atual") or d.get("versao_card") or "1.0.0"
    d.setdefault("versao", versao_val)
    d.setdefault("versao_atual", versao_val)
    d.setdefault("versao_card", versao_val)
    return d


def convert_docx_to_latex(docx_path: Path, out_tex_path: Path, payload: dict | None = None) -> Path:
    """Converte um documento .docx para .tex preservando organização e design system."""
    doc = docx.Document(docx_path)
    elements = walk_elements(doc.element.body)

    stem_lower = docx_path.stem.lower()
    is_model = "modelcard" in stem_lower
    is_en = "_en" in stem_lower
    doc_title = "MODEL CARD" if is_model else "DATA CARD"

    if payload:
        payload = normalize_payload(payload)
        doc_version_str = str(payload.get("versao", "1.0.0"))
    else:
        doc_version_str = r"\var{versao}"

    lines = []
    lines.append(r"""\documentclass[a4paper,10pt]{article}
\usepackage[a4paper,
  left=1.27cm,
  right=1.27cm,
  top=1.85cm,
  bottom=1.27cm,
  headheight=21pt,
  headsep=0.25cm,
  footskip=0.6cm
]{geometry}
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{helvet}
\usepackage{microtype}
\usepackage{xcolor}
\usepackage{tabularx}
\usepackage{colortbl}
\usepackage[skins,breakable]{tcolorbox}
\usepackage{fancyhdr}
\usepackage{fontawesome5}
\usepackage{amssymb}
\usepackage{needspace}
\usepackage{ifthen}
\usepackage{xurl}
\usepackage{hyperref}

\renewcommand{\familydefault}{\sfdefault}
\setlength{\parindent}{0pt}
\setlength{\parskip}{2pt}

% ==============================================================================
% Paleta de Cores Institucional - FIAR / CIIA UFMG
% ==============================================================================
\definecolor{NavyBluePrimary}{HTML}{1B3A6B}
\definecolor{AccentBlue}{HTML}{2D6DB5}
\definecolor{LightBlueBg}{HTML}{D6E4F4}
\definecolor{LightBlueText}{HTML}{B0C8E8}
\definecolor{TableBorder}{HTML}{B0BEC5}
\definecolor{DarkText}{HTML}{1A1A2E}
\definecolor{MutedText}{HTML}{5A6070}
\definecolor{WarnBg}{HTML}{FDECEA}
\definecolor{WarnBorder}{HTML}{8B1A1A}
\definecolor{InfoBg}{HTML}{E8F5E9}
\definecolor{InfoBorder}{HTML}{1B6B3A}
\definecolor{YellowBg}{HTML}{FFF9C4}
\definecolor{YellowBorder}{HTML}{7A6000}
\definecolor{OptBadgeBg}{HTML}{FFF9C4}
\definecolor{OptBadgeText}{HTML}{7A6000}
\definecolor{BadgeBg}{HTML}{D6E4F4}
\definecolor{FootBg}{HTML}{F5F7FA}

% ==============================================================================
% Cabeçalho e Rodapé com Linha Divisória
% ==============================================================================
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\fontsize{10}{12}\selectfont\textbf{\textcolor{NavyBluePrimary}{DOC_TITLE_MACRO}}\;\;\textcolor{MutedText}{\textbar{}\;\;FIAR $\cdot$ CIIA UFMG}}
\fancyhead[R]{\fontsize{9}{11}\selectfont\textcolor{MutedText}{Versão: DOC_VERSION_STR\;\;{\small\textbar}\;\;Pág.\ \thepage}}
\renewcommand{\headrulewidth}{0.75pt}
\renewcommand{\headrule}{\hbox to\headwidth{\color{NavyBluePrimary}\leaders\hrule height 0.75pt\hfill}}

% Macro para variáveis de preenchimento
\providecommand{\var}[1]{\textcolor{NavyBluePrimary}{\textsf{\{\{#1\}\}}}}

% ==============================================================================
% Componentes Visuais do Documento
% ==============================================================================

% Hero Banner
\newcommand{\herobanner}[4]{%
  \vspace*{-2pt}%
  \begin{tcolorbox}[enhanced,colback=NavyBluePrimary,colframe=NavyBluePrimary,arc=0mm,boxrule=0pt,top=14pt,bottom=14pt,left=14pt,right=14pt]
    {\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\fontsize{26}{30}\selectfont\bfseries\textcolor{white}{#1}}\par\vspace{4pt}
    {\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\fontsize{12}{15}\selectfont\textcolor{LightBlueText}{#2}}\par\vspace{10pt}
    {\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\fontsize{10}{13}\selectfont\textcolor{LightBlueText}{#3}}\par\vspace{2pt}
    {\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\fontsize{18}{22}\selectfont\itshape\textcolor{white}{\begingroup\color{white}#4\endgroup}}
  \end{tcolorbox}%
  \vspace{3pt}%
}

% Faixa de Seção Principal
\newcommand{\sectionbanner}[2]{%
  \needspace{3.5cm}%
  \vspace{5pt}%
  \begin{tcolorbox}[enhanced,colback=NavyBluePrimary,colframe=NavyBluePrimary,arc=0mm,boxrule=0pt,top=5pt,bottom=5pt,left=8pt,right=8pt]
    {\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\fontsize{8.5}{11}\selectfont\bfseries\textcolor{LightBlueText}{#1}}\par\vspace{1pt}
    {\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\fontsize{13}{16}\selectfont\bfseries\textcolor{white}{#2}}
  \end{tcolorbox}%
  \nopagebreak\vspace{2pt}%
}

% Faixa de Subseção com Badge de Obrigatoriedade (Tabela plana 2 células idêntica ao DOCX)
\newcommand{\subsectionbanner}[2]{%
  \needspace{2.5cm}%
  \vspace{4pt}%
  \bgroup
  \setlength{\tabcolsep}{0pt}%
  \renewcommand{\arraystretch}{1.0}%
  \ifthenelse{\equal{#2}{}}{%
    \noindent\begin{tabularx}{\textwidth}{@{}X@{}}
      \cellcolor{AccentBlue}\parbox[c][19pt][c]{\textwidth}{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\hspace{8pt}{\fontsize{11}{13}\selectfont\textbf{\textcolor{white}{#1}}}} \\
    \end{tabularx}%
  }{%
    \noindent\begin{tabularx}{\textwidth}{@{}p{0.847\textwidth}@{}p{0.153\textwidth}@{}}
      \cellcolor{AccentBlue}\parbox[c][19pt][c]{0.847\textwidth}{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\hspace{8pt}{\fontsize{11}{13}\selectfont\textbf{\textcolor{white}{#1}}}} &
      \ifthenelse{\equal{#2}{OPCIONAL} \OR \equal{#2}{OPTIONAL}}{%
        \cellcolor{OptBadgeBg}\parbox[c][19pt][c]{0.153\textwidth}{\centering\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000{\fontsize{8}{10}\selectfont\textbf{\textcolor{OptBadgeText}{#2}}}}%
      }{%
        \cellcolor{LightBlueBg}\parbox[c][19pt][c]{0.153\textwidth}{\centering\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000{\fontsize{8}{10}\selectfont\textbf{\textcolor{NavyBluePrimary}{#2}}}}%
      } \\
    \end{tabularx}%
  }%
  \egroup
  \nopagebreak\vspace{2pt}%
}

% Caixas de Alerta e Destaque
\newcommand{\warningbox}[2]{%
  \vspace{3pt}%
  \begin{tcolorbox}[enhanced,colback=WarnBg,boxrule=0pt,arc=0mm,
    borderline north={1pt}{0pt}{WarnBorder},
    borderline west={1pt}{0pt}{WarnBorder},
    borderline south={0.5pt}{0pt}{TableBorder},
    borderline east={0.5pt}{0pt}{TableBorder},
    top=5pt,bottom=5pt,left=8pt,right=8pt]
    {\fontsize{9.5}{12}\selectfont\textcolor{WarnBorder}{\textbf{\faExclamationTriangle \quad #1}}\par\vspace{2pt}\textcolor{DarkText}{#2}}
  \end{tcolorbox}%
  \vspace{3pt}%
}

\newcommand{\infobox}[2]{%
  \vspace{3pt}%
  \begin{tcolorbox}[enhanced,colback=InfoBg,boxrule=0pt,arc=0mm,
    borderline north={1pt}{0pt}{InfoBorder},
    borderline west={1pt}{0pt}{InfoBorder},
    borderline south={0.5pt}{0pt}{TableBorder},
    borderline east={0.5pt}{0pt}{TableBorder},
    top=5pt,bottom=5pt,left=8pt,right=8pt]
    {\fontsize{9.5}{12}\selectfont\textcolor{InfoBorder}{\textbf{\faInfoCircle \quad #1}}\par\vspace{2pt}\textcolor{DarkText}{#2}}
  \end{tcolorbox}%
  \vspace{3pt}%
}

\newcommand{\cautionbox}[2]{%
  \vspace{3pt}%
  \begin{tcolorbox}[enhanced,colback=YellowBg,boxrule=0pt,arc=0mm,
    borderline north={1pt}{0pt}{YellowBorder},
    borderline west={1pt}{0pt}{YellowBorder},
    borderline south={0.5pt}{0pt}{TableBorder},
    borderline east={0.5pt}{0pt}{TableBorder},
    top=5pt,bottom=5pt,left=8pt,right=8pt]
    {\fontsize{9.5}{12}\selectfont\textcolor{YellowBorder}{\textbf{\faExclamationCircle \quad #1}}\par\vspace{2pt}\textcolor{DarkText}{#2}}
  \end{tcolorbox}%
  \vspace{3pt}%
}

% Nota de Rodapé / Atribuição
\newcommand{\footerdisclaimer}[1]{%
  \vspace{6pt}%
  \noindent\begin{tcolorbox}[enhanced,colback=FootBg,colframe=TableBorder,boxrule=0pt,
    borderline north={0.5pt}{0pt}{TableBorder},arc=0mm,top=5pt,bottom=5pt,left=8pt,right=8pt]
    {\fontsize{8}{10}\selectfont\textcolor{MutedText}{#1}}
  \end{tcolorbox}%
}
\newcommand{\footerbox}[1]{\footerdisclaimer{#1}}

\begin{document}
\color{DarkText}
\setlength{\tabcolsep}{5.4pt}
\setlength{\arrayrulewidth}{0.5pt}
\color{DarkText}
""".replace("DOC_TITLE_MACRO", doc_title).replace("DOC_VERSION_STR", doc_version_str))

    for tag, el in elements:
        if tag == "p":
            txt = " ".join(get_node_text(el).split())
            if txt:
                escaped = latex_escape(txt, payload=payload)
                lines.append(rf"\noindent{{\small\itshape\textcolor{{MutedText}}{{{escaped}}}}}\par\vspace{{2pt}}")
        elif tag == "tbl":
            rows = el.findall(W + "tr")
            shd = el.find(".//" + W + "shd")
            first_fill = shd.get(W + "fill").lower() if (shd is not None and shd.get(W + "fill")) else ""
            nrows = len(rows)
            ncols = len(rows[0].findall(W + "tc")) if rows else 0
            all_txt = " ".join(get_node_text(el).split())

            if nrows == 1 and ncols == 1:
                paras = [get_node_text(p).strip() for p in el.iter(W + "p") if get_node_text(p).strip()]

                if first_fill == "1b3a6b":
                    if "MODEL CARD" in all_txt or "DATA CARD" in all_txt:
                        t = latex_escape(paras[0], payload=payload) if len(paras) > 0 else doc_title
                        st = latex_escape(paras[1], payload=payload) if len(paras) > 1 else ""
                        lbl = latex_escape(paras[2], payload=payload) if len(paras) > 2 else ""
                        val = latex_escape(paras[3], payload=payload) if len(paras) > 3 else ""
                        lines.append(rf"\herobanner{{{t}}}{{{st}}}{{{lbl}}}{{{val}}}")
                    else:
                        sec_num = latex_escape(paras[0], payload=payload) if len(paras) > 0 else ""
                        sec_title = latex_escape(paras[1], payload=payload) if len(paras) > 1 else ""
                        lines.append(rf"\sectionbanner{{{sec_num}}}{{{sec_title}}}")
                elif first_fill in ("fdecea", "fff9c4"):
                    clean_txt = all_txt.replace("⚠", "").strip()
                    parts = clean_txt.split("—", 1) if "—" in clean_txt else clean_txt.split(".", 1)
                    title = latex_escape(parts[0].strip(), payload=payload)
                    body = latex_escape(parts[1].strip(), payload=payload) if len(parts) > 1 else ""
                    if first_fill == "fff9c4":
                        lines.append(rf"\cautionbox{{{title}}}{{{body}}}")
                    else:
                        lines.append(rf"\warningbox{{{title}}}{{{body}}}")
                elif first_fill == "e8f5e9":
                    clean_txt = all_txt.replace("✦", "").strip()
                    parts = [p.replace("✦", "").strip() for p in paras if p.replace("✦", "").strip()]
                    title = latex_escape(parts[0], payload=payload) if len(parts) > 0 else ""
                    body = latex_escape(parts[1], payload=payload) if len(parts) > 1 else ""
                    lines.append(rf"\infobox{{{title}}}{{{body}}}")
                elif first_fill == "f5f7fa":
                    lines.append(rf"\footerdisclaimer{{{latex_escape(all_txt, payload=payload)}}}")
                else:
                    lines.append(rf"\noindent {latex_escape(all_txt, payload=payload)}\par")

            elif nrows == 1 and ncols == 2 and first_fill == "2d6db5":
                cell_0 = get_node_text(rows[0].findall(W + "tc")[0]).strip()
                cell_1 = get_node_text(rows[0].findall(W + "tc")[1]).strip()
                lines.append(rf"\subsectionbanner{{{latex_escape(cell_0, payload=payload)}}}{{{latex_escape(cell_1, payload=payload)}}}")

            elif ncols == 2:
                lines.append(r"\renewcommand{\arraystretch}{1.22}")
                lines.append(r"\arrayrulecolor{TableBorder}")
                lines.append(r"\noindent\begin{tabularx}{\textwidth}{|>{\columncolor{LightBlueBg}\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\bfseries\color{NavyBluePrimary}\arraybackslash}p{0.2866\textwidth}|>{\raggedright\arraybackslash}X|}")
                lines.append(r"\hline")
                for r in rows:
                    cells = r.findall(W + "tc")
                    k_txt = latex_escape(get_node_text(cells[0]).strip(), payload=payload)
                    v_txt = latex_escape(get_node_text(cells[1]).strip(), payload=payload)
                    lines.append(rf"{k_txt} & {v_txt} \\ \hline")
                lines.append(r"\end{tabularx}")
                lines.append(r"\vspace{3pt}")

            else:
                lines.append(r"\renewcommand{\arraystretch}{1.22}")
                lines.append(r"\arrayrulecolor{TableBorder}")
                if ncols == 4:
                    colspec = r"|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.18\textwidth}|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}X|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.18\textwidth}|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.24\textwidth}|"
                elif ncols == 5:
                    colspec = r"|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.18\textwidth}|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.18\textwidth}|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}X|>{\centering\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.14\textwidth}|>{\centering\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.14\textwidth}|"
                elif ncols == 3:
                    colspec = r"|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.24\textwidth}|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}X|>{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}p{0.26\textwidth}|"
                else:
                    colspec = "|" + r">{\raggedright\sloppy\hyphenpenalty=10000\exhyphenpenalty=10000\arraybackslash}X|" * ncols

                lines.append(rf"\noindent\begin{{tabularx}}{{\textwidth}}{{{colspec}}}")
                lines.append(r"\hline")
                header_cells = rows[0].findall(W + "tc")
                header_strs = [latex_escape(get_node_text(c).strip(), payload=payload) for c in header_cells]
                lines.append(r"\rowcolor{NavyBluePrimary}")
                lines.append(" & ".join(rf"\textcolor{{white}}{{\textbf{{{s}}}}}" for s in header_strs) + r" \\ \hline")

                for r in rows[1:]:
                    cells = r.findall(W + "tc")
                    row_strs = [latex_escape(get_node_text(c).strip(), payload=payload) for c in cells]
                    lines.append(" & ".join(row_strs) + r" \\ \hline")
                lines.append(r"\end{tabularx}")
                lines.append(r"\vspace{3pt}")

    lines.append(r"\end{document}")

    out_tex_path.parent.mkdir(parents=True, exist_ok=True)
    out_tex_path.write_text("\n".join(lines), encoding="utf-8")
    return out_tex_path


def compile_latex_to_pdf(tex_path: Path, output_dir: Path | None = None) -> Path:
    """Compila o arquivo LaTeX para PDF usando pdflatex com duas passagens para cabeçalhos/páginas."""
    out_dir = output_dir or tex_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    pdflatex_bin = shutil.which("pdflatex")
    if not pdflatex_bin:
        raise FileNotFoundError("Compilador 'pdflatex' não encontrado no sistema.")

    cmd = [
        pdflatex_bin,
        "-interaction=nonstopmode",
        f"-output-directory={out_dir}",
        str(tex_path),
    ]

    for _ in range(2):
        res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if res.returncode != 0:
            log_file = out_dir / f"{tex_path.stem}.log"
            err_snippet = res.stdout[-800:] if res.stdout else "Erro desconhecido"
            raise RuntimeError(f"Falha na compilação do LaTeX ({tex_path.name}):\n{err_snippet}")

    pdf_file = out_dir / f"{tex_path.stem}.pdf"
    if not pdf_file.exists():
        raise FileNotFoundError(f"Arquivo PDF não foi gerado em: {pdf_file}")

    return pdf_file


def main():
    parser = argparse.ArgumentParser(
        description="Converte templates DOCX em LaTeX profissional preservando design e estrutura."
    )
    parser.add_argument("input_docx", nargs="?", help="Caminho do arquivo .docx de entrada.")
    parser.add_argument("--output", "-o", help="Caminho do arquivo .tex de saída.")
    parser.add_argument("--payload", "-p", help="Arquivo JSON de payload para renderização direta.")
    parser.add_argument("--no-pdf", action="store_true", help="Não compilar para PDF automaticamente.")
    parser.add_argument("--all", action="store_true", help="Processar todos os templates disponíveis em templates/.")

    args = parser.parse_args()

    base_dir = Path("/home/salieri/Desktop/UFMG/NIAR/Meta_1/Artefatos")
    templates_dir = base_dir / "templates"
    payloads_dir = base_dir / "payloads"
    out_tex_dir = base_dir / "latex"

    if args.all:
        print("=== Processando todos os templates em templates/ ===")
        all_docx = sorted(templates_dir.glob("*.docx"))
        for docx_file in all_docx:
            stem = docx_file.stem
            # 1. Modo Template
            tex_tmpl = out_tex_dir / f"{stem}.tex"
            convert_docx_to_latex(docx_file, tex_tmpl)
            print(f"✓ Template LaTeX: {tex_tmpl}")
            if not args.no_pdf:
                pdf_tmpl = compile_latex_to_pdf(tex_tmpl, out_tex_dir)
                print(f"✓ PDF Template:   {pdf_tmpl}")

            # 2. Modo Renderizado com Payload de Exemplo (se houver)
            is_model = "modelcard" in stem.lower()
            is_en = "_en" in stem.lower()
            lang = "en" if is_en else "pt"
            cat = "modelcard" if is_model else "datacard"
            json_candidate = payloads_dir / cat / f"{cat}_{lang}.json"

            if json_candidate.exists():
                payload_data = json.loads(json_candidate.read_text(encoding="utf-8"))
                tex_ren = out_tex_dir / f"{stem.replace('_template', '_rendered')}.tex"
                convert_docx_to_latex(docx_file, tex_ren, payload=payload_data)
                print(f"✓ Renderizado LaTeX: {tex_ren}")
                if not args.no_pdf:
                    pdf_ren = compile_latex_to_pdf(tex_ren, out_tex_dir)
                    print(f"✓ PDF Renderizado:   {pdf_ren}")
        print("\nProcessamento em lote concluído com sucesso!")
        return

    if not args.input_docx:
        # Padrão: templates/modelcard_template_pt.docx
        args.input_docx = str(templates_dir / "modelcard_template_pt.docx")

    in_docx = Path(args.input_docx)
    if not in_docx.exists():
        sys.exit(f"Arquivo não encontrado: {in_docx}")

    out_tex = Path(args.output) if args.output else out_tex_dir / f"{in_docx.stem}.tex"

    payload_data = None
    if args.payload:
        payload_file = Path(args.payload)
        if not payload_file.exists():
            sys.exit(f"Arquivo de payload não encontrado: {payload_file}")
        payload_data = json.loads(payload_file.read_text(encoding="utf-8"))

    convert_docx_to_latex(in_docx, out_tex, payload=payload_data)
    print(f"✓ Arquivo LaTeX gerado em: {out_tex}")

    if not args.no_pdf:
        pdf_file = compile_latex_to_pdf(out_tex, out_tex.parent)
        print(f"✓ PDF compilado com sucesso em: {pdf_file}")


if __name__ == "__main__":
    main()
