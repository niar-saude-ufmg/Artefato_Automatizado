#!/usr/bin/env python3
"""
Pipeline Principal de Geração de Artefatos Automatizados (LaTeX / PDF)
Projeto FIAR / CIIA UFMG - Meta 1 (Artefatos Automatizados)

O LaTeX é o motor principal do sistema para geração de PDFs com alta qualidade visual.
Modelos DOCX são usados exclusivamente como formato de origem para conversão em templates .tex.
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys


def escape_latex(val) -> str:
    """Escapa caracteres especiais do LaTeX presentes nos valores do payload JSON."""
    if val is None:
        return ""
    val = str(val)

    # Se for uma URL completa, formata com \url{...} protegendo o caractere '#'
    if val.startswith("http://") or val.startswith("https://"):
        safe_url = val.replace("#", r"\#")
        return rf"\url{{{safe_url}}}"

    replacements = [
        ('\\', r'\textbackslash{}'),
        ('&', r'\&'),
        ('%', r'\%'),
        ('$', r'\$'),
        ('#', r'\#'),
        ('_', r'\textunderscore\allowbreak '),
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
        val = val.replace(orig, rep)

    val = val.replace('\n\n', r'\par\vspace{2pt}')
    val = val.replace('\n', r'\newline ')
    return val



def build_dynamic_tables(d: dict) -> dict:
    """Gera o código LaTeX das linhas dinâmicas para tabelas multi-linha.
    Suporta tanto listas estruturadas quanto chaves planas (fallback indexado).
    Garante que não haja limite fixo de linhas."""
    d = dict(d)

    # 1. Tabela de Resultados Gerais (Model Card Seção 4.2)
    res_list = d.get("resultados_gerais") or d.get("general_results") or d.get("metricas")
    if not isinstance(res_list, list):
        res_list = []
        i = 1
        while True:
            nome = d.get(f"metrica_{i}_nome") or d.get(f"metric_{i}_name") or d.get(f"metrica_{i}")
            desc = d.get(f"metrica_{i}_descricao") or d.get(f"metric_{i}_desc") or d.get(f"metrica_{i}_description") or "-"
            res = d.get(f"metrica_{i}_resultado") or d.get(f"metric_{i}_result") or "-"
            ci = d.get(f"metrica_{i}_ci") or d.get(f"metric_{i}_ci") or d.get(f"metrica_{i}_ic") or "-"
            if not nome and not d.get(f"metrica_{i}_resultado"):
                if i > 4 and not any(f"metrica_{i+k}_nome" in d for k in range(1, 5)):
                    break
                if i > 50:
                    break
                i += 1
                continue
            res_list.append({
                "metrica": nome or f"Métrica {i}",
                "descricao": desc,
                "resultado": res,
                "ci": ci
            })
            i += 1

    linhas_resultados = []
    for item in res_list:
        if isinstance(item, dict):
            nome = item.get("metrica") or item.get("nome") or item.get("metric") or item.get("name") or "-"
            desc = item.get("descricao") or item.get("desc") or item.get("description") or "-"
            res = item.get("resultado") or item.get("result") or "-"
            ci = item.get("ci") or item.get("ic") or item.get("intervalo_confianca") or item.get("confidence_interval") or "-"
            linhas_resultados.append(
                f"{escape_latex(nome)} & {escape_latex(desc)} & {escape_latex(res)} & {escape_latex(ci)} \\\\ \\hline"
            )
    if linhas_resultados:
        d["tabela_resultados_gerais"] = "\n".join(linhas_resultados)

    # 2. Tabela de Desempenho por Subgrupo (Model Card Seção 4.3)
    sub_list = d.get("desempenho_subgrupos") or d.get("subgroup_performance") or d.get("performance_subgroups") or d.get("subgrupos")
    if not isinstance(sub_list, list):
        sub_list = []
        i = 1
        while True:
            nome = d.get(f"subgrupo_{i}_nome") or d.get(f"subgrupo_{i}") or d.get(f"group_{i}_name")
            cat = d.get(f"subgrupo_{i}_categoria") or d.get(f"group_{i}_category") or "-"
            met = d.get(f"subgrupo_{i}_metrica") or d.get(f"group_{i}_metric") or "-"
            res = d.get(f"subgrupo_{i}_resultado") or d.get(f"group_{i}_result") or "-"
            delta = d.get(f"subgrupo_{i}_delta") or d.get(f"group_{i}_delta") or "-"
            if not nome and not d.get(f"subgrupo_{i}_resultado"):
                if i > 4 and not any(f"subgrupo_{i+k}_nome" in d for k in range(1, 5)):
                    break
                if i > 50:
                    break
                i += 1
                continue
            sub_list.append({
                "subgrupo": nome or f"Subgrupo {i}",
                "categoria": cat,
                "metrica": met,
                "resultado": res,
                "delta": delta
            })
            i += 1

    linhas_subgrupos = []
    for item in sub_list:
        if isinstance(item, dict):
            nome = item.get("subgrupo") or item.get("nome") or item.get("group") or item.get("name") or "-"
            cat = item.get("categoria") or item.get("category") or "-"
            met = item.get("metrica") or item.get("metric") or item.get("primary_metric") or "-"
            res = item.get("resultado") or item.get("result") or "-"
            delta = item.get("delta") or item.get("diff") or "-"
            linhas_subgrupos.append(
                f"{escape_latex(nome)} & {escape_latex(cat)} & {escape_latex(met)} & {escape_latex(res)} & {escape_latex(delta)} \\\\ \\hline"
            )
    if linhas_subgrupos:
        d["tabela_desempenho_subgrupos"] = "\n".join(linhas_subgrupos)

    # 3. Tabela de Campos com Dados Sensíveis (Data Card Seção 3.2)
    sens_list = d.get("campos_sensiveis") or d.get("sensitive_fields")
    if not isinstance(sens_list, list):
        sens_list = []
        i = 1
        while True:
            campo = d.get(f"sensivel_{i}_campo") or d.get(f"field_{i}")
            tipo = d.get(f"sensivel_{i}_tipo") or d.get(f"type_{i}") or "-"
            inten = d.get(f"sensivel_{i}_intencional") or d.get(f"intentional_{i}") or "-"
            prot = d.get(f"sensivel_{i}_protecao") or d.get(f"protection_{i}") or "-"
            if not campo:
                if i > 4 and not any(f"sensivel_{i+k}_campo" in d for k in range(1, 5)):
                    break
                if i > 50:
                    break
                i += 1
                continue
            sens_list.append({
                "campo": campo,
                "tipo": tipo,
                "intencional": inten,
                "protecao": prot
            })
            i += 1

    linhas_sensiveis = []
    for item in sens_list:
        if isinstance(item, dict):
            campo = item.get("campo") or item.get("field") or item.get("name") or "-"
            tipo = item.get("tipo") or item.get("type") or "-"
            inten = item.get("intencional") or item.get("intentional") or "-"
            prot = item.get("protecao") or item.get("protection") or item.get("measure") or "-"
            linhas_sensiveis.append(
                f"{escape_latex(campo)} & {escape_latex(tipo)} & {escape_latex(inten)} & {escape_latex(prot)} \\\\ \\hline"
            )
    if linhas_sensiveis:
        d["tabela_campos_sensiveis"] = "\n".join(linhas_sensiveis)

    # 4. Tabela de Glossário e Termos de Arte (Data Card Seção 8)
    glos_list = d.get("glossario") or d.get("glossary")
    if not isinstance(glos_list, list):
        glos_list = []
        i = 1
        while True:
            termo = d.get(f"termo_{i}") or d.get(f"term_{i}")
            defin = d.get(f"definicao_{i}") or d.get(f"definition_{i}") or "-"
            fonte = d.get(f"fonte_{i}") or d.get(f"source_{i}") or "-"
            if not termo:
                if i > 3 and not any(f"termo_{i+k}" in d for k in range(1, 5)):
                    break
                if i > 50:
                    break
                i += 1
                continue
            glos_list.append({
                "termo": termo,
                "definicao": defin,
                "fonte": fonte
            })
            i += 1

    linhas_glossario = []
    for item in glos_list:
        if isinstance(item, dict):
            termo = item.get("termo") or item.get("term") or "-"
            defin = item.get("definicao") or item.get("definition") or "-"
            fonte = item.get("fonte") or item.get("source") or item.get("reference") or "-"
            linhas_glossario.append(
                f"{escape_latex(termo)} & {escape_latex(defin)} & {escape_latex(fonte)} \\\\ \\hline"
            )
    if linhas_glossario:
        d["tabela_glossario"] = "\n".join(linhas_glossario)

    # Retrocompatibilidade de chaves indexadas individuais
    for idx, item in enumerate(res_list, start=1):
        if isinstance(item, dict):
            d.setdefault(f"metrica_{idx}_nome", item.get("metrica") or item.get("nome", "-"))
            d.setdefault(f"metrica_{idx}_descricao", item.get("descricao", "-"))
            d.setdefault(f"metrica_{idx}_resultado", item.get("resultado", "-"))
            d.setdefault(f"metrica_{idx}_ci", item.get("ci", "-"))

    for idx, item in enumerate(sub_list, start=1):
        if isinstance(item, dict):
            d.setdefault(f"subgrupo_{idx}_nome", item.get("subgrupo") or item.get("nome", "-"))
            d.setdefault(f"subgrupo_{idx}_categoria", item.get("categoria", "-"))
            d.setdefault(f"subgrupo_{idx}_metrica", item.get("metrica", "-"))
            d.setdefault(f"subgrupo_{idx}_resultado", item.get("resultado", "-"))
            d.setdefault(f"subgrupo_{idx}_delta", item.get("delta", "-"))

    for idx, item in enumerate(sens_list, start=1):
        if isinstance(item, dict):
            d.setdefault(f"sensivel_{idx}_campo", item.get("campo", "-"))
            d.setdefault(f"sensivel_{idx}_tipo", item.get("tipo", "-"))
            d.setdefault(f"sensivel_{idx}_intencional", item.get("intencional", "-"))
            d.setdefault(f"sensivel_{idx}_protecao", item.get("protecao", "-"))

    for idx, item in enumerate(glos_list, start=1):
        if isinstance(item, dict):
            d.setdefault(f"termo_{idx}", item.get("termo", "-"))
            d.setdefault(f"definicao_{idx}", item.get("definicao", "-"))
            d.setdefault(f"fonte_{idx}", item.get("fonte", "-"))

    return d


def normalize_payload(data: dict) -> dict:
    """Garante compatibilidade, sincronização de versão e montagem dinâmica de tabelas."""
    d = dict(data)
    d = build_dynamic_tables(d)

    # Sincroniza versao e versao_atual / versao_card
    versao_val = d.get("versao") or d.get("versao_atual") or d.get("versao_card") or "1.0.0"
    d.setdefault("versao", versao_val)
    d.setdefault("versao_atual", versao_val)
    d.setdefault("versao_card", versao_val)

    # Defaults de segurança para campos do DataCard (Seção 4.3 e opcionais)
    d.setdefault("resumo_processamento", "Pipeline automatizado de extração, limpeza, desidentificação e validação de consistência.")
    d.setdefault("ferramentas_usadas", "Python (Pandas, Polars), dbt, PostgreSQL, Apache Airflow.")
    d.setdefault("integracao_fontes", "Unificação determinística via hash anônimo de paciente (SHA-256).")
    d.setdefault("documento_descritivo", "-")
    d.setdefault("trabalhos_futuros", "-")

    return d


def render_latex_template(template_path: Path, payload: dict, output_tex_path: Path) -> Path:
    """Preenche o template LaTeX com os dados do payload sanitizados."""
    tex_content = template_path.read_text(encoding="utf-8")
    payload_ajustado = normalize_payload(payload)

    def replace_var(match):
        raw_key = match.group(1)
        norm_key = raw_key.replace(r"\_", "_")
        if norm_key in payload_ajustado:
            if norm_key.startswith("tabela_") or norm_key.startswith("linhas_"):
                return str(payload_ajustado[norm_key])
            return escape_latex(payload_ajustado[norm_key])
        return match.group(0)

    # Substitui variáveis parametrizadas \var{...}
    filled = re.sub(r"\\var\{([a-zA-Z0-9_\\]+)\}", replace_var, tex_content)

    output_tex_path.parent.mkdir(parents=True, exist_ok=True)
    output_tex_path.write_text(filled, encoding="utf-8")
    return output_tex_path


def compile_latex_to_pdf(tex_path: Path, out_pdf_dir: Path) -> Path:
    """Compila o arquivo LaTeX diretamente para PDF via pdflatex com duas passagens."""
    pdflatex_bin = shutil.which("pdflatex")
    if not pdflatex_bin:
        raise FileNotFoundError(
            "pdflatex não encontrado no sistema.\n"
            "Instale o pacote texlive:\n"
            "  - Arch Linux: sudo pacman -S texlive-basic texlive-latexextra texlive-fontsrecommended\n"
            "  - Ubuntu/Debian: sudo apt install texlive-latex-base texlive-latex-extra texlive-fonts-recommended"
        )

    out_pdf_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        pdflatex_bin,
        "-interaction=nonstopmode",
        f"-output-directory={out_pdf_dir}",
        str(tex_path),
    ]

    for _ in range(2):
        res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if res.returncode != 0:
            err_snippet = res.stdout[-800:] if res.stdout else "Erro desconhecido"
            raise RuntimeError(f"Falha na compilação do LaTeX ({tex_path.name}):\n{err_snippet}")

    # Remove arquivos intermediários de compilação
    for ext in ("aux", "log", "out"):
        aux_file = out_pdf_dir / f"{tex_path.stem}.{ext}"
        if aux_file.exists():
            aux_file.unlink()

    pdf_file = out_pdf_dir / f"{tex_path.stem}.pdf"
    if not pdf_file.exists():
        raise FileNotFoundError(f"Arquivo PDF não foi gerado em: {pdf_file}")

    return pdf_file


def resolve_artifact_paths(template_path: Path, payload: dict, base_out: Path = Path("output")) -> tuple[Path, Path]:
    """Define a pasta de destino organizada por tipo (modelcard/datacard) e idioma."""
    if "modelcard" in template_path.name.lower() or "nome_modelo" in payload:
        artifact_type = "modelcard"
    else:
        artifact_type = "datacard"

    lang = "en" if "_en" in template_path.name.lower() else "pt"
    file_stem = f"{artifact_type}_{lang}"

    tex_path = base_out / "tex" / artifact_type / f"{file_stem}.tex"
    pdf_dir = base_out / "pdf" / artifact_type
    return tex_path, pdf_dir


def generate_artifact(template_path: str | Path, payload: dict, base_out: Path = Path("output")) -> dict[str, Path]:
    """Gera o código LaTeX preenchido e compila diretamente para PDF."""
    template = Path(template_path)
    tex_file, pdf_dir = resolve_artifact_paths(template, payload, base_out)

    render_latex_template(template, payload, tex_file)
    pdf_file = compile_latex_to_pdf(tex_file, pdf_dir)

    return {"tex": tex_file, "pdf": pdf_file}


def run_pipeline_for_json(json_file: Path, latex_templates_dir: Path, output_dir: Path):
    """Executa o pipeline para um arquivo JSON específico."""
    payload = json.loads(json_file.read_text(encoding="utf-8"))
    is_model = "modelcard" in json_file.name.lower() or "nome_modelo" in payload
    is_en = "_en" in json_file.name.lower()

    if is_model:
        template = latex_templates_dir / ("modelcard_template_en.tex" if is_en else "modelcard_template_pt.tex")
    else:
        template = latex_templates_dir / ("datacard_template_en.tex" if is_en else "datacard_template_pt.tex")

    if not template.exists():
        raise FileNotFoundError(f"Template LaTeX não encontrado em: {template}")

    files = generate_artifact(template, payload, output_dir)
    print(f"Gerado com sucesso a partir de '{json_file}':")
    for fmt, path in files.items():
        print(f" - [{fmt.upper()}] {path}")


def main():
    parser = argparse.ArgumentParser(
        description="Pipeline de Geração de Model Cards e Data Cards via LaTeX/PDF."
    )
    parser.add_argument("payload", nargs="?", help="Caminho do arquivo de dados .json.")
    parser.add_argument("--all", action="store_true", help="Gera todos os artefatos a partir de payloads/.")
    parser.add_argument("--templates-dir", default="latex", help="Diretório dos templates LaTeX (padrão: latex).")
    parser.add_argument("--output-dir", default="output", help="Diretório de saída (padrão: output).")

    args = parser.parse_args()

    latex_dir = Path(args.templates_dir)
    out_dir = Path(args.output_dir)
    payloads_dir = Path("payloads")

    if args.all:
        all_json = sorted(payloads_dir.glob("*/*.json"))
        for jf in all_json:
            run_pipeline_for_json(jf, latex_dir, out_dir)
        sys.exit(0)

    if args.payload:
        json_path = Path(args.payload)
    else:
        json_path = payloads_dir / "datacard" / "datacard_pt.json"

    if not json_path.exists():
        sys.exit(f"Arquivo de dados não encontrado: {json_path}")

    run_pipeline_for_json(json_path, latex_dir, out_dir)


if __name__ == "__main__":
    main()
