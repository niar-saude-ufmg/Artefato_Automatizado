#!/usr/bin/env python3
"""
Preenchedor Automatizado de Templates LaTeX a partir de Payloads JSON
Projeto FIAR / CIIA UFMG - Meta 1 (Artefatos Automatizados)

Uso:
    python3 render_latex.py <template.tex> <payload.json> [--output saida.tex] [--compile] [--strict]
Exemplo:
    python3 render_latex.py latex/modelcard_template_pt.tex payloads/modelcard/modelcard_pt.json --compile
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any


_LATEX_REPLACEMENTS: dict[str, str] = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\textunderscore\allowbreak ",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
    "±": r"$\pm$",
    "≤": r"$\le$",
    "≥": r"$\ge$",
    "Δ": r"$\Delta$",
    "⚠": r"\faExclamationTriangle{}",
    "✦": r"$\blacklozenge$",
    "·": r"$\cdot$",
    "│": r"\textbar{}",
}
_LATEX_ESCAPE_RE = re.compile("|".join(re.escape(k) for k in _LATEX_REPLACEMENTS))

_RES_FLAT_RE = re.compile(
    r"^(?:metrica|metric)_(\d+)(?:_(?:nome|name|descricao|desc|description|resultado|result|ci|ic))?$"
)
_SUB_FLAT_RE = re.compile(
    r"^(?:subgrupo|group)_(\d+)(?:_(?:nome|name|categoria|category|metrica|metric|resultado|result|delta))?$"
)
_SENS_FLAT_RE = re.compile(
    r"^(?:sensivel_(\d+)_(?:campo|tipo|intencional|protecao)|(?:field|type|intentional|protection)_(\d+))$"
)
_GLOS_FLAT_RE = re.compile(r"^(?:termo|term|definicao|definition|fonte|source)_(\d+)$")
_REFL_FLAT_RE = re.compile(r"^(?:reflexao|reflection)_(\d+)$")

_OPTIONAL_EMPTY_DEFAULTS = (
    "resumo_processamento",
    "ferramentas_usadas",
    "integracao_fontes",
    "documento_descritivo",
    "trabalhos_futuros",
)


def escape_latex(val: Any) -> str:
    """Escapa caracteres especiais do LaTeX presentes nos valores do JSON."""
    if val is None:
        return ""
    text = str(val)

    # URLs completas usam \url{...} protegendo '#'
    if text.startswith("http://") or text.startswith("https://"):
        safe_url = text.replace("#", r"\#")
        return rf"\url{{{safe_url}}}"

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _LATEX_ESCAPE_RE.sub(lambda m: _LATEX_REPLACEMENTS[m.group(0)], text)
    text = text.replace("\n\n", r"\par\vspace{2pt}")
    text = text.replace("\n", r"\newline ")
    return text


def _first_present(d: dict[str, Any], keys: tuple[str, ...]) -> Any:
    """Retorna o primeiro valor não-nulo presente para as chaves informadas."""
    for key in keys:
        if key in d and d[key] is not None:
            return d[key]
    return None


def _collect_indices(d: dict[str, Any], pattern: re.Pattern[str]) -> list[int]:
    """Coleta e ordena índices numéricos encontrados nas chaves planas do dicionário."""
    indices: set[int] = set()
    for key in d:
        match = pattern.match(str(key))
        if match:
            for group in match.groups():
                if group is not None:
                    indices.add(int(group))
    return sorted(indices)


def _format_table_row(cells: list[Any]) -> str:
    """Formata uma linha LaTeX escapando cada célula e finalizando com \\hline."""
    return " & ".join(escape_latex(cell) for cell in cells) + r" \\ \hline"


def _empty_table_row(ncols: int) -> str:
    """Gera uma linha de fallback válida para tabelas sem registros."""
    return " & ".join(["-"] * ncols) + r" \\ \hline"


def build_dynamic_tables(d: dict[str, Any], lang: str = "pt") -> dict[str, Any]:
    """Gera o código LaTeX das linhas dinâmicas para todas as tabelas multi-linha.

    Suporta listas estruturadas e chaves planas indexadas (PT e EN), garantindo
    que nenhuma variável ``tabela_*`` fique sem substituição mesmo com lista vazia.
    """
    d = dict(d)
    norm_lang = "en" if str(lang or "pt").lower().startswith("en") else "pt"

    # 1. Tabela de Resultados Gerais (Model Card Seção 4.2, 4 colunas)
    res_raw = _first_present(d, ("resultados_gerais", "general_results", "metricas"))
    res_rows: list[dict[str, str]] = []
    if isinstance(res_raw, list):
        for item in res_raw:
            if isinstance(item, dict):
                res_rows.append({
                    "metrica": item.get("metrica") or item.get("nome") or item.get("metric") or item.get("name") or "-",
                    "descricao": item.get("descricao") or item.get("desc") or item.get("description") or "-",
                    "resultado": item.get("resultado") or item.get("result") or "-",
                    "ci": item.get("ci") or item.get("ic") or item.get("intervalo_confianca") or item.get("confidence_interval") or "-",
                })
    else:
        default_metric = "Metric" if norm_lang == "en" else "Métrica"
        for i in _collect_indices(d, _RES_FLAT_RE):
            nome = d.get(f"metrica_{i}_nome") or d.get(f"metric_{i}_name") or d.get(f"metrica_{i}") or d.get(f"metric_{i}")
            res = d.get(f"metrica_{i}_resultado") or d.get(f"metric_{i}_result")
            if not nome and not res:
                continue
            desc = d.get(f"metrica_{i}_descricao") or d.get(f"metric_{i}_desc") or d.get(f"metric_{i}_description") or d.get(f"metrica_{i}_description") or "-"
            ci = d.get(f"metrica_{i}_ci") or d.get(f"metric_{i}_ci") or d.get(f"metrica_{i}_ic") or "-"
            res_rows.append({
                "metrica": nome or f"{default_metric} {i}",
                "descricao": desc,
                "resultado": res or "-",
                "ci": ci,
            })

    d["tabela_resultados_gerais"] = (
        "\n".join(_format_table_row([r["metrica"], r["descricao"], r["resultado"], r["ci"]]) for r in res_rows)
        if res_rows
        else _empty_table_row(4)
    )

    # 2. Tabela de Desempenho por Subgrupo (Model Card Seção 4.3, 5 colunas)
    sub_raw = _first_present(d, ("desempenho_subgrupos", "subgroup_performance", "performance_subgroups", "subgrupos"))
    sub_rows: list[dict[str, str]] = []
    if isinstance(sub_raw, list):
        for item in sub_raw:
            if isinstance(item, dict):
                sub_rows.append({
                    "subgrupo": item.get("subgrupo") or item.get("nome") or item.get("group") or item.get("name") or "-",
                    "categoria": item.get("categoria") or item.get("category") or "-",
                    "metrica": item.get("metrica") or item.get("metric") or item.get("primary_metric") or "-",
                    "resultado": item.get("resultado") or item.get("result") or "-",
                    "delta": item.get("delta") or item.get("diff") or "-",
                })
    else:
        default_group = "Subgroup" if norm_lang == "en" else "Subgrupo"
        for i in _collect_indices(d, _SUB_FLAT_RE):
            nome = d.get(f"subgrupo_{i}_nome") or d.get(f"subgrupo_{i}") or d.get(f"group_{i}_name") or d.get(f"group_{i}")
            res = d.get(f"subgrupo_{i}_resultado") or d.get(f"group_{i}_result")
            if not nome and not res:
                continue
            cat = d.get(f"subgrupo_{i}_categoria") or d.get(f"group_{i}_category") or "-"
            met = d.get(f"subgrupo_{i}_metrica") or d.get(f"group_{i}_metric") or "-"
            delta = d.get(f"subgrupo_{i}_delta") or d.get(f"group_{i}_delta") or "-"
            sub_rows.append({
                "subgrupo": nome or f"{default_group} {i}",
                "categoria": cat,
                "metrica": met,
                "resultado": res or "-",
                "delta": delta,
            })

    d["tabela_desempenho_subgrupos"] = (
        "\n".join(_format_table_row([r["subgrupo"], r["categoria"], r["metrica"], r["resultado"], r["delta"]]) for r in sub_rows)
        if sub_rows
        else _empty_table_row(5)
    )

    # 3. Tabela de Campos com Dados Sensíveis (Data Card Seção 3.2, 4 colunas)
    sens_raw = _first_present(d, ("campos_sensiveis", "sensitive_fields"))
    sens_rows: list[dict[str, str]] = []
    if isinstance(sens_raw, list):
        for item in sens_raw:
            if isinstance(item, dict):
                sens_rows.append({
                    "campo": item.get("campo") or item.get("field") or item.get("name") or "-",
                    "tipo": item.get("tipo") or item.get("type") or "-",
                    "intencional": item.get("intencional") or item.get("intentional") or "-",
                    "protecao": item.get("protecao") or item.get("protection") or item.get("measure") or "-",
                })
    else:
        for i in _collect_indices(d, _SENS_FLAT_RE):
            campo = d.get(f"sensivel_{i}_campo") or d.get(f"field_{i}")
            if not campo:
                continue
            tipo = d.get(f"sensivel_{i}_tipo") or d.get(f"type_{i}") or "-"
            inten = d.get(f"sensivel_{i}_intencional") or d.get(f"intentional_{i}") or "-"
            prot = d.get(f"sensivel_{i}_protecao") or d.get(f"protection_{i}") or "-"
            sens_rows.append({
                "campo": campo,
                "tipo": tipo,
                "intencional": inten,
                "protecao": prot,
            })

    d["tabela_campos_sensiveis"] = (
        "\n".join(_format_table_row([r["campo"], r["tipo"], r["intencional"], r["protecao"]]) for r in sens_rows)
        if sens_rows
        else _empty_table_row(4)
    )

    # 4. Tabela de Glossário e Termos de Arte (Data Card Seção 8, 3 colunas)
    glos_raw = _first_present(d, ("glossario", "glossary"))
    glos_rows: list[dict[str, str]] = []
    if isinstance(glos_raw, list):
        for item in glos_raw:
            if isinstance(item, dict):
                glos_rows.append({
                    "termo": item.get("termo") or item.get("term") or "-",
                    "definicao": item.get("definicao") or item.get("definition") or "-",
                    "fonte": item.get("fonte") or item.get("source") or item.get("reference") or "-",
                })
    else:
        for i in _collect_indices(d, _GLOS_FLAT_RE):
            termo = d.get(f"termo_{i}") or d.get(f"term_{i}")
            if not termo:
                continue
            defin = d.get(f"definicao_{i}") or d.get(f"definition_{i}") or "-"
            fonte = d.get(f"fonte_{i}") or d.get(f"source_{i}") or "-"
            glos_rows.append({
                "termo": termo,
                "definicao": defin,
                "fonte": fonte,
            })

    d["tabela_glossario"] = (
        "\n".join(_format_table_row([r["termo"], r["definicao"], r["fonte"]]) for r in glos_rows)
        if glos_rows
        else _empty_table_row(3)
    )

    # 5. Tabela de Reflexões sobre os Dados (Data Card Seção 9, 2 colunas)
    obs_prefix = "Observation" if norm_lang == "en" else "Observação"
    refl_raw = _first_present(d, ("reflexoes", "reflections"))
    refl_rows: list[dict[str, str]] = []
    if isinstance(refl_raw, list):
        for idx, item in enumerate(refl_raw, start=1):
            if isinstance(item, dict):
                label = (
                    item.get("titulo")
                    or item.get("title")
                    or item.get("label")
                    or item.get("rotulo")
                    or f"{obs_prefix} {idx}"
                )
                text = (
                    item.get("texto")
                    or item.get("text")
                    or item.get("observacao")
                    or item.get("observation")
                    or item.get("descricao")
                    or item.get("description")
                    or "-"
                )
            else:
                label = f"{obs_prefix} {idx}"
                text = str(item) if item is not None else "-"
            refl_rows.append({"titulo": label, "texto": text})
    else:
        for pos, i in enumerate(_collect_indices(d, _REFL_FLAT_RE), start=1):
            text = d.get(f"reflexao_{i}") or d.get(f"reflection_{i}")
            if not text:
                continue
            refl_rows.append({"titulo": f"{obs_prefix} {pos}", "texto": str(text)})

    d["tabela_reflexoes"] = (
        "\n".join(_format_table_row([r["titulo"], r["texto"]]) for r in refl_rows)
        if refl_rows
        else _empty_table_row(2)
    )

    # Retrocompatibilidade de chaves indexadas individuais
    for idx, r in enumerate(res_rows, start=1):
        d.setdefault(f"metrica_{idx}_nome", r["metrica"])
        d.setdefault(f"metrica_{idx}_descricao", r["descricao"])
        d.setdefault(f"metrica_{idx}_resultado", r["resultado"])
        d.setdefault(f"metrica_{idx}_ci", r["ci"])

    for idx, r in enumerate(sub_rows, start=1):
        d.setdefault(f"subgrupo_{idx}_nome", r["subgrupo"])
        d.setdefault(f"subgrupo_{idx}_categoria", r["categoria"])
        d.setdefault(f"subgrupo_{idx}_metrica", r["metrica"])
        d.setdefault(f"subgrupo_{idx}_resultado", r["resultado"])
        d.setdefault(f"subgrupo_{idx}_delta", r["delta"])

    for idx, r in enumerate(sens_rows, start=1):
        d.setdefault(f"sensivel_{idx}_campo", r["campo"])
        d.setdefault(f"sensivel_{idx}_tipo", r["tipo"])
        d.setdefault(f"sensivel_{idx}_intencional", r["intencional"])
        d.setdefault(f"sensivel_{idx}_protecao", r["protecao"])

    for idx, r in enumerate(glos_rows, start=1):
        d.setdefault(f"termo_{idx}", r["termo"])
        d.setdefault(f"definicao_{idx}", r["definicao"])
        d.setdefault(f"fonte_{idx}", r["fonte"])

    for idx, r in enumerate(refl_rows, start=1):
        d.setdefault(f"reflexao_{idx}", r["texto"])

    return d


def normalize_payload(data: dict[str, Any], lang: str = "pt") -> dict[str, Any]:
    """Garante compatibilidade, sincronização de versão e montagem dinâmica de tabelas."""
    d = dict(data)
    d = build_dynamic_tables(d, lang=lang)

    versao_val = d.get("versao") or d.get("versao_atual") or d.get("versao_card") or "1.0.0"
    for key in ("versao", "versao_atual", "versao_card"):
        if not d.get(key):
            d[key] = versao_val

    for optional_key in _OPTIONAL_EMPTY_DEFAULTS:
        d.setdefault(optional_key, "-")

    return d


def render_latex_template(
    template_path: Path,
    payload: dict[str, Any] | Path | str,
    output_tex_path: Path,
    lang: str | None = None,
) -> tuple[Path, list[str]]:
    """Injeta os valores do payload nas variáveis \\var{...} do template LaTeX."""
    template_path = Path(template_path)
    output_tex_path = Path(output_tex_path)

    if isinstance(payload, (str, Path)):
        raw_payload = json.loads(Path(payload).read_text(encoding="utf-8"))
    else:
        raw_payload = payload

    resolved_lang = lang if lang is not None else ("en" if "_en" in template_path.name.lower() else "pt")
    normalized = normalize_payload(raw_payload, lang=resolved_lang)
    tex_content = template_path.read_text(encoding="utf-8")

    unmatched_keys: list[str] = []

    def replace_var(match: re.Match[str]) -> str:
        raw_key = match.group(1)
        norm_key = raw_key.replace(r"\_", "_")
        if norm_key in normalized:
            if norm_key.startswith("tabela_") or norm_key.startswith("linhas_"):
                return str(normalized[norm_key])
            return escape_latex(normalized[norm_key])
        unmatched_keys.append(norm_key)
        return match.group(0)

    filled = re.sub(r"\\var\{([a-zA-Z0-9_\\]+)\}", replace_var, tex_content)

    output_tex_path.parent.mkdir(parents=True, exist_ok=True)
    output_tex_path.write_text(filled, encoding="utf-8")
    return output_tex_path, sorted(set(unmatched_keys))


def compile_latex_to_pdf(tex_path: Path, out_pdf_dir: Path | None = None) -> Path:
    """Compila o arquivo LaTeX diretamente para PDF via pdflatex com duas passagens."""
    tex_path = Path(tex_path)
    out_dir = Path(out_pdf_dir) if out_pdf_dir is not None else tex_path.parent
    pdflatex_bin = shutil.which("pdflatex")
    if not pdflatex_bin:
        raise FileNotFoundError(
            "pdflatex não encontrado no sistema.\n"
            "Instale o pacote texlive:\n"
            "  - Arch Linux: sudo pacman -S texlive-basic texlive-latexextra texlive-fontsrecommended\n"
            "  - Ubuntu/Debian: sudo apt install texlive-latex-base texlive-latex-extra texlive-fonts-recommended"
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        pdflatex_bin,
        "-interaction=nonstopmode",
        f"-output-directory={out_dir}",
        str(tex_path),
    ]

    for _ in range(2):
        res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if res.returncode != 0:
            err_snippet = res.stdout[-800:] if res.stdout else res.stderr[-800:] or "Erro desconhecido"
            raise RuntimeError(f"Falha na compilação do LaTeX ({tex_path.name}):\n{err_snippet}")

    for ext in ("aux", "log", "out"):
        aux_file = out_dir / f"{tex_path.stem}.{ext}"
        if aux_file.exists():
            aux_file.unlink()

    pdf_file = out_dir / f"{tex_path.stem}.pdf"
    if not pdf_file.exists():
        raise FileNotFoundError(f"Arquivo PDF não foi gerado em: {pdf_file}")
    return pdf_file


compile_pdf = compile_latex_to_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="Preenche template LaTeX com payload JSON.")
    parser.add_argument("template", help="Caminho do arquivo template .tex.")
    parser.add_argument("payload", help="Caminho do arquivo payload .json.")
    parser.add_argument("--output", "-o", help="Caminho do arquivo .tex de saída preenchido.")
    parser.add_argument("--compile", "-c", action="store_true", help="Compilar automaticamente para PDF.")
    parser.add_argument("--strict", action="store_true", help="Falhar com código != 0 se houver variáveis não substituídas.")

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
        print(f"⚠ Aviso: {len(missing)} variáveis não encontradas no payload: {missing}")
        if args.strict:
            sys.exit(1)
    else:
        print("✓ Todos os campos do template foram mapeados e preenchidos com sucesso!")

    if args.compile:
        pdf_file = compile_latex_to_pdf(rendered_file)
        print(f"✓ PDF compilado com sucesso: {pdf_file}")


if __name__ == "__main__":
    main()
