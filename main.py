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
import sys
from typing import Any

from render_latex import compile_latex_to_pdf, render_latex_template


def resolve_artifact_paths(
    template_path: Path, payload: dict[str, Any], base_out: Path = Path("output")
) -> tuple[Path, Path]:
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


def generate_artifact(
    template_path: str | Path,
    payload: dict[str, Any],
    base_out: Path = Path("output"),
    compile_pdf: bool = True,
) -> tuple[dict[str, Path], list[str]]:
    """Gera o código LaTeX preenchido e opcionalmente compila para PDF."""
    template = Path(template_path)
    tex_file, pdf_dir = resolve_artifact_paths(template, payload, base_out)
    lang = "en" if "_en" in template.name.lower() else "pt"

    _, missing = render_latex_template(template, payload, tex_file, lang=lang)
    outputs: dict[str, Path] = {"tex": tex_file}

    if compile_pdf:
        pdf_file = compile_latex_to_pdf(tex_file, pdf_dir)
        outputs["pdf"] = pdf_file

    return outputs, missing


def resolve_target_langs(
    json_file: Path,
    langs: list[str] | tuple[str, ...] | str | None = None,
) -> list[str]:
    """Determina os idiomas alvo com base no argumento explícito ou no nome do arquivo JSON."""
    if langs is None:
        stem = json_file.stem.lower()
        if stem.endswith("_en"):
            return ["en"]
        if stem.endswith("_pt"):
            return ["pt"]
        return ["pt", "en"]
    if isinstance(langs, str):
        return ["pt", "en"] if langs == "both" else [langs]
    return list(langs)


def run_pipeline_for_json(
    json_file: Path,
    latex_templates_dir: Path,
    output_dir: Path,
    compile_pdf: bool = True,
    langs: list[str] | tuple[str, ...] | str | None = None,
) -> list[str]:
    """Executa o pipeline para um arquivo JSON nos idiomas solicitados e retorna variáveis não mapeadas."""
    payload = json.loads(json_file.read_text(encoding="utf-8"))
    is_model = "modelcard" in json_file.name.lower() or "nome_modelo" in payload
    prefix = "modelcard" if is_model else "datacard"
    target_langs = resolve_target_langs(json_file, langs)

    all_missing: set[str] = set()
    for lang in target_langs:
        template = latex_templates_dir / f"{prefix}_template_{lang}.tex"
        if not template.exists():
            raise FileNotFoundError(f"Template LaTeX não encontrado em: {template}")

        files, missing = generate_artifact(template, payload, output_dir, compile_pdf=compile_pdf)
        print(f"Gerado com sucesso a partir de '{json_file}' ({lang.upper()}):")
        for fmt, path in files.items():
            print(f" - [{fmt.upper()}] {path}")

        if missing:
            print(f"⚠ Aviso ({lang.upper()}): {len(missing)} variáveis não encontradas no payload: {missing}")
            all_missing.update(missing)

    return sorted(all_missing)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pipeline de Geração de Model Cards e Data Cards via LaTeX/PDF."
    )
    parser.add_argument("payload", nargs="?", help="Caminho do arquivo de dados .json.")
    parser.add_argument("--all", action="store_true", help="Gera todos os artefatos a partir de payloads/.")
    parser.add_argument(
        "--lang",
        choices=["pt", "en", "both"],
        default=None,
        help="Idioma de saída: pt, en ou both (padrão: auto-detecta pelo sufixo _pt/_en ou gera ambos).",
    )
    parser.add_argument("--templates-dir", default="latex", help="Diretório dos templates LaTeX (padrão: latex).")
    parser.add_argument("--output-dir", default="output", help="Diretório de saída (padrão: output).")
    parser.add_argument("--no-pdf", action="store_true", help="Gera apenas os arquivos .tex sem compilar PDF.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Falha com código de saída diferente de zero se alguma variável \\var{...} permanecer sem substituição.",
    )

    args = parser.parse_args()

    latex_dir = Path(args.templates_dir)
    out_dir = Path(args.output_dir)
    payloads_dir = Path("payloads")
    compile_pdf = not args.no_pdf

    if args.lang is None:
        target_langs = None
    elif args.lang == "both":
        target_langs = ["pt", "en"]
    else:
        target_langs = [args.lang]

    if args.all:
        all_json = sorted(payloads_dir.glob("*/*.json"))
        if not all_json:
            sys.exit(f"Nenhum arquivo JSON encontrado em: {payloads_dir}")

        any_missing = False
        for jf in all_json:
            missing = run_pipeline_for_json(
                jf, latex_dir, out_dir, compile_pdf=compile_pdf, langs=target_langs
            )
            if missing:
                any_missing = True

        if args.strict and any_missing:
            sys.exit("Erro (--strict): variáveis \\var{...} permaneceram sem substituição.")
        sys.exit(0)

    json_path = Path(args.payload) if args.payload else payloads_dir / "datacard" / "datacard.json"
    if not json_path.exists():
        sys.exit(f"Arquivo de dados não encontrado: {json_path}")

    missing = run_pipeline_for_json(
        json_path, latex_dir, out_dir, compile_pdf=compile_pdf, langs=target_langs
    )
    if args.strict and missing:
        sys.exit("Erro (--strict): variáveis \\var{...} permaneceram sem substituição.")


if __name__ == "__main__":
    main()
