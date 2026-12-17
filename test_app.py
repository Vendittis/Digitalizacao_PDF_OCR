"""Testes da lógica de pastas e nomes (sem OCR e sem abrir janela). Rodar: python test_app.py"""

import tempfile
from pathlib import Path

from app import caminho_livre, pasta_livre

with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    assert pasta_livre(base, "Contratos") == base / "Contratos"
    (base / "Contratos").mkdir()
    assert pasta_livre(base, "Contratos") == base / "Contratos (2)"  # nunca reaproveita pasta existente

    pdf = Path("origem") / "contrato.pdf"
    assert caminho_livre(pdf, "", ".docx", base) == base / "contrato.docx"  # vai para a pasta escolhida
    (base / "contrato.docx").touch()
    assert caminho_livre(pdf, "", ".docx", base) == base / "contrato (2).docx"  # nunca sobrescreve
    assert caminho_livre(pdf, " - pesquisavel", ".pdf", base) == base / "contrato - pesquisavel.pdf"
print("OK")
