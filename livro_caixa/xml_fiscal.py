# -*- coding: utf-8 -*-
"""Leitura de XMLs fiscais (NFe, CTe, eventos) e indexação por chave de acesso."""
from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

try:
    from defusedxml import ElementTree as ET
except ImportError:
    import xml.etree.ElementTree as ET

from .regras import so_digitos

MAX_ZIP_BYTES = 1_000_000_000


@dataclass
class IndiceXml:
    docs: dict[str, dict] = field(default_factory=dict)
    cancelamentos: set[str] = field(default_factory=set)
    duplicados: list[str] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)
    ignorados: list[str] = field(default_factory=list)
    usados: set[str] = field(default_factory=set)


def itens_de_zip(fonte) -> list[tuple[str, bytes]]:
    itens, total = [], 0
    with zipfile.ZipFile(fonte, "r") as zf:
        for info in zf.infolist():
            if info.filename.lower().endswith(".xml") and not info.is_dir():
                total += info.file_size
                if total > MAX_ZIP_BYTES:
                    raise ValueError("ZIP descompactado excede o limite de 1 GB")
                itens.append((Path(info.filename).name, zf.read(info)))
    return itens


def itens_de_origem(origem: Path) -> list[tuple[str, bytes]]:
    origem = Path(origem)
    if origem.is_file() and origem.suffix.lower() == ".zip":
        return itens_de_zip(origem)
    if origem.is_dir():
        return [(p.name, p.read_bytes()) for p in sorted(origem.rglob("*.xml"))]
    if origem.is_file() and origem.suffix.lower() == ".xml":
        return [(origem.name, origem.read_bytes())]
    raise ValueError(f"Origem de XMLs inválida: {origem}")


def _sem_namespace(root):
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _t(el, tag) -> str:
    if el is None:
        return ""
    n = el.find(tag)
    return (n.text or "").strip() if n is not None and n.text else ""


def _data(txt: str) -> date | None:
    if not txt:
        return None
    try:
        return datetime.fromisoformat(txt[:19]).date()
    except ValueError:
        try:
            return datetime.strptime(txt[:10], "%Y-%m-%d").date()
        except ValueError:
            return None


def _endereco(el) -> dict | None:
    if el is None:
        return None
    return {"logradouro": _t(el, "xLgr"), "numero": _t(el, "nro"), "complemento": _t(el, "xCpl"),
            "bairro": _t(el, "xBairro"), "municipio": _t(el, "xMun"), "uf": _t(el, "UF"), "cep": _t(el, "CEP")}


def _parse_nfe(root) -> dict | None:
    inf = root.find(".//infNFe")
    if inf is None:
        return None
    chave = so_digitos((inf.get("Id") or "").replace("NFe", "")) or so_digitos(_t(root.find(".//infProt"), "chNFe"))
    dest = inf.find("dest")
    entrega = inf.find("entrega")
    end_entrega = _endereco(entrega) if entrega is not None and _t(entrega, "xLgr") else None
    return {
        "chave": chave, "tipo_doc": "nfe",
        "data": _data(_t(inf.find("ide"), "dhEmi") or _t(inf.find("ide"), "dEmi")),
        "dest_nome": _t(dest, "xNome"), "dest_doc": _t(dest, "CPF") or _t(dest, "CNPJ"),
        "end_dest": _endereco(dest.find("enderDest") if dest is not None else None),
        "end_entrega": end_entrega, "tomador": None,
    }


_TOMA3 = {"0": ("rem", "enderReme"), "1": ("exped", "enderExped"), "2": ("receb", "enderReceb"), "3": ("dest", "enderDest")}


def _parse_cte(root) -> dict | None:
    inf = root.find(".//infCte")
    if inf is None:
        return None
    chave = so_digitos((inf.get("Id") or "").replace("CTe", ""))
    ide = inf.find("ide")
    tomador, end_tom = None, None
    toma3 = ide.find("toma3") if ide is not None else None
    toma4 = ide.find("toma4") if ide is not None else None
    if toma3 is not None:
        papel, tag_end = _TOMA3.get(_t(toma3, "toma"), (None, None))
        p = inf.find(papel) if papel else None
        if p is not None:
            tomador = {"nome": _t(p, "xNome"), "documento": _t(p, "CNPJ") or _t(p, "CPF")}
            end_tom = _endereco(p.find(tag_end))
    elif toma4 is not None:
        tomador = {"nome": _t(toma4, "xNome"), "documento": _t(toma4, "CNPJ") or _t(toma4, "CPF")}
        end_tom = _endereco(toma4.find("enderToma"))
    dest = inf.find("dest")
    return {
        "chave": chave, "tipo_doc": "cte", "data": _data(_t(ide, "dhEmi")),
        "dest_nome": _t(dest, "xNome"), "dest_doc": _t(dest, "CNPJ") or _t(dest, "CPF"),
        "end_dest": end_tom or _endereco(dest.find("enderDest") if dest is not None else None),
        "end_entrega": None, "tomador": tomador,
    }


def indexar(itens: list[tuple[str, bytes]]) -> IndiceXml:
    idx = IndiceXml()
    for nome, conteudo in itens:
        try:
            root = _sem_namespace(ET.fromstring(conteudo))
        except Exception:
            idx.erros.append(nome)
            continue
        inf_ev = root.find(".//infEvento")
        if inf_ev is not None:
            if _t(inf_ev, "tpEvento") == "110111":
                ch = so_digitos(_t(inf_ev, "chNFe") or _t(inf_ev, "chCTe"))
                if ch:
                    idx.cancelamentos.add(ch)
            continue
        doc = _parse_nfe(root) or _parse_cte(root)
        if not doc or len(doc["chave"]) != 44:
            idx.ignorados.append(nome)
            continue
        if doc["chave"] in idx.docs:
            idx.duplicados.append(nome)
            continue
        idx.docs[doc["chave"]] = doc
    return idx
