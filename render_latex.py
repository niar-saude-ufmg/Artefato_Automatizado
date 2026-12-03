#!/usr/bin/env python3
"""
Preenchedor Automatizado de Templates LaTeX a partir de Payloads JSON
Projeto FIAR / CIIA UFMG - Meta 1 (Artefatos Automatizados)

Uso:
    python render_latex.py <template.tex> <payload.json> [--output saida.tex] [--compile]
Exemplo:
    python render_latex.py latex/modelcard_template_pt.tex payloads/modelcard/modelcard_pt.json --compile
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys


def escape_latex(val) -> str:
    """Escapa caracteres especiais do LaTeX presentes nos valores do JSON."""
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
    """Garante suporte a listas de campos sensíveis, glossário, tabelas dinâmicas e sincronização de versão."""
    d = dict(data)
    d = build_dynamic_tables(d)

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


def render_latex_template(tex_template_path: Path, payload_path: Path, out_tex_path: Path) -> tuple[Path, list[str]]:
    """Injeta os valores do payload JSON nas variáveis \\var{...} do template LaTeX."""
    tex_content = tex_template_path.read_text(encoding="utf-8")
    raw_payload = json.loads(payload_path.read_text(encoding="utf-8"))
    payload = normalize_payload(raw_payload)

    unmatched_keys = []

    def replace_var(match):
        raw_key = match.group(1)
        norm_key = raw_key.replace(r"\_", "_")
        if norm_key in payload:
            if norm_key.startswith("tabela_") or norm_key.startswith("linhas_"):
                return str(payload[norm_key])
            return escape_latex(payload[norm_key])
        unmatched_keys.append(norm_key)
        return match.group(0)

    # Substitui variáveis \var{...}
    filled = re.sub(r"\\var\{([a-zA-Z0-9_\\]+)\}", replace_var, tex_content)

    out_tex_path.parent.mkdir(parents=True, exist_ok=True)
    out_tex_path.write_text(filled, encoding="utf-8")
    return out_tex_path, sorted(set(unmatched_keys))


def compile_pdf(tex_path: Path, output_dir: Path | None = None) -> Path:
    out_dir = output_dir or tex_path.parent
    pdflatex_bin = shutil.which("pdflatex")
    if not pdflatex_bin:
        raise FileNotFoundError("pdflatex não encontrado.")

    cmd = ["pdflatex", "-interaction=nonstopmode", f"-output-directory={out_dir}", str(tex_path)]
    for _ in range(2):
        res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if res.returncode != 0:
            raise RuntimeError(f"Erro na compilação do LaTeX:\n{res.stdout[-600:]}")

    # Remove arquivos auxiliares
    for ext in ("aux", "log", "out"):
        aux_file = out_dir / f"{tex_path.stem}.{ext}"
        if aux_file.exists():
            aux_file.unlink()

    pdf_file = out_dir / f"{tex_path.stem}.pdf"
    if not pdf_file.exists():
        raise FileNotFoundError(f"PDF não gerado em {pdf_file}")
    return pdf_file


def main():
    parser = argparse.ArgumentParser(description="Preenche template LaTeX com payload JSON.")
    parser.add_argument("template", help="Caminho do arquivo template .tex.")
    parser.add_argument("payload", help="Caminho do arquivo payload .json.")
    parser.add_argument("--output", "-o", help="Caminho do arquivo .tex de saída preenchido.")
    parser.add_argument("--compile", "-c", action="store_true", help="Compilar automaticamente para PDF.")

    args = parser.parse_args()

    template_path = Path(args.template)
    payload_path = Path(args.payload)

    if not template_path.exists():
        sys.exit(f"Template não encontrado: {template_path}")
    if not payload_path.exists():
        sys.exit(f"Payload não encontrado: {payload_path}")

    out_tex = Path(args.output) if args.output else template_path.parent / f"{template_path.stem}_filled.tex"

    rendered_file, missing = render_latex_template(template_path, payload_path, out_tex)
    print(f"✓ Arquivo preenchido gerado: {rendered_file}")

    if missing:
        print(f"⚠ Aviso: {len(missing)} variáveis não encontradas no payload: {missing[:5]}...")
    else:
        print("✓ Todos os campos do template foram mapeados e preenchidos com sucesso!")

    if args.compile:
        pdf_file = compile_pdf(rendered_file)
        print(f"✓ PDF compilado com sucesso: {pdf_file}")


if __name__ == "__main__":
    main()
