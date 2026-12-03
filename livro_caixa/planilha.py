# -*- coding: utf-8 -*-
"""Leitura da planilha do Monitor Fiscal (preservando os dados originais)."""
from __future__ import annotations

import re
from datetime import date, datetime

from openpyxl import load_workbook

from .regras import normalizar

CAMPOS = ["ncm", "cfop", "produto", "chave", "escrituracao", "numero", "tipo", "status", "emissao",
          "cnpj", "ie_emit", "emitente", "valor", "destinatario", "cpf", "natureza", "ie_dest"]

EXATOS = {
    "ncm": ["ncm"], "cfop": ["cfop"], "produto": ["produto", "descricao", "descricao do produto", "xprod"],
    "chave": ["chave", "chave de acesso", "chave acesso"], "escrituracao": ["escrituracao"],
    "numero": ["numero", "num", "n", "numero nota", "numero da nota"], "tipo": ["tipo", "tipo documento", "modelo"],
    "status": ["status", "situacao"],
    "emissao": ["data de emissao", "data emissao", "emissao", "dh emissao", "dt emissao", "data"],
    "cnpj": ["cnpj", "cnpj emitente"], "ie_emit": ["ie emitente", "ie emit", "inscricao estadual emitente"],
    "emitente": ["emitente", "razao social emitente", "razao social", "nome emitente"],
    "valor": ["valor", "valor total", "valor nota", "vnf"], "destinatario": ["destinatario", "nome destinatario"],
    "cpf": ["cpf", "cpf destinatario", "cpf/cnpj destinatario"], "natureza": ["natureza", "natureza da operacao", "natop"],
    "ie_dest": ["ie destinatario", "ie dest", "inscricao estadual destinatario"],
}
PREFIXOS = {"produto": "produto", "chave": "chave", "natureza": "natureza", "emissao": "data", "valor": "valor",
            "destinatario": "destinat", "emitente": "emitente", "escrituracao": "escritur", "numero": "numero"}


def _h(x) -> str:
    return re.sub(r"[^a-z0-9/]+", " ", normalizar(x).lower()).strip()


def detectar_colunas(headers: list) -> dict[str, int | None]:
    hs = [_h(x) for x in headers]
    cols: dict[str, int | None] = {c: None for c in CAMPOS}
    usadas: set[int] = set()
    for campo in CAMPOS:
        for i, h in enumerate(hs):
            if i not in usadas and h in EXATOS[campo]:
                cols[campo] = i
                usadas.add(i)
                break
    for campo, pref in PREFIXOS.items():
        if cols[campo] is None:
            for i, h in enumerate(hs):
                if i not in usadas and h.startswith(pref):
                    cols[campo] = i
                    usadas.add(i)
                    break
    return cols


def para_texto(v):
    if v is None or v == "":
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def para_data(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if not v:
        return None
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")[:19]).date()
    except ValueError:
        return None


def para_numero(v):
    if isinstance(v, (int, float)) or v in (None, ""):
        return v
    s = str(v).strip().replace("R$", "").replace(" ", "")
    try:
        return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)
    except ValueError:
        return v


TEXTO = ("ncm", "cfop", "chave", "escrituracao", "numero", "tipo", "status", "cnpj", "ie_emit", "cpf", "ie_dest")


def ler_planilha(fonte, aba: str | None = None) -> tuple[list[dict], list[str]]:
    avisos: list[str] = []
    wb = load_workbook(fonte, read_only=True, data_only=True)
    abas = [wb[aba]] if aba else wb.worksheets
    for ws in abas:
        linhas = list(ws.iter_rows(values_only=True))
        for i, cab in enumerate(linhas[:10]):
            cols = detectar_colunas(list(cab))
            if sum(c is not None for c in cols.values()) >= 4:
                break
        else:
            continue
        break
    else:
        raise ValueError("Não encontrei cabeçalho do Monitor Fiscal (colunas Chave, Tipo, Natureza, Produto...).")
    if cols["produto"] is None and cols["natureza"] is None:
        raise ValueError(f"Sem colunas de Produto/Natureza. Cabeçalhos: {list(cab)}")
    faltando = [c for c in ("chave", "tipo", "natureza", "produto", "cfop", "destinatario") if cols[c] is None]
    if faltando:
        avisos.append(f"Colunas não detectadas: {faltando}. Cabeçalhos: {[c for c in cab if c]}")
    if cols["emissao"] is None:
        avisos.append("Planilha sem coluna de data de emissão: a data virá do XML.")
    rows = []
    for lin in linhas[i + 1:]:
        if not any(v not in (None, "") for v in lin):
            continue
        get = lambda k: (lin[cols[k]] if cols[k] is not None and cols[k] < len(lin) else None)
        row = {k: get(k) for k in CAMPOS}
        if all(row[k] in (None, "") for k in ("chave", "numero", "produto", "natureza")):
            continue
        for k in TEXTO:
            row[k] = para_texto(row[k])
        row["valor"] = para_numero(row["valor"])
        row["emissao"] = para_data(row["emissao"])
        if isinstance(get("chave"), float):
            avisos.append(f"Chave numérica na nota {row['numero']}: {row['chave']}")
        rows.append(row)
    wb.close()
    return rows, avisos
