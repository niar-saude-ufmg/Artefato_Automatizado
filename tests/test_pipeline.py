import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from render_latex import (  # noqa: E402
    build_dynamic_tables,
    compile_latex_to_pdf,
    escape_latex,
    normalize_payload,
    render_latex_template,
)


class TestEscapeLatex(unittest.TestCase):
    def test_none_returns_empty(self):
        self.assertEqual(escape_latex(None), "")

    def test_special_characters(self):
        raw = r"a_b & c% $1 #2 {x} ~ ^ < > \done"
        escaped = escape_latex(raw)
        self.assertIn(r"a\textunderscore\allowbreak b", escaped)
        self.assertIn(r"\&", escaped)
        self.assertIn(r"\%", escaped)
        self.assertIn(r"\$1", escaped)
        self.assertIn(r"\#2", escaped)
        self.assertIn(r"\{x\}", escaped)
        self.assertIn(r"\textasciitilde{}", escaped)
        self.assertIn(r"\textasciicircum{}", escaped)
        self.assertIn(r"\textless{}", escaped)
        self.assertIn(r"\textgreater{}", escaped)
        self.assertIn(r"\textbackslash{}done", escaped)
        # Garante que \textbackslash{} não teve suas chaves re-escapadas
        self.assertNotIn(r"\textbackslash\{\}", escaped)

    def test_urls_with_hash(self):
        url = "https://example.org/docs?v=1.0#section-2"
        self.assertEqual(escape_latex(url), r"\url{https://example.org/docs?v=1.0\#section-2}")

        http_url = "http://example.org/path#top"
        self.assertEqual(escape_latex(http_url), r"\url{http://example.org/path\#top}")

    def test_unicode_math_and_symbols(self):
        escaped = escape_latex("± ≤ ≥ Δ ⚠ ✦ · │")
        self.assertEqual(
            escaped,
            r"$\pm$ $\le$ $\ge$ $\Delta$ \faExclamationTriangle{} $\blacklozenge$ $\cdot$ \textbar{}",
        )

    def test_newlines(self):
        escaped = escape_latex("linha 1\nlinha 2\n\nparagrafo 2\r\nlinha 3")
        self.assertEqual(escaped, r"linha 1\newline linha 2\par\vspace{2pt}paragrafo 2\newline linha 3")


class TestBuildDynamicTables(unittest.TestCase):
    def test_structured_lists(self):
        data = {
            "resultados_gerais": [
                {"metrica": "AUROC", "descricao": "ROC", "resultado": "0.95", "ci": "[0.93, 0.97]"}
            ],
            "desempenho_subgrupos": [
                {"subgrupo": "Sexo", "categoria": "F", "metrica": "AUROC", "resultado": "0.94", "delta": "-0.01"}
            ],
            "campos_sensiveis": [
                {"campo": "cpf_hash", "tipo": "ID", "intencional": "Sim", "protecao": "SHA-256"}
            ],
            "glossario": [
                {"termo": "LGPD", "definicao": "Lei Geral de Proteção de Dados", "fonte": "Brasil"}
            ],
            "reflexoes": [
                "Primeira observação.",
                {"titulo": "Nota Especial", "texto": "Segunda observação."},
            ],
        }
        out = build_dynamic_tables(data, lang="pt")
        self.assertIn(r"AUROC & ROC & 0.95 & [0.93, 0.97] \\ \hline", out["tabela_resultados_gerais"])
        self.assertIn(r"Sexo & F & AUROC & 0.94 & -0.01 \\ \hline", out["tabela_desempenho_subgrupos"])
        self.assertIn(
            r"cpf\textunderscore\allowbreak hash & ID & Sim & SHA-256 \\ \hline",
            out["tabela_campos_sensiveis"],
        )
        self.assertIn(r"LGPD & Lei Geral de Proteção de Dados & Brasil \\ \hline", out["tabela_glossario"])
        self.assertIn(r"Observação 1 & Primeira observação. \\ \hline", out["tabela_reflexoes"])
        self.assertIn(r"Nota Especial & Segunda observação. \\ \hline", out["tabela_reflexoes"])

    def test_pt_flat_fallback_keys(self):
        data = {
            "metrica_1_nome": "F1",
            "metrica_1_descricao": "Harmonic mean",
            "metrica_1_resultado": "0.88",
            "metrica_1_ci": "[0.85, 0.91]",
            "subgrupo_1_nome": "Idade",
            "subgrupo_1_categoria": "60+",
            "subgrupo_1_metrica": "F1",
            "subgrupo_1_resultado": "0.87",
            "subgrupo_1_delta": "-0.01",
            "sensivel_1_campo": "idade",
            "sensivel_1_tipo": "Demográfico",
            "sensivel_1_intencional": "Sim",
            "sensivel_1_protecao": "Faixas",
            "termo_1": "AUC",
            "definicao_1": "Area Under Curve",
            "fonte_1": "Literatura",
            "reflexao_1": "Texto PT 1",
            "reflexao_2": "Texto PT 2",
        }
        out = build_dynamic_tables(data, lang="pt")
        self.assertIn(r"F1 & Harmonic mean & 0.88 & [0.85, 0.91] \\ \hline", out["tabela_resultados_gerais"])
        self.assertIn(r"Idade & 60+ & F1 & 0.87 & -0.01 \\ \hline", out["tabela_desempenho_subgrupos"])
        self.assertIn(r"idade & Demográfico & Sim & Faixas \\ \hline", out["tabela_campos_sensiveis"])
        self.assertIn(r"AUC & Area Under Curve & Literatura \\ \hline", out["tabela_glossario"])
        self.assertIn(r"Observação 1 & Texto PT 1 \\ \hline", out["tabela_reflexoes"])
        self.assertIn(r"Observação 2 & Texto PT 2 \\ \hline", out["tabela_reflexoes"])

    def test_en_flat_fallback_keys(self):
        data = {
            "metric_1_name": "AUROC",
            "metric_1_desc": "Discrimination",
            "metric_1_result": "0.91",
            "metric_1_ci": "[0.89, 0.93]",
            "metric_2_name": "Brier",
            "metric_2_desc": "Calibration",
            "metric_2_result": "0.07",
            "metric_2_ci": "[0.06, 0.08]",
            "group_1_name": "Sex",
            "group_1_category": "Female",
            "group_1_metric": "AUROC",
            "group_1_result": "0.92",
            "group_1_delta": "+0.01",
            "field_1": "patient_id",
            "type_1": "Identifier",
            "intentional_1": "Yes",
            "protection_1": "SHA-256",
            "term_1": "MACE",
            "definition_1": "Major Adverse Cardiac Events",
            "source_1": "AHA",
            "reflection_1": "English note 1",
            "reflection_2": "English note 2",
        }
        out = build_dynamic_tables(data, lang="en")
        self.assertEqual(len(out["tabela_resultados_gerais"].splitlines()), 2)
        self.assertIn(r"AUROC & Discrimination & 0.91 & [0.89, 0.93] \\ \hline", out["tabela_resultados_gerais"])
        self.assertIn(r"Brier & Calibration & 0.07 & [0.06, 0.08] \\ \hline", out["tabela_resultados_gerais"])
        self.assertIn(r"Sex & Female & AUROC & 0.92 & +0.01 \\ \hline", out["tabela_desempenho_subgrupos"])
        self.assertIn(
            r"patient\textunderscore\allowbreak id & Identifier & Yes & SHA-256 \\ \hline",
            out["tabela_campos_sensiveis"],
        )
        self.assertIn(r"MACE & Major Adverse Cardiac Events & AHA \\ \hline", out["tabela_glossario"])
        self.assertIn(r"Observation 1 & English note 1 \\ \hline", out["tabela_reflexoes"])
        self.assertIn(r"Observation 2 & English note 2 \\ \hline", out["tabela_reflexoes"])

    def test_empty_and_missing_tables_produce_valid_fallback(self):
        out = build_dynamic_tables(
            {
                "resultados_gerais": [],
                "desempenho_subgrupos": [],
                "campos_sensiveis": [],
                "glossario": [],
                "reflexoes": [],
            },
            lang="pt",
        )
        self.assertEqual(out["tabela_resultados_gerais"], r"- & - & - & - \\ \hline")
        self.assertEqual(out["tabela_desempenho_subgrupos"], r"- & - & - & - & - \\ \hline")
        self.assertEqual(out["tabela_campos_sensiveis"], r"- & - & - & - \\ \hline")
        self.assertEqual(out["tabela_glossario"], r"- & - & - \\ \hline")
        self.assertEqual(out["tabela_reflexoes"], r"- & - \\ \hline")

        out_missing = build_dynamic_tables({}, lang="en")
        for key in (
            "tabela_resultados_gerais",
            "tabela_desempenho_subgrupos",
            "tabela_campos_sensiveis",
            "tabela_glossario",
            "tabela_reflexoes",
        ):
            self.assertIn(key, out_missing)
            self.assertNotIn(r"\var{", out_missing[key])
            self.assertTrue(out_missing[key].endswith(r"\\ \hline"))

    def test_normalize_payload_no_fabricated_prose_defaults(self):
        norm = normalize_payload({"versao": "2.0.0"}, lang="pt")
        self.assertEqual(norm["versao"], "2.0.0")
        self.assertEqual(norm["versao_atual"], "2.0.0")
        self.assertEqual(norm["versao_card"], "2.0.0")
        for key in (
            "resumo_processamento",
            "ferramentas_usadas",
            "integracao_fontes",
            "documento_descritivo",
            "trabalhos_futuros",
        ):
            self.assertEqual(norm[key], "-")


class TestPayloadRenderingAndCompilation(unittest.TestCase):
    TEMPLATE_CASES = [
        ("latex/datacard_template_pt.tex", "payloads/datacard/datacard.json", "pt"),
        ("latex/datacard_template_en.tex", "payloads/datacard/datacard.json", "en"),
        ("latex/modelcard_template_pt.tex", "payloads/modelcard/modelcard.json", "pt"),
        ("latex/modelcard_template_en.tex", "payloads/modelcard/modelcard.json", "en"),
    ]

    def test_all_payloads_render_with_zero_unmatched_vars(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            for tpl_rel, json_rel, lang in self.TEMPLATE_CASES:
                with self.subTest(payload=json_rel, lang=lang):
                    tpl_path = ROOT_DIR / tpl_rel
                    json_path = ROOT_DIR / json_rel
                    out_tex = tmp_path / f"{json_path.stem}_{lang}.tex"
                    rendered_path, missing = render_latex_template(tpl_path, json_path, out_tex, lang=lang)
                    self.assertEqual(missing, [], f"Variáveis não mapeadas em {json_rel} ({lang}): {missing}")
                    content = rendered_path.read_text(encoding="utf-8")
                    self.assertIsNone(
                        re.search(r"\\var\{", content),
                        f"Restou \\var{{...}} no arquivo renderizado {rendered_path}",
                    )

    def test_empty_tables_compile_cleanly_in_pdflatex(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            base_dc = json.loads((ROOT_DIR / "payloads/datacard/datacard.json").read_text(encoding="utf-8"))
            base_dc["campos_sensiveis"] = []
            base_dc["glossario"] = []
            base_dc["reflexoes"] = []
            out_tex = tmp_path / "empty_dc.tex"
            rendered, missing = render_latex_template(
                ROOT_DIR / "latex/datacard_template_pt.tex", base_dc, out_tex, lang="pt"
            )
            self.assertEqual(missing, [])
            pdf = compile_latex_to_pdf(rendered, tmp_path)
            self.assertTrue(pdf.exists() and pdf.stat().st_size > 0)

    def test_cli_lang_options(self):
        cases = [
            (
                ["payloads/datacard/datacard.json", "--lang", "pt", "--no-pdf", "--strict"],
                ["tex/datacard/datacard_pt.tex"],
                ["tex/datacard/datacard_en.tex"],
            ),
            (
                ["payloads/datacard/datacard.json", "--lang", "en", "--no-pdf", "--strict"],
                ["tex/datacard/datacard_en.tex"],
                ["tex/datacard/datacard_pt.tex"],
            ),
            (
                ["payloads/modelcard/modelcard.json", "--lang", "both", "--no-pdf", "--strict"],
                ["tex/modelcard/modelcard_pt.tex", "tex/modelcard/modelcard_en.tex"],
                [],
            ),
            (
                ["--no-pdf", "--strict"],
                ["tex/datacard/datacard_pt.tex", "tex/datacard/datacard_en.tex"],
                [],
            ),
        ]
        for extra_args, expected_files, absent_files in cases:
            with self.subTest(args=extra_args):
                with tempfile.TemporaryDirectory() as tmpdir:
                    res = subprocess.run(
                        [sys.executable, "main.py", *extra_args, "--output-dir", tmpdir],
                        cwd=ROOT_DIR,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(res.returncode, 0, f"main.py {extra_args} falhou:\n{res.stdout}\n{res.stderr}")
                    for rel in expected_files:
                        p = Path(tmpdir) / rel
                        self.assertTrue(p.exists() and p.stat().st_size > 0, f"Esperado não encontrado: {rel}")
                        self.assertIsNone(re.search(r"\\var\{", p.read_text(encoding="utf-8")))
                    for rel in absent_files:
                        self.assertFalse((Path(tmpdir) / rel).exists(), f"Não deveria ter sido gerado: {rel}")

    def test_end_to_end_main_all_strict(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            res = subprocess.run(
                [sys.executable, "main.py", "--all", "--strict", "--output-dir", tmpdir],
                cwd=ROOT_DIR,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"main.py --all --strict falhou:\n{res.stdout}\n{res.stderr}")
            for expected_tex in (
                Path(tmpdir) / "tex/datacard/datacard_pt.tex",
                Path(tmpdir) / "tex/datacard/datacard_en.tex",
                Path(tmpdir) / "tex/modelcard/modelcard_pt.tex",
                Path(tmpdir) / "tex/modelcard/modelcard_en.tex",
            ):
                self.assertTrue(expected_tex.exists() and expected_tex.stat().st_size > 0)
                self.assertIsNone(re.search(r"\\var\{", expected_tex.read_text(encoding="utf-8")))
            for expected_pdf in (
                Path(tmpdir) / "pdf/datacard/datacard_pt.pdf",
                Path(tmpdir) / "pdf/datacard/datacard_en.pdf",
                Path(tmpdir) / "pdf/modelcard/modelcard_pt.pdf",
                Path(tmpdir) / "pdf/modelcard/modelcard_en.pdf",
            ):
                self.assertTrue(expected_pdf.exists() and expected_pdf.stat().st_size > 0)


if __name__ == "__main__":
    unittest.main()
