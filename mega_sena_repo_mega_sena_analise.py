#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mega-Sena — Tudo em Código (Streamlit Community Cloud + GitHub Actions)

Este arquivo reúne:
1. Carregamento e validação do histórico (cache local em data/megasena.csv + API pública).
2. Avaliação de janelas históricas N (modo automático 100..1000, fixo ou intervalo).
3. Geração de 1.667 combinações únicas de 6 dezenas (01..60) com explicação heurística.
4. Conferência completa contra o resultado do último concurso + balanço financeiro.
5. Interface Streamlit (quando executado via `streamlit run app.py`) e modo CLI/CI
   (`python app.py --cli --nao-interativo ...`).

Aviso estatístico: sorteios da Mega-Sena são eventos independentes e equiprováveis.
A análise histórica e o score composto têm caráter descritivo/heurístico e não
alteram a probabilidade real de acerto.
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
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import requests

# ==============================================================================
# CONFIGURAÇÃO CENTRAL (EDITE AQUI PARA DEIXAR TUDO PRONTO NO CÓDIGO)
# ==============================================================================
CONFIG_PADRAO: Dict[str, object] = {
    "modo_janela": "auto",               # "auto" | "fixo" | "intervalo"
    "n_fixo": 500,                       # Usado quando modo_janela == "fixo"
    "n_min": 100,                        # Limite inferior para "auto" ou "intervalo"
    "n_max": 1000,                       # Limite superior para "auto" ou "intervalo"
    "step": 1,                           # Passo da varredura de janelas
    "qtd_jogos": 1667,                   # Quantidade de combinações únicas
    "seed": 42,                          # Seed fixa para reprodutibilidade
    "atualizar_cache": False,            # True = tenta atualizar histórico online
    "resultado": "",                     # Ex.: "05 12 23 34 45 58"
    "valor_aposta": 5.00,                # Valor unitário da aposta simples (R$)
    "premio_quadra": 0.0,                # Prêmio unitário Quadra (R$)
    "premio_quina": 0.0,                 # Prêmio unitário Quina (R$)
    "premio_sena": 0.0,                  # Prêmio unitário Sena (R$)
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
    atraso_medio_top6: float
    pesos_dezenas: np.ndarray
    freq_dezenas: np.ndarray
    atraso_dezenas: np.ndarray


def parse_dezenas_texto(texto: str) -> List[int]:
    if not texto or not str(texto).strip():
        return []
    tokens = re.findall(r"\d+", str(texto))
    if len(tokens) != 6:
        raise ValueError(f"Informe exatamente 6 dezenas. Recebido: {texto!r}")
    dezenas = [int(t) for t in tokens]
    if any(d < 1 or d > 60 for d in dezenas):
        raise ValueError(f"Dezenas devem estar entre 1 e 60: {dezenas}")
    if len(set(dezenas)) != 6:
        raise ValueError(f"Dezenas não podem se repetir: {dezenas}")
    return sorted(dezenas)


def validar_historico(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["concurso", "d1", "d2", "d3", "d4", "d5", "d6"]
    faltantes = [c for c in cols if c not in df.columns]
    if faltantes:
        raise ValueError(f"Histórico inválido. Colunas faltando: {faltantes}")
    df = df.copy()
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
    return df[cols]


def _baixar_api(url: str, timeout: int = 25) -> Optional[pd.DataFrame]:
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": "mega-sena-app/1.0"})
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, list) or len(payload) < 100:
            return None
        linhas = []
        for item in payload:
            conc = item.get("concurso") or item.get("numero")
            dezs = item.get("dezenas") or item.get("listaDezenas")
            if conc is None or not dezs or len(dezs) != 6:
                continue
            ds = sorted(int(x) for x in dezs)
            linhas.append({"concurso": int(conc), "d1": ds[0], "d2": ds[1], "d3": ds[2], "d4": ds[3], "d5": ds[4], "d6": ds[5]})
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
    # Fallback mínimo sintético apenas para não quebrar primeira abertura sem rede/CSV
    rng = np.random.default_rng(123)
    linhas = []
    for c in range(1, 1051):
        ds = sorted(int(x) for x in rng.choice(np.arange(1, 61), size=6, replace=False))
        linhas.append({"concurso": c, "d1": ds[0], "d2": ds[1], "d3": ds[2], "d4": ds[3], "d5": ds[4], "d6": ds[5]})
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
    top6 = np.argsort(pesos)[::-1][:6]
    penalidade_soma = abs(float(somas.mean()) - 183.0) / 25.0
    pares_medio = float((sub % 2 == 0).sum(axis=1).mean())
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
        atraso_medio_top6=float(atraso[top6].mean()),
        pesos_dezenas=pesos,
        freq_dezenas=freq,
        atraso_dezenas=atraso,
    )


def avaliar_janelas(df_hist: pd.DataFrame, cfg: Dict[str, object]) -> Tuple[List[ResumoJanela], ResumoJanela]:
    total = len(df_hist)
    mat = df_hist[["d1", "d2", "d3", "d4", "d5", "d6"]].to_numpy(dtype=int)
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


def pontuar_combinacao(dezenas: Sequence[int], resumo: ResumoJanela) -> Tuple[float, Dict[str, float]]:
    idx = [d - 1 for d in dezenas]
    soma = float(sum(dezenas))
    pares = sum(1 for d in dezenas if d % 2 == 0)
    impares = 6 - pares
    freq_media = float(resumo.freq_dezenas[idx].mean())
    atraso_medio = float(resumo.atraso_dezenas[idx].mean())
    peso_medio = float(resumo.pesos_dezenas[idx].mean())
    faixas = [
        sum(1 for d in dezenas if 1 <= d <= 20),
        sum(1 for d in dezenas if 21 <= d <= 40),
        sum(1 for d in dezenas if 41 <= d <= 60),
    ]
    aderencia = 1.0 - (sum(abs(v - 2.0) for v in faixas) / 8.0)
    esperado = resumo.n_janela * 6.0 / 60.0
    score = (
        (freq_media / max(esperado, 1e-9)) * 25.0
        + (peso_medio * 60.0) * 20.0
        + (1.0 - abs(pares - 3.0) / 3.0) * 20.0
        + max(0.0, 1.0 - abs(soma - 183.0) / 45.0) * 20.0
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


def gerar_combinacoes(resumo: ResumoJanela, qtd_jogos: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    universo = np.arange(1, 61, dtype=int)
    p = resumo.pesos_dezenas / resumo.pesos_dezenas.sum()
    vistos = set()
    linhas = []
    tentativas = 0
    limite = qtd_jogos * 80
    while len(vistos) < qtd_jogos and tentativas < limite:
        tentativas += 1
        comb = tuple(sorted(int(x) for x in rng.choice(universo, size=6, replace=False, p=p)))
        if comb in vistos:
            continue
        if tentativas < limite * 0.7:
            soma = sum(comb)
            pares = sum(1 for d in comb if d % 2 == 0)
            if not (115 <= soma <= 255) or pares in (0, 6):
                continue
        vistos.add(comb)
        score, det = pontuar_combinacao(comb, resumo)
        linhas.append({
            "id_jogo": len(linhas) + 1,
            "d1": comb[0], "d2": comb[1], "d3": comb[2],
            "d4": comb[3], "d5": comb[4], "d6": comb[5],
            "janela_n_ref": resumo.n_janela,
            "score": round(score, 4),
            "soma": int(det["soma"]),
            "pares": int(det["pares"]),
            "impares": int(det["impares"]),
            "freq_media": round(det["freq_media"], 3),
            "atraso_medio": round(det["atraso_medio"], 3),
            "aderencia_faixas": round(det["aderencia_faixas"], 3),
        })
    df_jogos = pd.DataFrame(linhas).sort_values("score", ascending=False).reset_index(drop=True)
    df_jogos["id_jogo"] = np.arange(1, len(df_jogos) + 1)
    return df_jogos


def conferir_e_calcular(df_jogos: pd.DataFrame, cfg: Dict[str, object]) -> Tuple[pd.DataFrame, Optional[Dict[str, object]]]:
    res_txt = str(cfg.get("resultado", "") or "").strip()
    if not res_txt:
        return df_jogos, None
    resultado = parse_dezenas_texto(res_txt)
    res_set = set(resultado)
    valor_aposta = float(cfg.get("valor_aposta", 5.0))
    p_quadra = float(cfg.get("premio_quadra", 0.0))
    p_quina = float(cfg.get("premio_quina", 0.0))
    p_sena = float(cfg.get("premio_sena", 0.0))

    acertos, faixas, premios, hits_txt = [], [], [], []
    for r in df_jogos[["d1", "d2", "d3", "d4", "d5", "d6"]].itertuples(index=False):
        hit = sorted(res_set.intersection(r))
        q = len(hit)
        acertos.append(q)
        hits_txt.append(" ".join(f"{x:02d}" for x in hit))
        if q == 4:
            faixas.append("Quadra"); premios.append(p_quadra)
        elif q == 5:
            faixas.append("Quina"); premios.append(p_quina)
        elif q == 6:
            faixas.append("Sena"); premios.append(p_sena)
        else:
            faixas.append("Sem prêmio"); premios.append(0.0)

    df_c = df_jogos.copy()
    df_c["acertos"] = acertos
    df_c["dezenas_acertadas"] = hits_txt
    df_c["faixa_premio"] = faixas
    df_c["premio_recebido"] = np.round(premios, 2)

    dist = {str(k): int((df_c["acertos"] == k).sum()) for k in range(7)}
    max_pts = int(df_c["acertos"].max())
    top_df = df_c[df_c["acertos"] == max_pts]
    melhores = [
        {
            "id_jogo": int(row.id_jogo),
            "dezenas": f"{row.d1:02d} {row.d2:02d} {row.d3:02d} {row.d4:02d} {row.d5:02d} {row.d6:02d}",
            "acertos": int(row.acertos),
            "dezenas_acertadas": row.dezenas_acertadas or "-",
            "faixa_premio": row.faixa_premio,
            "premio_recebido": float(row.premio_recebido),
        }
        for row in top_df.itertuples(index=False)
    ]

    custo = len(df_c) * valor_aposta
    retorno = dist["4"] * p_quadra + dist["5"] * p_quina + dist["6"] * p_sena
    liquido = retorno - custo
    roi = (liquido / custo * 100.0) if custo > 0 else 0.0

    rel = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "resultado": [f"{d:02d}" for d in resultado],
        "distribuicao": dist,
        "quadra": dist["4"],
        "quina": dist["5"],
        "sena": dist["6"],
        "pontuacao_maxima": max_pts,
        "melhores_jogos": melhores,
        "custo_total": round(custo, 2),
        "retorno_bruto": round(retorno, 2),
        "lucro_liquido": round(liquido, 2),
        "roi_pct": round(roi, 2),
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
    df_final.to_csv(OUTPUT_DIR / "combinacoes_1667.csv", index=False)

    top = df_final.iloc[0]
    dezs = [int(top[f"d{i}"]) for i in range(1, 7)]
    melhor_payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "fonte": fonte,
        "total_concursos": len(df_hist),
        "modo_janela": cfg["modo_janela"],
        "janela_n": melhor.n_janela,
        "score_janela": round(melhor.score_janela, 4),
        "melhor_combinacao": {
            "id_jogo": int(top["id_jogo"]),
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
    (OUTPUT_DIR / "relatorio_melhor_combinacao.json").write_text(
        json.dumps(melhor_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if rel_conf is not None:
        (OUTPUT_DIR / "relatorio_conferencia.json").write_text(
            json.dumps(rel_conf, indent=2, ensure_ascii=False), encoding="utf-8"
        )


def executar_pipeline(cfg: Dict[str, object], salvar: bool = True):
    df_hist, fonte = carregar_historico(atualizar_cache=bool(cfg.get("atualizar_cache", False)))
    resumos, melhor = avaliar_janelas(df_hist, cfg)
    df_jogos = gerar_combinacoes(melhor, int(cfg.get("qtd_jogos", 1667)), int(cfg.get("seed", 42)))
    df_final, rel_conf = conferir_e_calcular(df_jogos, cfg)
    if salvar:
        salvar_arquivos(df_hist, fonte, melhor, df_final, rel_conf, cfg)
    return df_hist, fonte, resumos, melhor, df_final, rel_conf


def rodar_streamlit() -> None:
    import streamlit as st

    st.set_page_config(page_title="Mega-Sena — Análise & Conferência", layout="wide")
    st.title("Mega-Sena — Análise de Janelas, 1.667 Jogos e Conferência")
    st.caption(
        "Aviso estatístico: sorteios são independentes e equiprováveis. "
        "A pontuação e a janela N são heurísticas descritivas."
    )

    with st.sidebar:
        st.header("Configuração")
        modo = st.selectbox("Modo da janela", ["auto", "fixo", "intervalo"], index=0)
        n_fixo = st.number_input("N fixo (últimos resultados)", min_value=1, max_value=5000, value=int(CONFIG_PADRAO["n_fixo"]))
        n_min = st.number_input("N mínimo", min_value=1, max_value=5000, value=int(CONFIG_PADRAO["n_min"]))
        n_max = st.number_input("N máximo", min_value=1, max_value=5000, value=int(CONFIG_PADRAO["n_max"]))
        step = st.number_input("Passo (step)", min_value=1, max_value=200, value=int(CONFIG_PADRAO["step"]))
        qtd_jogos = st.number_input("Quantidade de jogos", min_value=10, max_value=5000, value=int(CONFIG_PADRAO["qtd_jogos"]))
        seed = st.number_input("Seed", min_value=0, max_value=999999, value=int(CONFIG_PADRAO["seed"]))
        atualizar_cache = st.checkbox("Atualizar histórico online", value=bool(CONFIG_PADRAO["atualizar_cache"]))

        st.divider()
        st.header("Conferência e Financeiro")
        resultado = st.text_input("Resultado (6 dezenas)", value=str(CONFIG_PADRAO["resultado"]), placeholder="05 12 23 34 45 58")
        valor_aposta = st.number_input("Valor da aposta (R$)", min_value=0.0, value=float(CONFIG_PADRAO["valor_aposta"]), step=0.5)
        premio_quadra = st.number_input("Prêmio Quadra (R$)", min_value=0.0, value=float(CONFIG_PADRAO["premio_quadra"]), step=50.0)
        premio_quina = st.number_input("Prêmio Quina (R$)", min_value=0.0, value=float(CONFIG_PADRAO["premio_quina"]), step=500.0)
        premio_sena = st.number_input("Prêmio Sena (R$)", min_value=0.0, value=float(CONFIG_PADRAO["premio_sena"]), step=10000.0)

        executar = st.button("Executar análise", type="primary", use_container_width=True)

    cfg = dict(CONFIG_PADRAO)
    cfg.update({
        "modo_janela": modo,
        "n_fixo": int(n_fixo),
        "n_min": int(n_min),
        "n_max": int(n_max),
        "step": int(step),
        "qtd_jogos": int(qtd_jogos),
        "seed": int(seed),
        "atualizar_cache": bool(atualizar_cache),
        "resultado": resultado,
        "valor_aposta": float(valor_aposta),
        "premio_quadra": float(premio_quadra),
        "premio_quina": float(premio_quina),
        "premio_sena": float(premio_sena),
    })

    csv_existente = OUTPUT_DIR / "combinacoes_1667.csv"
    if not executar and csv_existente.exists():
        st.info("Exibindo o último resultado salvo em `outputs/combinacoes_1667.csv`. Clique em **Executar análise** para recalcular.")
        df_final = pd.read_csv(csv_existente)
        rel_conf = None
        rel_path = OUTPUT_DIR / "relatorio_conferencia.json"
        if rel_path.exists():
            rel_conf = json.loads(rel_path.read_text(encoding="utf-8"))
        st.dataframe(df_final.head(100), use_container_width=True)
        if rel_conf:
            st.json(rel_conf)
        return

    try:
        df_hist, fonte, resumos, melhor, df_final, rel_conf = executar_pipeline(cfg, salvar=True)
    except Exception as exc:
        st.error(f"Erro na execução: {exc}")
        return

    top = df_final.iloc[0]
    dezs_top = " ".join(f"{int(top[f'd{i}']):02d}" for i in range(1, 7))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Concursos no histórico", len(df_hist))
    c2.metric("Janela N vencedora", melhor.n_janela)
    c3.metric("Melhor combinação", dezs_top)
    c4.metric("Score da melhor", f"{float(top['score']):.2f}")

    st.caption(f"Fonte: `{fonte}` | Modo: `{modo}` | Jogos gerados: `{len(df_final)}`")

    if len(resumos) > 1:
        df_j = pd.DataFrame([{"n_janela": r.n_janela, "score_janela": r.score_janela} for r in resumos])
        st.line_chart(df_j.set_index("n_janela"))

    if rel_conf is not None:
        st.subheader("Conferência e Resultado Financeiro")
        f1, f2, f3, f4 = st.columns(4)
        f1.metric("Quadra / Quina / Sena", f"{rel_conf['quadra']} / {rel_conf['quina']} / {rel_conf['sena']}")
        f2.metric("Pontuação máxima", f"{rel_conf['pontuacao_maxima']} acertos")
        f3.metric("Custo total", f"R$ {rel_conf['custo_total']:,.2f}")
        f4.metric("Líquido (ROI)", f"R$ {rel_conf['lucro_liquido']:,.2f} ({rel_conf['roi_pct']:.2f}%)")
        if rel_conf["melhores_jogos"]:
            st.dataframe(pd.DataFrame(rel_conf["melhores_jogos"][:25]), use_container_width=True)

    st.subheader("Combinações geradas")
    st.dataframe(df_final.head(200), use_container_width=True)
    st.download_button(
        "Baixar CSV completo",
        data=df_final.to_csv(index=False).encode("utf-8"),
        file_name="combinacoes_1667.csv",
        mime="text/csv",
    )


def rodar_cli() -> None:
    parser = argparse.ArgumentParser(description="Executa análise Mega-Sena via CLI/GitHub Actions.")
    parser.add_argument("--cli", action="store_true", help="Força modo linha de comando.")
    parser.add_argument("--nao-interativo", action="store_true", help="Não pergunta no terminal.")
    parser.add_argument("--modo-janela", choices=["perguntar", "auto", "fixo", "intervalo"], default="auto")
    parser.add_argument("--n-fixo", type=int, default=int(CONFIG_PADRAO["n_fixo"]))
    parser.add_argument("--n-min", type=int, default=int(CONFIG_PADRAO["n_min"]))
    parser.add_argument("--n-max", type=int, default=int(CONFIG_PADRAO["n_max"]))
    parser.add_argument("--step", type=int, default=int(CONFIG_PADRAO["step"]))
    parser.add_argument("--qtd-jogos", type=int, default=int(CONFIG_PADRAO["qtd_jogos"]))
    parser.add_argument("--seed", type=int, default=int(CONFIG_PADRAO["seed"]))
    parser.add_argument("--atualizar-cache", action="store_true")
    parser.add_argument("--resultado", type=str, default=str(CONFIG_PADRAO["resultado"]))
    parser.add_argument("--valor-aposta", type=float, default=float(CONFIG_PADRAO["valor_aposta"]))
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
        "qtd_jogos": args.qtd_jogos,
        "seed": args.seed,
        "atualizar_cache": args.atualizar_cache,
        "resultado": args.resultado,
        "valor_aposta": args.valor_aposta,
        "premio_quadra": args.premio_quadra,
        "premio_quina": args.premio_quina,
        "premio_sena": args.premio_sena,
    })

    if not args.nao_interativo and args.modo_janela == "perguntar" and sys.stdin and sys.stdin.isatty():
        resp = input("Modo da janela [auto / fixo / intervalo]: ").strip().lower()
        if resp in ("fixo", "intervalo", "auto"):
            cfg["modo_janela"] = resp

    df_hist, fonte, _, melhor, df_final, rel_conf = executar_pipeline(cfg, salvar=True)
    top = df_final.iloc[0]
    dezs = " ".join(f"{int(top[f'd{i}']):02d}" for i in range(1, 7))
    print(f"[OK] Fonte={fonte} | Histórico={len(df_hist)} | Janela N={melhor.n_janela} | Melhor={dezs} (score={top['score']})")
    if rel_conf:
        print(
            f"[CONFERÊNCIA] Q/Q/S={rel_conf['quadra']}/{rel_conf['quina']}/{rel_conf['sena']} | "
            f"Max={rel_conf['pontuacao_maxima']} | Líquido=R$ {rel_conf['lucro_liquido']:,.2f} ({rel_conf['roi_pct']:.2f}%)"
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
