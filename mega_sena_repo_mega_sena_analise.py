#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mega-Sena — Análise de X concursos anteriores (ou modo automático),
geração de 20 apostas únicas de 9 dezenas e conferência financeira
(Quadra, Quina e Sena / Prêmio Principal) com número e data do concurso.

Pronto para rodar no Streamlit Community Cloud (`streamlit run mega_sena_repo_mega_sena_analise.py`)
e também no terminal / GitHub Actions (`python mega_sena_repo_mega_sena_analise.py --cli ...`).

Aviso estatístico: sorteios da Mega-Sena são eventos independentes e equiprováveis.
Os critérios de score e escolha de janela N têm caráter descritivo/heurístico e não
alteram a probabilidade real de acerto de nenhuma combinação.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from math import comb as ncomb
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import requests

# ==============================================================================
# CONFIGURAÇÃO CENTRAL (EDITE AQUI SE QUISER DEIXAR VALORES FIXOS NO CÓDIGO)
# ==============================================================================
DEZENAS_POR_APOSTA = 9        # Cada aposta contém 9 dezenas (equivale a C(9,6) = 84 jogos simples)
COMBINACOES_SIMPLES_POR_APOSTA = ncomb(DEZENAS_POR_APOSTA, 6)  # 84

TABELA_VALORES_APOSTAS: Dict[int, float] = {
    6: 6.00,
    7: 42.00,
    8: 168.00,
    9: 504.00,
    10: 1260.00,
    11: 2772.00,
    12: 5544.00,
    13: 10296.00,
    14: 18018.00,
    15: 30030.00,
    16: 48048.00,
}

CONFIG_PADRAO: Dict[str, object] = {
    "modo_janela": "auto",        # "auto" | "fixo" | "intervalo"
    "n_fixo": 500,                # Quantidade X de concursos anteriores quando modo_janela == "fixo"
    "n_min": 100,                 # Limite inferior para "auto" ou "intervalo"
    "n_max": 1000,                # Limite superior para "auto" ou "intervalo"
    "step": 1,                    # Passo da varredura de janelas
    "qtd_apostas": 20,            # 20 apostas únicas de 9 números
    "seed": 42,                   # Seed fixa para reprodutibilidade
    "atualizar_cache": False,     # True = força atualização online do histórico
    "resultado": "",              # Ex.: "05 12 23 34 45 58" (se vazio, usa o último concurso do histórico)
    "concurso_manual": "",        # Opcional: número do concurso quando informado manualmente
    "data_manual": "",            # Opcional: data do concurso (ex.: "28/12/2026") quando manual
    "usar_ultimo_se_vazio": True, # True = se "resultado" estiver vazio, confere contra o último concurso
    "valor_aposta_simples": 6.00, # Valor de 1 aposta simples de 6 dezenas (R$). 9 dezenas = 84 * R$ 6,00 = R$ 504,00
    "premio_quadra": 900.00,      # Prêmio unitário estimado/real da Quadra (4 acertos) em R$
    "premio_quina": 45000.00,     # Prêmio unitário estimado/real da Quina (5 acertos) em R$
    "premio_sena": 35000000.00,   # Prêmio unitário estimado/real da Sena (6 acertos) em R$
}

CACHE_PATH = Path("data/megasena.csv")
OUTPUT_DIR = Path("outputs")

API_URLS = [
    "https://loteriascaixa-api.herokuapp.com/api/megasena",
    "https://api.guidi.dev.br/loteria/megasena/ultimo",
]


@dataclass
class ResumoJanela:
    n_janela: int
    score_janela: float
    soma_media: float
    soma_desvio: float
    pares_medio: float
    desvio_freq_norm: float
    atraso_medio_top9: float
    pesos_dezenas: np.ndarray   # shape (60,)
    freq_dezenas: np.ndarray    # shape (60,)
    atraso_dezenas: np.ndarray  # shape (60,)


def parse_dezenas_texto(texto: str) -> List[int]:
    if not texto or not str(texto).strip():
        return []
    tokens = re.findall(r"\d+", str(texto))
    if len(tokens) != 6:
        raise ValueError(f"Informe exatamente 6 dezenas para o resultado. Recebido: {texto!r}")
    dezenas = [int(t) for t in tokens]
    if any(d < 1 or d > 60 for d in dezenas):
        raise ValueError(f"Todas as dezenas devem estar entre 1 e 60: {dezenas}")
    if len(set(dezenas)) != 6:
        raise ValueError(f"As 6 dezenas não podem se repetir: {dezenas}")
    return sorted(dezenas)


def validar_historico(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["concurso", "d1", "d2", "d3", "d4", "d5", "d6"]
    faltantes = [c for c in cols if c not in df.columns]
    if faltantes:
        raise ValueError(f"Histórico inválido. Colunas faltando: {faltantes}")
    df = df.copy()
    if "data" not in df.columns:
        df["data"] = ""
    else:
        df["data"] = df["data"].fillna("").astype(str)

    for c in cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=cols).copy()
    for c in cols:
        df[c] = df[c].astype(int)

    mat = df[["d1", "d2", "d3", "d4", "d5", "d6"]].to_numpy()
    ok_range = (mat >= 1).all(axis=1) & (mat <= 60).all(axis=1)
    ok_uniq = np.array([len(set(row)) == 6 for row in mat], dtype=bool)
    df = df[ok_range & ok_uniq].copy()
    df[["d1", "d2", "d3", "d4", "d5", "d6"]] = np.sort(
        df[["d1", "d2", "d3", "d4", "d5", "d6"]].to_numpy(), axis=1
    )
    df = df.drop_duplicates(subset=["concurso"], keep="last").sort_values("concurso").reset_index(drop=True)
    if df.empty:
        raise ValueError("Nenhum concurso válido após validação.")
    return df[["concurso", "data", "d1", "d2", "d3", "d4", "d5", "d6"]]


def _baixar_api(url: str, timeout: int = 25) -> Optional[pd.DataFrame]:
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": "mega-sena-app/3.0"})
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, list) or len(payload) < 100:
            return None
        linhas = []
        for item in payload:
            conc = item.get("concurso") or item.get("numero")
            data = item.get("data") or item.get("dataApuracao") or ""
            dezs = item.get("dezenas") or item.get("listaDezenas")
            if conc is None or not dezs or len(dezs) != 6:
                continue
            ds = sorted(int(x) for x in dezs)
            linhas.append({
                "concurso": int(conc),
                "data": str(data),
                "d1": ds[0], "d2": ds[1], "d3": ds[2],
                "d4": ds[3], "d5": ds[4], "d6": ds[5],
            })
        if not linhas:
            return None
        return validar_historico(pd.DataFrame(linhas))
    except Exception:
        return None


def carregar_historico(atualizar_cache: bool = False) -> Tuple[pd.DataFrame, str]:
    if CACHE_PATH.exists() and not atualizar_cache:
        return validar_historico(pd.read_csv(CACHE_PATH)), f"cache:{CACHE_PATH}"
    for url in API_URLS:
        df_api = _baixar_api(url)
        if df_api is not None and not df_api.empty:
            CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            df_api.to_csv(CACHE_PATH, index=False)
            return df_api, f"api:{url}"
    if CACHE_PATH.exists():
        return validar_historico(pd.read_csv(CACHE_PATH)), f"cache_fallback:{CACHE_PATH}"

    # Fallback sintético caso não haja cache local nem acesso à internet
    rng = np.random.default_rng(123)
    linhas = []
    for c in range(1, 1051):
        ds = sorted(int(x) for x in rng.choice(np.arange(1, 61), size=6, replace=False))
        linhas.append({
            "concurso": c,
            "data": "",
            "d1": ds[0], "d2": ds[1], "d3": ds[2],
            "d4": ds[3], "d5": ds[4], "d6": ds[5],
        })
    return validar_historico(pd.DataFrame(linhas)), "fallback_sintetico_sem_cache"


def calcular_metricas_janela(mat: np.ndarray, n_janela: int) -> ResumoJanela:
    sub = mat[-n_janela:]
    freq = np.bincount(sub.ravel(), minlength=61)[1:61].astype(float)

    atraso = np.full(60, float(n_janela), dtype=float)
    for idx_from_end in range(n_janela):
        for d in sub[n_janela - 1 - idx_from_end]:
            if atraso[d - 1] == float(n_janela):
                atraso[d - 1] = float(idx_from_end)

    esperado = n_janela * 6.0 / 60.0
    std_binom = math.sqrt(max(1e-9, esperado * (1.0 - 6.0 / 60.0)))
    z_freq = (freq - esperado) / std_binom
    atraso_norm = (atraso - atraso.mean()) / (atraso.std() + 1e-9)
    raw_score = 0.65 * z_freq + 0.35 * np.tanh(atraso_norm)

    pesos = np.exp(0.35 * np.clip(raw_score, -3.0, 3.0))
    pesos /= pesos.sum()

    somas = sub.sum(axis=1).astype(float)
    top9 = np.argsort(pesos)[::-1][:9]
    pares_medio = float((sub % 2 == 0).sum(axis=1).mean())
    penalidade_soma = abs(float(somas.mean()) - 183.0) / 25.0
    penalidade_par = abs(pares_medio - 3.0) / 1.0
    bonus_sinal = float(np.mean(np.sort(raw_score)[::-1][:10]))
    score_janela = 50.0 + 18.0 * bonus_sinal - 8.0 * penalidade_soma - 10.0 * penalidade_par

    return ResumoJanela(
        n_janela=n_janela,
        score_janela=score_janela,
        soma_media=float(somas.mean()),
        soma_desvio=float(somas.std()),
        pares_medio=pares_medio,
        desvio_freq_norm=float(np.mean(np.abs(z_freq))),
        atraso_medio_top9=float(atraso[top9].mean()),
        pesos_dezenas=pesos,
        freq_dezenas=freq,
        atraso_dezenas=atraso,
    )


def avaliar_janelas(df_base: pd.DataFrame, cfg: Dict[str, object]) -> Tuple[List[ResumoJanela], ResumoJanela]:
    total = len(df_base)
    mat = df_base[["d1", "d2", "d3", "d4", "d5", "d6"]].to_numpy(dtype=int)
    modo = str(cfg.get("modo_janela", "auto"))

    if modo == "fixo":
        n_fixo = min(max(1, int(cfg.get("n_fixo", 500))), total)
        r = calcular_metricas_janela(mat, n_fixo)
        return [r], r

    n_min = min(max(1, int(cfg.get("n_min", 100))), total)
    n_max = min(max(n_min, int(cfg.get("n_max", 1000))), total)
    step = max(1, int(cfg.get("step", 1)))
    resumos = [calcular_metricas_janela(mat, n) for n in range(n_min, n_max + 1, step)]
    return resumos, max(resumos, key=lambda x: x.score_janela)


def pontuar_aposta_9(dezenas: Sequence[int], resumo: ResumoJanela) -> Tuple[float, Dict[str, float]]:
    """Score heurístico para uma aposta de 9 dezenas (referência teórica de soma = 9 * 30.5 = 274.5)."""
    idx = [d - 1 for d in dezenas]
    soma = float(sum(dezenas))
    pares = sum(1 for d in dezenas if d % 2 == 0)
    impares = 9 - pares
    freq_media = float(resumo.freq_dezenas[idx].mean())
    atraso_medio = float(resumo.atraso_dezenas[idx].mean())
    peso_medio = float(resumo.pesos_dezenas[idx].mean())

    # Distribuição ideal aproximada: 3 dezenas por faixa (01-20, 21-40, 41-60)
    faixas = [
        sum(1 for d in dezenas if 1 <= d <= 20),
        sum(1 for d in dezenas if 21 <= d <= 40),
        sum(1 for d in dezenas if 41 <= d <= 60),
    ]
    aderencia = 1.0 - (sum(abs(v - 3.0) for v in faixas) / 12.0)

    esperado = resumo.n_janela * 6.0 / 60.0
    score = (
        (freq_media / max(esperado, 1e-9)) * 25.0
        + (peso_medio * 60.0) * 20.0
        + (1.0 - abs(pares - 4.5) / 4.5) * 20.0
        + max(0.0, 1.0 - abs(soma - 274.5) / 65.0) * 20.0
        + max(0.0, aderencia) * 15.0
    )
    return float(score), {
        "soma": soma,
        "pares": float(pares),
        "impares": float(impares),
        "freq_media": freq_media,
        "atraso_medio": atraso_medio,
        "aderencia_faixas": float(aderencia),
    }


def gerar_apostas_9(resumo: ResumoJanela, qtd_apostas: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    universo = np.arange(1, 61, dtype=int)
    p = resumo.pesos_dezenas / resumo.pesos_dezenas.sum()

    vistos = set()
    linhas = []
    tentativas = 0
    limite = max(qtd_apostas * 200, 5000)

    while len(vistos) < qtd_apostas and tentativas < limite:
        tentativas += 1
        comb = tuple(sorted(int(x) for x in rng.choice(universo, size=DEZENAS_POR_APOSTA, replace=False, p=p)))
        if comb in vistos:
            continue
        if tentativas < limite * 0.7:
            soma = sum(comb)
            pares = sum(1 for d in comb if d % 2 == 0)
            if not (190 <= soma <= 360) or pares <= 1 or pares >= 8:
                continue
        vistos.add(comb)
        score, det = pontuar_aposta_9(comb, resumo)
        linhas.append({
            "id_aposta": len(linhas) + 1,
            **{f"d{i}": comb[i - 1] for i in range(1, DEZENAS_POR_APOSTA + 1)},
            "janela_n_ref": resumo.n_janela,
            "score": round(score, 4),
            "soma": int(det["soma"]),
            "pares": int(det["pares"]),
            "impares": int(det["impares"]),
            "freq_media": round(det["freq_media"], 3),
            "atraso_medio": round(det["atraso_medio"], 3),
            "aderencia_faixas": round(det["aderencia_faixas"], 3),
        })

    df_apostas = pd.DataFrame(linhas).sort_values("score", ascending=False).reset_index(drop=True)
    df_apostas["id_aposta"] = np.arange(1, len(df_apostas) + 1)
    return df_apostas


def resolver_resultado_conferencia(
    df_hist: pd.DataFrame, cfg: Dict[str, object]
) -> Tuple[List[int], str, str, str]:
    """
    Retorna: (dezenas_6, origem_resultado, numero_concurso, data_concurso).
    """
    res_txt = str(cfg.get("resultado", "") or "").strip()
    if res_txt:
        conc_m = str(cfg.get("concurso_manual", "") or "").strip() or "Manual"
        data_m = str(cfg.get("data_manual", "") or "").strip() or "Não informada"
        return parse_dezenas_texto(res_txt), "informado_manualmente", conc_m, data_m

    if bool(cfg.get("usar_ultimo_se_vazio", True)) and not df_hist.empty:
        ult = df_hist.iloc[-1]
        dezs = [int(ult[f"d{i}"]) for i in range(1, 7)]
        num_conc = str(int(ult["concurso"]))
        data_conc = str(ult["data"]).strip() if str(ult.get("data", "")).strip() else "Não informada"
        return dezs, f"ultimo_concurso_#{num_conc}", num_conc, data_conc

    return [], "nenhum", "-", "-"


def conferir_e_calcular_9(
    df_apostas: pd.DataFrame,
    resultado: List[int],
    origem_resultado: str,
    numero_concurso: str,
    data_concurso: str,
    cfg: Dict[str, object],
) -> Tuple[pd.DataFrame, Optional[Dict[str, object]]]:
    """
    Calcula a premiação EXATA de uma aposta de 9 dezenas para k acertos (k in 0..6):
    - Senas   = C(k, 6) * C(9-k, 0)
    - Quinas  = C(k, 5) * C(9-k, 1)
    - Quadras = C(k, 4) * C(9-k, 2)
    """
    if not resultado:
        return df_apostas, None

    res_set = set(resultado)
    valor_simples = float(cfg.get("valor_aposta_simples", TABELA_VALORES_APOSTAS[6]))
    valor_aposta_9 = TABELA_VALORES_APOSTAS.get(DEZENAS_POR_APOSTA, valor_simples * COMBINACOES_SIMPLES_POR_APOSTA) if valor_simples == TABELA_VALORES_APOSTAS[6] else valor_simples * COMBINACOES_SIMPLES_POR_APOSTA
    p_quadra = float(cfg.get("premio_quadra", 0.0))
    p_quina = float(cfg.get("premio_quina", 0.0))
    p_sena = float(cfg.get("premio_sena", 0.0))

    d_cols = [f"d{i}" for i in range(1, DEZENAS_POR_APOSTA + 1)]
    acertos_l, hits_txt_l = [], []
    qtd_q_l, qtd_qi_l, qtd_s_l = [], [], []
    premio_l, faixa_max_l = [], []

    for r in df_apostas[d_cols].itertuples(index=False):
        hit = sorted(res_set.intersection(r))
        k = len(hit)
        nao_hit = DEZENAS_POR_APOSTA - k

        senas = ncomb(k, 6) * ncomb(nao_hit, 0) if k >= 6 else 0
        quinas = ncomb(k, 5) * ncomb(nao_hit, 1) if k >= 5 else 0
        quadras = ncomb(k, 4) * ncomb(nao_hit, 2) if k >= 4 else 0

        premio = (quadras * p_quadra) + (quinas * p_quina) + (senas * p_sena)
        if k == 6:
            faixa = "Sena (Prêmio Principal)"
        elif k == 5:
            faixa = "Quina"
        elif k == 4:
            faixa = "Quadra"
        else:
            faixa = "Sem prêmio"

        acertos_l.append(k)
        hits_txt_l.append(" ".join(f"{x:02d}" for x in hit))
        qtd_q_l.append(quadras)
        qtd_qi_l.append(quinas)
        qtd_s_l.append(senas)
        premio_l.append(round(premio, 2))
        faixa_max_l.append(faixa)

    df_c = df_apostas.copy()
    df_c["acertos"] = acertos_l
    df_c["dezenas_acertadas"] = hits_txt_l
    df_c["faixa_maxima"] = faixa_max_l
    df_c["qtd_quadras"] = qtd_q_l
    df_c["qtd_quinas"] = qtd_qi_l
    df_c["qtd_senas"] = qtd_s_l
    df_c["premio_recebido"] = premio_l

    total_quadras = int(sum(qtd_q_l))
    total_quinas = int(sum(qtd_qi_l))
    total_senas = int(sum(qtd_s_l))

    dist = {str(k): int((df_c["acertos"] == k).sum()) for k in range(7)}
    max_pts = int(df_c["acertos"].max())
    top_df = df_c[df_c["acertos"] == max_pts]
    melhores = [
        {
            "id_aposta": int(row.id_aposta),
            "dezenas": " ".join(f"{getattr(row, f'd{i}'):02d}" for i in range(1, DEZENAS_POR_APOSTA + 1)),
            "acertos": int(row.acertos),
            "dezenas_acertadas": row.dezenas_acertadas or "-",
            "quadras": int(row.qtd_quadras),
            "quinas": int(row.qtd_quinas),
            "senas": int(row.qtd_senas),
            "premio_recebido": float(row.premio_recebido),
        }
        for row in top_df.itertuples(index=False)
    ]

    val_total_quadra = total_quadras * p_quadra
    val_total_quina = total_quinas * p_quina
    val_total_sena = total_senas * p_sena
    custo_total = len(df_c) * valor_aposta_9
    retorno_bruto = val_total_quadra + val_total_quina + val_total_sena
    lucro_liquido = retorno_bruto - custo_total
    roi_pct = (lucro_liquido / custo_total * 100.0) if custo_total > 0 else 0.0

    rel = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "concurso_conferido": numero_concurso,
        "data_concurso": data_concurso,
        "origem_resultado": origem_resultado,
        "resultado": [f"{d:02d}" for d in resultado],
        "qtd_apostas_9_dezenas": int(len(df_c)),
        "combinacoes_simples_por_aposta": COMBINACOES_SIMPLES_POR_APOSTA,
        "distribuicao_acertos": dist,
        "total_quadras_pagas": total_quadras,
        "total_quinas_pagas": total_quinas,
        "total_senas_pagas": total_senas,
        "total_premio_quadra": round(val_total_quadra, 2),
        "total_premio_quina": round(val_total_quina, 2),
        "total_premio_sena": round(val_total_sena, 2),
        "pontuacao_maxima": max_pts,
        "melhores_apostas": melhores,
        "valor_aposta_simples": round(valor_simples, 2),
        "valor_aposta_9_dezenas": round(valor_aposta_9, 2),
        "custo_total": round(custo_total, 2),
        "retorno_bruto": round(retorno_bruto, 2),
        "lucro_liquido": round(lucro_liquido, 2),
        "roi_pct": round(roi_pct, 2),
    }
    return df_c, rel


def salvar_arquivos(
    df_hist: pd.DataFrame,
    fonte: str,
    melhor: ResumoJanela,
    df_final: pd.DataFrame,
    rel_conf: Optional[Dict[str, object]],
    cfg: Dict[str, object],
) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    df_final.to_csv(OUTPUT_DIR / "apostas_20_de_9.csv", index=False)

    top = df_final.iloc[0]
    dezs = [int(top[f"d{i}"]) for i in range(1, DEZENAS_POR_APOSTA + 1)]
    melhor_payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "fonte": fonte,
        "total_concursos": len(df_hist),
        "modo_janela": cfg["modo_janela"],
        "janela_n": melhor.n_janela,
        "score_janela": round(melhor.score_janela, 4),
        "melhor_aposta_9": {
            "id_aposta": int(top["id_aposta"]),
            "dezenas": [f"{d:02d}" for d in dezs],
            "score": float(top["score"]),
            "soma": int(top["soma"]),
            "pares": int(top["pares"]),
            "impares": int(top["impares"]),
            "freq_media": float(top["freq_media"]),
            "atraso_medio": float(top["atraso_medio"]),
            "aderencia_faixas": float(top["aderencia_faixas"]),
        },
    }
    (OUTPUT_DIR / "relatorio_melhor_aposta_9.json").write_text(
        json.dumps(melhor_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if rel_conf is not None:
        (OUTPUT_DIR / "relatorio_conferencia_20x9.json").write_text(
            json.dumps(rel_conf, indent=2, ensure_ascii=False), encoding="utf-8"
        )


def executar_pipeline(cfg: Dict[str, object], salvar: bool = True):
    df_hist, fonte = carregar_historico(atualizar_cache=bool(cfg.get("atualizar_cache", False)))
    resultado, origem_res, num_conc, data_conc = resolver_resultado_conferencia(df_hist, cfg)

    if origem_res.startswith("ultimo_concurso_#") and len(df_hist) > 100:
        df_base_analise = df_hist.iloc[:-1].copy()
    else:
        df_base_analise = df_hist

    resumos, melhor = avaliar_janelas(df_base_analise, cfg)
    df_apostas = gerar_apostas_9(melhor, int(cfg.get("qtd_apostas", 20)), int(cfg.get("seed", 42)))
    df_final, rel_conf = conferir_e_calcular_9(
        df_apostas, resultado, origem_res, num_conc, data_conc, cfg
    )

    if salvar:
        salvar_arquivos(df_hist, fonte, melhor, df_final, rel_conf, cfg)
    return df_hist, fonte, resumos, melhor, df_final, rel_conf


def rodar_streamlit() -> None:
    import streamlit as st

    st.set_page_config(page_title="Mega-Sena — 20 Apostas de 9 Dezenas", layout="wide")
    st.title("Mega-Sena — 20 Apostas de 9 Números & Conferência Financeira")
    st.caption(
        f"Cada aposta de 9 dezenas equivale a **{COMBINACOES_SIMPLES_POR_APOSTA} jogos simples** de 6 dezenas. "
        "Aviso estatístico: sorteios são independentes e equiprováveis; os critérios de score são heurísticos."
    )

    with st.sidebar:
        st.header("1. Quantos concursos anteriores?")
        modo = st.selectbox(
            "Modo de avaliação",
            ["auto", "fixo", "intervalo"],
            index=0,
            help="auto = testa de N_min até N_max; fixo = usa exatamente X concursos anteriores.",
        )
        n_fixo = st.number_input("X concursos anteriores (modo fixo)", min_value=1, max_value=5000, value=int(CONFIG_PADRAO["n_fixo"]))
        n_min = st.number_input("N mínimo (auto / intervalo)", min_value=1, max_value=5000, value=int(CONFIG_PADRAO["n_min"]))
        n_max = st.number_input("N máximo (auto / intervalo)", min_value=1, max_value=5000, value=int(CONFIG_PADRAO["n_max"]))
        step = st.number_input("Passo (step)", min_value=1, max_value=200, value=int(CONFIG_PADRAO["step"]))
        qtd_apostas = st.number_input("Quantidade de apostas de 9 dezenas", min_value=1, max_value=200, value=int(CONFIG_PADRAO["qtd_apostas"]))
        seed = st.number_input("Seed (reprodutibilidade)", min_value=0, max_value=999999, value=int(CONFIG_PADRAO["seed"]))
        atualizar_cache = st.checkbox("Atualizar histórico online", value=bool(CONFIG_PADRAO["atualizar_cache"]))

        st.divider()
        st.header("2. Conferência e Financeiro")
        resultado = st.text_input(
            "Resultado manual (6 dezenas)",
            value=str(CONFIG_PADRAO["resultado"]),
            placeholder="Ex.: 05 12 23 34 45 58",
            help="Deixe em branco para conferir automaticamente contra o último concurso do histórico.",
        )
        concurso_manual = st.text_input("Nº do concurso (opcional se manual)", value=str(CONFIG_PADRAO["concurso_manual"]))
        data_manual = st.text_input("Data do concurso (opcional se manual)", value=str(CONFIG_PADRAO["data_manual"]), placeholder="Ex.: 28/12/2026")
        usar_ultimo = st.checkbox("Usar último concurso se vazio", value=bool(CONFIG_PADRAO["usar_ultimo_se_vazio"]))

        valor_simples = st.number_input(
            "Valor da aposta simples (6 dezenas) R$",
            min_value=0.0,
            value=float(CONFIG_PADRAO["valor_aposta_simples"]),
            step=0.5,
            help=f"Aposta de 9 dezenas = {COMBINACOES_SIMPLES_POR_APOSTA} × aposta simples.",
        )
        premio_quadra = st.number_input("Prêmio Quadra (4 acertos) R$", min_value=0.0, value=float(CONFIG_PADRAO["premio_quadra"]), step=50.0)
        premio_quina = st.number_input("Prêmio Quina (5 acertos) R$", min_value=0.0, value=float(CONFIG_PADRAO["premio_quina"]), step=500.0)
        premio_sena = st.number_input("Prêmio Sena (6 acertos) R$", min_value=0.0, value=float(CONFIG_PADRAO["premio_sena"]), step=10000.0)

        executar = st.button("Avaliar, gerar 20 apostas e conferir", type="primary", use_container_width=True)

    cfg = dict(CONFIG_PADRAO)
    cfg.update({
        "modo_janela": modo,
        "n_fixo": int(n_fixo),
        "n_min": int(n_min),
        "n_max": int(n_max),
        "step": int(step),
        "qtd_apostas": int(qtd_apostas),
        "seed": int(seed),
        "atualizar_cache": bool(atualizar_cache),
        "resultado": resultado,
        "concurso_manual": concurso_manual,
        "data_manual": data_manual,
        "usar_ultimo_se_vazio": bool(usar_ultimo),
        "valor_aposta_simples": float(valor_simples),
        "premio_quadra": float(premio_quadra),
        "premio_quina": float(premio_quina),
        "premio_sena": float(premio_sena),
    })

    if not executar:
        st.info("Ajuste os parâmetros na barra lateral e clique em **Avaliar, gerar 20 apostas e conferir**.")

    try:
        df_hist, fonte, resumos, melhor, df_final, rel_conf = executar_pipeline(cfg, salvar=True)
    except Exception as exc:
        st.error(f"Erro na execução: {exc}")
        return

    top = df_final.iloc[0]
    dezs_top = " ".join(f"{int(top[f'd{i}']):02d}" for i in range(1, DEZENAS_POR_APOSTA + 1))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Concursos no histórico", len(df_hist))
    c2.metric("Janela N utilizada", melhor.n_janela)
    c3.metric("Melhor aposta (9 dezenas)", dezs_top)
    c4.metric("Score da melhor", f"{float(top['score']):.2f}")

    st.caption(f"Fonte dos dados: `{fonte}` | Modo: `{modo}` | Apostas de 9 números geradas: `{len(df_final)}`")

    if len(resumos) > 1:
        st.subheader("Score por janela N analisada")
        df_j = pd.DataFrame([{"n_janela": r.n_janela, "score_janela": r.score_janela} for r in resumos])
        st.line_chart(df_j.set_index("n_janela"))

    if rel_conf is not None:
        st.subheader(
            f"Conferência — Concurso #{rel_conf['concurso_conferido']} "
            f"| Data: {rel_conf['data_concurso']}"
        )
        st.markdown(
            f"**Resultado conferido:** `{' '.join(rel_conf['resultado'])}` "
            f"*(origem: `{rel_conf['origem_resultado']}`)*"
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Quadras pagas", rel_conf["total_quadras_pagas"], f"R$ {rel_conf['total_premio_quadra']:,.2f}")
        m2.metric("Quinas pagas", rel_conf["total_quinas_pagas"], f"R$ {rel_conf['total_premio_quina']:,.2f}")
        m3.metric("Senas pagas", rel_conf["total_senas_pagas"], f"R$ {rel_conf['total_premio_sena']:,.2f}")
        m4.metric("Maior pontuação", f"{rel_conf['pontuacao_maxima']} acertos")

        f1, f2, f3, f4 = st.columns(4)
        f1.metric(
            "Custo total (20 × 9 dez.)",
            f"R$ {rel_conf['custo_total']:,.2f}",
            f"R$ {rel_conf['valor_aposta_9_dezenas']:,.2f} / aposta",
        )
        f2.metric("Retorno bruto", f"R$ {rel_conf['retorno_bruto']:,.2f}")
        f3.metric("Lucro / Prejuízo líquido", f"R$ {rel_conf['lucro_liquido']:,.2f}")
        f4.metric("ROI", f"{rel_conf['roi_pct']:.2f}%")

        st.markdown("**Resumo financeiro por faixa de premiação (múltiplo exato da aposta de 9 dezenas)**")
        df_fin = pd.DataFrame([
            {"Faixa": "Quadra (4 acertos)", "Prêmios Pagos": rel_conf["total_quadras_pagas"], "Prêmio Unit. (R$)": float(cfg["premio_quadra"]), "Subtotal (R$)": rel_conf["total_premio_quadra"]},
            {"Faixa": "Quina (5 acertos)", "Prêmios Pagos": rel_conf["total_quinas_pagas"], "Prêmio Unit. (R$)": float(cfg["premio_quina"]), "Subtotal (R$)": rel_conf["total_premio_quina"]},
            {"Faixa": "Sena / Prêmio Principal (6 acertos)", "Prêmios Pagos": rel_conf["total_senas_pagas"], "Prêmio Unit. (R$)": float(cfg["premio_sena"]), "Subtotal (R$)": rel_conf["total_premio_sena"]},
        ])
        st.dataframe(df_fin, use_container_width=True, hide_index=True)

        if rel_conf["melhores_apostas"]:
            st.markdown("**Aposta(s) com maior pontuação na conferência**")
            st.dataframe(pd.DataFrame(rel_conf["melhores_apostas"]), use_container_width=True, hide_index=True)

    st.subheader(f"Todas as {len(df_final)} apostas sugeridas de 9 dezenas")
    st.dataframe(df_final, use_container_width=True, hide_index=True)
    st.download_button(
        "Baixar CSV completo (20 apostas de 9 dezenas + conferência)",
        data=df_final.to_csv(index=False).encode("utf-8"),
        file_name="apostas_20_de_9.csv",
        mime="text/csv",
    )


def rodar_cli() -> None:
    parser = argparse.ArgumentParser(description="Analisa X concursos (ou auto), gera 20 apostas de 9 dezenas e confere financeiro.")
    parser.add_argument("--cli", action="store_true", help="Força modo linha de comando.")
    parser.add_argument("--nao-interativo", action="store_true", help="Não pergunta no terminal.")
    parser.add_argument("--modo-janela", choices=["perguntar", "auto", "fixo", "intervalo"], default="auto")
    parser.add_argument("--n-fixo", type=int, default=int(CONFIG_PADRAO["n_fixo"]))
    parser.add_argument("--n-min", type=int, default=int(CONFIG_PADRAO["n_min"]))
    parser.add_argument("--n-max", type=int, default=int(CONFIG_PADRAO["n_max"]))
    parser.add_argument("--step", type=int, default=int(CONFIG_PADRAO["step"]))
    parser.add_argument("--qtd-apostas", type=int, default=int(CONFIG_PADRAO["qtd_apostas"]))
    parser.add_argument("--seed", type=int, default=int(CONFIG_PADRAO["seed"]))
    parser.add_argument("--atualizar-cache", action="store_true")
    parser.add_argument("--resultado", type=str, default=str(CONFIG_PADRAO["resultado"]))
    parser.add_argument("--concurso-manual", type=str, default=str(CONFIG_PADRAO["concurso_manual"]))
    parser.add_argument("--data-manual", type=str, default=str(CONFIG_PADRAO["data_manual"]))
    parser.add_argument("--valor-aposta-simples", type=float, default=float(CONFIG_PADRAO["valor_aposta_simples"]))
    parser.add_argument("--premio-quadra", type=float, default=float(CONFIG_PADRAO["premio_quadra"]))
    parser.add_argument("--premio-quina", type=float, default=float(CONFIG_PADRAO["premio_quina"]))
    parser.add_argument("--premio-sena", type=float, default=float(CONFIG_PADRAO["premio_sena"]))
    args, _ = parser.parse_known_args()

    cfg = dict(CONFIG_PADRAO)
    cfg.update({
        "modo_janela": args.modo_janela,
        "n_fixo": args.n_fixo,
        "n_min": args.n_min,
        "n_max": args.n_max,
        "step": args.step,
        "qtd_apostas": args.qtd_apostas,
        "seed": args.seed,
        "atualizar_cache": args.atualizar_cache,
        "resultado": args.resultado,
        "concurso_manual": args.concurso_manual,
        "data_manual": args.data_manual,
        "valor_aposta_simples": args.valor_aposta_simples,
        "premio_quadra": args.premio_quadra,
        "premio_quina": args.premio_quina,
        "premio_sena": args.premio_sena,
    })

    df_hist, fonte, _, melhor, df_final, rel_conf = executar_pipeline(cfg, salvar=True)
    top = df_final.iloc[0]
    dezs = " ".join(f"{int(top[f'd{i}']):02d}" for i in range(1, DEZENAS_POR_APOSTA + 1))
    print(f"[OK] Fonte={fonte} | Histórico={len(df_hist)} | Janela N={melhor.n_janela} | Melhor aposta 9 dez.={dezs} (score={top['score']})")
    if rel_conf:
        print(
            f"[CONFERÊNCIA] Concurso #{rel_conf['concurso_conferido']} ({rel_conf['data_concurso']}) | "
            f"Resultado={' '.join(rel_conf['resultado'])}\n"
            f"  Quadras pagas: {rel_conf['total_quadras_pagas']} (R$ {rel_conf['total_premio_quadra']:,.2f})\n"
            f"  Quinas pagas : {rel_conf['total_quinas_pagas']} (R$ {rel_conf['total_premio_quina']:,.2f})\n"
            f"  Senas pagas  : {rel_conf['total_senas_pagas']} (R$ {rel_conf['total_premio_sena']:,.2f})\n"
            f"  Custo total  : R$ {rel_conf['custo_total']:,.2f} | Retorno: R$ {rel_conf['retorno_bruto']:,.2f} | "
            f"Líquido: R$ {rel_conf['lucro_liquido']:,.2f} ({rel_conf['roi_pct']:.2f}%)"
        )


def _em_runtime_streamlit() -> bool:
    if os.environ.get("STREAMLIT_SERVER_PORT") or "streamlit" in Path(sys.argv[0]).name.lower():
        return True
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return get_script_run_ctx() is not None
    except Exception:
        return False


if __name__ == "__main__":
    if "--cli" in sys.argv or not _em_runtime_streamlit():
        rodar_cli()
    else:
        rodar_streamlit()
