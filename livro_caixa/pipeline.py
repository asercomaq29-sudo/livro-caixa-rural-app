# -*- coding: utf-8 -*-
"""Pipeline: planilha do Monitor + XMLs -> grupos classificados."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .planilha import ler_planilha
from .regras import Enderecos, Produtor, Regras, aplicar_endereco, carregar_regras, classificar_nota, so_digitos
from .xml_fiscal import IndiceXml, indexar


@dataclass
class Config:
    produtor: Produtor = field(default_factory=Produtor)
    enderecos: Enderecos = field(default_factory=Enderecos)


def carregar_config(caminho: Path | None = None, **sobrescritas) -> Config:
    d = json.loads(Path(caminho).read_text(encoding="utf-8")) if caminho else {}
    p, e = d.get("produtor", {}), d.get("enderecos", {})
    prod = Produtor(sobrescritas.get("produtor_nome") or p.get("nome", ""),
                    sobrescritas.get("produtor_doc") or p.get("documento", ""))
    padrao = Enderecos()
    end = Enderecos(
        fazenda=sobrescritas.get("fazenda") or e.get("fazenda") or padrao.fazenda,
        pessoal=sobrescritas.get("pessoal") or e.get("pessoal") or padrao.pessoal,
        ceps_fazenda=sobrescritas.get("ceps_fazenda") or e.get("ceps_fazenda", []),
        ceps_pessoal=sobrescritas.get("ceps_pessoal") or e.get("ceps_pessoal", []),
    )
    return Config(prod, end)


def processar(planilha, itens_xml: list[tuple[str, bytes]] | None, config: Config,
              regras: Regras | None = None, aba: str | None = None) -> tuple[dict[str, list[dict]], dict]:
    regras = regras or carregar_regras()
    rows, avisos = ler_planilha(planilha, aba)
    idx = indexar(itens_xml) if itens_xml else IndiceXml()
    grupos: dict[str, list[dict]] = defaultdict(list)
    stats_end: Counter = Counter()
    rebaixadas = promovidas = 0
    sem_xml: list[str] = []
    for row in rows:
        chave = so_digitos(row["chave"])
        doc = idx.docs.get(chave)
        if doc:
            idx.usados.add(chave)
        elif itens_xml:
            sem_xml.append(row["chave"] or str(row["numero"]))
        res = classificar_nota(row, regras, config.produtor, doc, cancelada_xml=chave in idx.cancelamentos)
        antes = res.classif
        end, origem = None, "destinatário"
        if doc and doc["tipo_doc"] == "nfe":
            end = doc["end_entrega"] or doc["end_dest"]
            origem = "entrega" if doc["end_entrega"] else "destinatário"
        tipo_end = config.enderecos.classificar(end) if doc and doc["tipo_doc"] == "nfe" else "SEM_INFO"
        addr = " | ".join(v for v in (end or {}).values() if v)
        if itens_xml:
            stats_end[tipo_end] += 1
            res = aplicar_endereco(res, tipo_end, origem, addr)
            rebaixadas += antes == "VERDE" and res.classif == "VERMELHO"
            promovidas += antes == "LARANJA" and res.classif == "VERDE"
        grupos[res.classif].append({**row, "data": row["emissao"] or (doc or {}).get("data"),
            "classif": res.classif, "solicitar": res.solicitar, "motivo": res.motivo,
            "tipo_end": tipo_end, "endereco": addr})
    for lista in grupos.values():
        lista.sort(key=lambda r: r["data"] or date.min, reverse=True)
    rel = {"total": len(rows), "por_classificacao": {k: len(grupos.get(k, [])) for k in ("VERDE", "AMARELO", "VERMELHO", "AZUL", "LARANJA")},
        "avisos": avisos, "xml_indexados": len(idx.docs), "enderecos": dict(stats_end),
        "rebaixadas_para_pessoal": rebaixadas, "promovidas_para_rural": promovidas,
        "notas_sem_xml": sem_xml, "xml_nao_usados": len(set(idx.docs) - idx.usados),
        "xml_duplicados": idx.duplicados, "xml_com_erro": idx.erros, "xml_ignorados": idx.ignorados,
        "cancelamentos_xml": len(idx.cancelamentos),
        "sem_data": sum(1 for lst in grupos.values() for r in lst if not r["data"])}
    return grupos, rel


def resumo_texto(rel: dict) -> str:
    L = [f"Notas na planilha: {rel['total']}"]
    L += [f"  {k}: {v}" for k, v in rel["por_classificacao"].items()]
    if rel["xml_indexados"] or rel["xml_com_erro"] or rel["xml_ignorados"]:
        L.append(f"XMLs indexados: {rel['xml_indexados']} | não usados: {rel['xml_nao_usados']} | cancelamentos: {rel['cancelamentos_xml']}")
        L.append(f"Endereços: {rel['enderecos']} | rebaixadas p/ pessoal: {rel['rebaixadas_para_pessoal']} | uso misto na fazenda: {rel['promovidas_para_rural']}")
        for chave, rotulo in (("xml_com_erro", "XMLs ilegíveis"), ("xml_duplicados", "XMLs duplicados"),
                              ("xml_ignorados", "XMLs sem chave (NFSe)")):
            if rel[chave]:
                L.append(f"{rotulo} ({len(rel[chave])}): {', '.join(rel[chave][:10])}{' ...' if len(rel[chave]) > 10 else ''}")
        if rel["notas_sem_xml"]:
            L.append(f"Notas SEM XML ({len(rel['notas_sem_xml'])}): {', '.join(map(str, rel['notas_sem_xml'][:10]))}{' ...' if len(rel['notas_sem_xml']) > 10 else ''}")
    if rel["sem_data"]:
        L.append(f"Notas sem data: {rel['sem_data']}")
    L += [f"AVISO: {a}" for a in rel["avisos"]]
    return "\n".join(L)
