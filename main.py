import json
from pathlib import Path
import shutil
import subprocess
import sys
from docxtpl import DocxTemplate


def normalize_payload(data: dict) -> dict:
    """Garante compatibilidade caso campos sejam passados como listas ou chaves planas."""
    d = dict(data)

    # Suporte a campos_sensiveis como lista (DataCard)
    if "campos_sensiveis" in d and isinstance(d["campos_sensiveis"], list):
        for idx in range(1, 5):
            item = d["campos_sensiveis"][idx - 1] if idx - 1 < len(d["campos_sensiveis"]) else {}
            d.setdefault(f"sensivel_{idx}_campo", item.get("campo", "-"))
            d.setdefault(f"sensivel_{idx}_tipo", item.get("tipo", "-"))
            d.setdefault(f"sensivel_{idx}_intencional", item.get("intencional", "-"))
            d.setdefault(f"sensivel_{idx}_protecao", item.get("protecao", "-"))

    # Suporte a glossario como lista (DataCard)
    if "glossario" in d and isinstance(d["glossario"], list):
        for idx in range(1, 4):
            item = d["glossario"][idx - 1] if idx - 1 < len(d["glossario"]) else {}
            d.setdefault(f"termo_{idx}", item.get("termo", "-"))
            d.setdefault(f"definicao_{idx}", item.get("definicao", "-"))
            d.setdefault(f"fonte_{idx}", item.get("fonte", "-"))

    # Sincroniza versao e versao_atual / versao_card
    versao_val = d.get("versao") or d.get("versao_atual") or d.get("versao_card") or "1.0.0"
    d.setdefault("versao", versao_val)
    d.setdefault("versao_atual", versao_val)
    d.setdefault("versao_card", versao_val)

    return d


def find_libreoffice() -> str | None:
    """Localiza o binário do LibreOffice/soffice no PATH ou em diretórios padrão."""
    for binary in ["libreoffice", "soffice"]:
        found = shutil.which(binary)
        if found:
            return found

    common_paths = [
        Path("/usr/bin/libreoffice"),
        Path("/usr/bin/soffice"),
        Path("/usr/local/bin/libreoffice"),
        Path("/usr/local/bin/soffice"),
        Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
    ]
    for p in common_paths:
        if p.exists():
            return str(p)

    return None


def render_docx(template_path: str | Path, data: dict, output_docx_path: str | Path) -> Path:
    template = Path(template_path)
    output = Path(output_docx_path)
    output.parent.mkdir(parents=True, exist_ok=True)

    doc = DocxTemplate(template)
    payload_ajustado = normalize_payload(data)
    doc.render(payload_ajustado)
    doc.save(output)
    return output


def docx_to_pdf(docx_path: str | Path, out_pdf_dir: str | Path | None = None) -> Path:
    lo_bin = find_libreoffice()
    if not lo_bin:
        raise FileNotFoundError(
            "LibreOffice não encontrado no sistema.\n"
            "Instale o pacote com:\n"
            "  - Arch Linux: sudo pacman -S libreoffice-fresh\n"
            "  - Ubuntu/Debian: sudo apt install libreoffice"
        )

    docx = Path(docx_path).resolve()
    out = Path(out_pdf_dir).resolve() if out_pdf_dir else docx.parent
    out.mkdir(parents=True, exist_ok=True)

    cmd = [
        lo_bin,
        "--headless",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out),
        str(docx),
    ]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Falha na conversão para PDF: {res.stderr.strip()}")

    pdf_file = out / f"{docx.stem}.pdf"
    if not pdf_file.exists():
        raise FileNotFoundError(f"Arquivo PDF não foi gerado em: {pdf_file}")

    return pdf_file


def resolve_artifact_paths(template_path: Path, payload: dict, base_out: Path = Path("output")) -> tuple[Path, Path]:
    """Define automaticamente a pasta de destino organizada por formato e tipo."""
    if "modelcard" in template_path.name.lower() or "nome_modelo" in payload:
        artifact_type = "modelcard"
    else:
        artifact_type = "datacard"

    lang = "en" if "_en" in template_path.name.lower() else "pt"
    file_stem = f"{artifact_type}_{lang}"

    docx_path = base_out / "docx" / artifact_type / f"{file_stem}.docx"
    pdf_dir = base_out / "pdf" / artifact_type
    return docx_path, pdf_dir


def generate_artifact(template_path: str | Path, payload: dict, base_out: Path = Path("output")) -> dict[str, Path]:
    template = Path(template_path)
    docx_file, pdf_dir = resolve_artifact_paths(template, payload, base_out)

    render_docx(template, payload, docx_file)
    artifacts = {"docx": docx_file}

    if find_libreoffice():
        pdf_file = docx_to_pdf(docx_file, pdf_dir)
        artifacts["pdf"] = pdf_file

    return artifacts


def run_pipeline_for_json(json_file: Path, templates_dir: Path, output_dir: Path):
    payload = json.loads(json_file.read_text(encoding="utf-8"))
    is_model = "modelcard" in json_file.name.lower() or "nome_modelo" in payload
    is_en = "_en" in json_file.name.lower()

    if is_model:
        template = templates_dir / ("modelcard_template_en.docx" if is_en else "modelcard_template_pt.docx")
    else:
        template = templates_dir / ("datacard_template_en.docx" if is_en else "datacard_template_pt.docx")

    files = generate_artifact(template, payload, output_dir)
    print(f"Gerado com sucesso a partir de '{json_file}':")
    for fmt, path in files.items():
        print(f" - [{fmt.upper()}] {path}")


if __name__ == "__main__":
    templates_dir = Path("templates")
    output_dir = Path("output")
    payloads_dir = Path("payloads")

    # Opção para gerar todos de uma vez: python gerar_artefato.py --all
    if len(sys.argv) > 1 and sys.argv[1] == "--all":
        all_json = sorted(payloads_dir.glob("*/*.json"))
        for jf in all_json:
            run_pipeline_for_json(jf, templates_dir, output_dir)
        sys.exit(0)

    # Execução para um arquivo específico ou padrão
    if len(sys.argv) > 1 and sys.argv[1].endswith(".json"):
        json_path = Path(sys.argv[1])
    else:
        json_path = payloads_dir / "datacard" / "datacard_pt.json"

    if not json_path.exists():
        sys.exit(f"Arquivo de dados não encontrado: {json_path}")

    run_pipeline_for_json(json_path, templates_dir, output_dir)
