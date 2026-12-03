# -*- coding: utf-8 -*-
"""Geração do .xlsx com as 5 abas, cores por classificação, filtro e cabeçalho congelado."""
from __future__ import annotations

from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

FONTE = "Arial"
CORES = {"VERDE": "C6EFCE", "AMARELO": "FFEB9C", "VERMELHO": "FFC7CE", "AZUL": "BDD7EE", "LARANJA": "FCE4D6"}
COR_FONTE = {"VERDE": "006100", "AMARELO": "9C5700", "VERMELHO": "9C0006", "AZUL": "1F4E79", "LARANJA": "C65911"}

ABAS = [
    ("1_Solicitar_Cliente", "VERDE"),
    ("2_Remessa", "AMARELO"),
    ("3_Despesa_Pessoal", "VERMELHO"),
    ("4_Frete", "AZUL"),
    ("5_Duvida", "LARANJA"),
]

COLUNAS = [
    ("Data de Emissão", "data", 14), ("NCM", "ncm", 11), ("CFOP", "cfop", 8), ("Produto", "produto", 38),
    ("Chave", "chave", 46), ("Escrituração", "escrituracao", 13), ("Número", "numero", 10), ("Tipo", "tipo", 8),
    ("Status", "status", 12), ("CNPJ", "cnpj", 18), ("IE Emitente", "ie_emit", 14), ("Emitente", "emitente", 32),
    ("Valor", "valor", 14), ("Destinatário", "destinatario", 30), ("CPF", "cpf", 15), ("Natureza", "natureza", 30),
    ("IE Destinatário", "ie_dest", 15), ("Classificação", "classif", 14), ("Solicitar", "solicitar", 11),
    ("Motivo / Observação", "motivo", 70),
]
COLUNAS_DEBUG = [("Tipo_Endereco", "tipo_end", 16), ("Endereco_XML", "endereco", 50)]
TEXTO = {"ncm", "cfop", "chave", "escrituracao", "numero", "cnpj", "ie_emit", "cpf", "ie_dest"}


def escrever_saida(grupos: dict[str, list[dict]], destino, debug_endereco: bool = False) -> None:
    colunas = COLUNAS + (COLUNAS_DEBUG if debug_endereco else [])
    wb = Workbook()
    wb.remove(wb.active)
    for nome, classif in ABAS:
        ws = wb.create_sheet(nome)
        for c, (cab, _, larg) in enumerate(colunas, 1):
            cell = ws.cell(1, c, cab)
            cell.font = Font(name=FONTE, size=10, bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E79")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(c)].width = larg
        fill = PatternFill("solid", fgColor=CORES[classif])
        for r, reg in enumerate(grupos.get(classif, []), 2):
            for c, (_, chave, _) in enumerate(colunas, 1):
                v = reg.get(chave)
                cell = ws.cell(r, c, v)
                cell.fill = fill
                cell.font = Font(name=FONTE, size=10, bold=chave in ("classif", "solicitar"),
                                 color=COR_FONTE[classif] if chave in ("classif", "solicitar") else "000000")
                if isinstance(v, date):
                    cell.number_format = "DD/MM/YYYY"
                elif chave == "valor" and isinstance(v, (int, float)):
                    cell.number_format = "#,##0.00"
                elif chave in TEXTO:
                    cell.number_format = "@"
                if chave == "motivo":
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(colunas))}{max(1, len(grupos.get(classif, [])) + 1)}"
    wb.save(destino)
