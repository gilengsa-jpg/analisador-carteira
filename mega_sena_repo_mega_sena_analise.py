#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Análise Estatística de Janelas Históricas (N = 100..1000) da Mega-Sena,
Geração de 1.667 Combinações Únicas de 6 Dezenas e Conferência Financeira.

Aviso estatístico: sorteios da Mega-Sena são eventos independentes e
equiprováveis. A análise histórica e o score composto têm caráter
exclusivamente descritivo/heurístico e não alteram a probabilidade real
de acerto de nenhuma combinação.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import requests

# ==============================================================================
# ÁREA DE CONFIGURAÇÃO RÁPIDA (pode ser sobrescrita via CLI ou GitHub Actions)
# ==============================================================================
RESULTADO_ULTIMO_CONCURSO: str = ""   # Ex.: "05 12 23 34 45 58" ou "5,12,23,34,45,58"
VALOR_APOSTA_PADRAO: float = 5.00     # Custo unitário de 1 jogo simples de 6 dezenas (R$)
PREMIO_QUADRA_PADRAO: float = 0.0     # Prêmio unitário da Quadra (4 acertos) em R$
PREMIO_QUINA_PADRAO: float = 0.0      # Prêmio unitário da Quina (5 acertos) em R$
PREMIO_SENA_PADRAO: float = 0.0       # Prêmio unitário da Sena (6 acertos) em R$

QTD_JOGOS_PADRAO: int = 1667
N_MIN_PADRAO: int = 100
N_MAX_PADRAO: int = 1000
STEP_PADRAO: int = 1
SEED_PADRAO: int = 42

DEFAULT_CACHE_PATH = Path("data/megasena.csv")
DEFAULT_OUTPUT_DIR = Path("outputs")

# Fontes públicas de fallback para histórico da Mega-Sena (formato JSON)
DEFAULT_API_URLS = [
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
    pesos_dezenas: np.ndarray  # shape (60,), índice 0 = dezena 01
    freq_dezenas: np.ndarray   # shape (60,)
    atraso_dezenas: np.ndarray # shape (60,)


def parse_dezenas_texto(texto: str) -> List[int]:
    """Extrai e valida exatamente 6 dezenas únicas entre 1 e 60."""
    if not texto or not texto.strip():
        return []
    tokens = re.findall(r"\d+", texto)
    if len(tokens) != 6:
        raise ValueError(
            f"O resultado deve conter exatamente 6 dezenas. Recebido ({len(tokens)}): {texto!r}"
        )
    dezenas = [int(t) for t in tokens]
    if any(d < 1 or d > 60 for d in dezenas):
        raise ValueError(f"Todas as dezenas devem estar entre 1 e 60. Recebido: {dezenas}")
    if len(set(dezenas)) != 6:
        raise ValueError(f"As 6 dezenas devem ser únicas (sem repetição). Recebido: {dezenas}")
    return sorted(dezenas)


def validar_dataframe_historico(df: pd.DataFrame) -> pd.DataFrame:
    """Valida integridade do histórico: colunas concurso + d1..d6, valores 1..60 únicos."""
    colunas_esperadas = ["concurso", "d1", "d2", "d3", "d4", "d5", "d6"]
    faltantes = [c for c in colunas_esperadas if c not in df.columns]
    if faltantes:
        raise ValueError(f"CSV inválido. Colunas ausentes: {faltantes}")

    df = df.copy()
    for c in colunas_esperadas:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df = df.dropna(subset=colunas_esperadas).copy()
    for c in colunas_esperadas:
        df[c] = df[c].astype(int)

    # Garante 6 dezenas únicas entre 1 e 60 em cada linha
    dezenas_cols = ["d1", "d2", "d3", "d4", "d5", "d6"]
    mat = df[dezenas_cols].to_numpy()
    valid_range = (mat >= 1).all(axis=1) & (mat <= 60).all(axis=1)
    valid_unique = np.array([len(set(row)) == 6 for row in mat], dtype=bool)
    df = df[valid_range & valid_unique].copy()

    # Ordena as 6 dezenas de cada concurso e os concursos em ordem crescente
    mat_sorted = np.sort(df[dezenas_cols].to_numpy(), axis=1)
    df[dezenas_cols] = mat_sorted
    df = df.drop_duplicates(subset=["concurso"], keep="last").sort_values("concurso").reset_index(drop=True)

    if df.empty:
        raise ValueError("Nenhum concurso válido restou após a validação.")
    return df[colunas_esperadas]


def _baixar_historico_api(url: str, timeout: int = 30) -> Optional[pd.DataFrame]:
    """Tenta baixar histórico completo via endpoint JSON público."""
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": "mega-sena-analyzer/1.0"})
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, list) or len(payload) < 100:
            return None

        linhas: List[Dict[str, int]] = []
        for item in payload:
            concurso = item.get("concurso") or item.get("numero")
            dezenas = item.get("dezenas") or item.get("listaDezenas")
            if concurso is None or not dezenas or len(dezenas) != 6:
                continue
            ds = sorted(int(x) for x in dezenas)
            linhas.append(
                {
                    "concurso": int(concurso),
                    "d1": ds[0],
                    "d2": ds[1],
                    "d3": ds[2],
                    "d4": ds[3],
                    "d5": ds[4],
                    "d6": ds[5],
                }
            )
        if not linhas:
            return None
        return validar_dataframe_historico(pd.DataFrame(linhas))
    except Exception as exc:
        print(f"[AVISO] Falha ao consultar fonte {url}: {exc}")
        return None


def carregar_ou_atualizar_historico(
    cache_path: Path,
    fonte_url: Optional[str] = None,
    atualizar_cache: bool = False,
) -> Tuple[pd.DataFrame, str]:
    """Carrega histórico do cache local ou baixa da API configurável e salva cache."""
    if cache_path.exists() and not atualizar_cache:
        print(f"[INFO] Carregando histórico do cache local: {cache_path}")
        df = pd.read_csv(cache_path)
        return validar_dataframe_historico(df), f"cache_local:{cache_path}"

    urls = [fonte_url] if fonte_url else list(DEFAULT_API_URLS)
    for url in urls:
        if not url:
            continue
        print(f"[INFO] Tentando baixar histórico de: {url}")
        df_api = _baixar_historico_api(url)
        if df_api is not None and not df_api.empty:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            df_api.to_csv(cache_path, index=False)
            print(f"[INFO] Cache atualizado em {cache_path} ({len(df_api)} concursos).")
            return df_api, f"api:{url}"

    if cache_path.exists():
        print(f"[AVISO] Falha ao atualizar online; usando cache existente: {cache_path}")
        df = pd.read_csv(cache_path)
        return validar_dataframe_historico(df), f"cache_fallback:{cache_path}"

    raise RuntimeError(
        "Não foi possível carregar o histórico da Mega-Sena. "
        "Forneça um arquivo CSV válido em data/megasena.csv (colunas: concurso,d1,d2,d3,d4,d5,d6) "
        "ou informe --fonte-url acessível."
    )


def calcular_metricas_janela(mat_dezenas: np.ndarray, n_janela: int) -> ResumoJanela:
    """
    Calcula estatísticas descritivas dos últimos N concursos:
    - frequência absoluta de cada dezena (01..60)
    - atraso (quantos concursos desde a última aparição dentro da janela)
    - desvio em relação à expectativa uniforme (N * 6 / 60)
    - equilíbrio par/ímpar e soma média
    """
    sub = mat_dezenas[-n_janela:]
    freq = np.bincount(sub.ravel(), minlength=61)[1:61].astype(float)

    # Atraso: distância do último concurso da janela (0 = saiu no último sorteio)
    atraso = np.full(60, float(n_janela), dtype=float)
    for idx_from_end in range(n_janela):
        sorteio = sub[n_janela - 1 - idx_from_end]
        for d in sorteio:
            if atraso[d - 1] == float(n_janela):
                atraso[d - 1] = float(idx_from_end)

    esperado = n_janela * 6.0 / 60.0
    std_binom = math.sqrt(max(1e-9, esperado * (1.0 - 6.0 / 60.0)))
    z_freq = (freq - esperado) / std_binom

    # Combina frequência (estabilidade/presença) e atraso moderado (sem viés extremo)
    atraso_norm = (atraso - atraso.mean()) / (atraso.std() + 1e-9)
    raw_score_dezenas = 0.65 * z_freq + 0.35 * np.tanh(atraso_norm)

    # Pesos positivos suaves para amostragem ponderada
    pesos = np.exp(0.35 * np.clip(raw_score_dezenas, -3.0, 3.0))
    pesos = pesos / pesos.sum()

    somas = sub.sum(axis=1).astype(float)
    soma_media = float(somas.mean())
    soma_desvio = float(somas.std())
    pares_medio = float((sub % 2 == 0).sum(axis=1).mean())
    desvio_freq_norm = float(np.mean(np.abs(z_freq)))

    top6_idx = np.argsort(pesos)[::-1][:6]
    atraso_medio_top6 = float(atraso[top6_idx].mean())

    # Score heurístico da janela: premia equilíbrio de paridade (próximo de 3.0),
    # soma próxima à média teórica (183.0) e dispersão informativa moderada.
    penalidade_soma = abs(soma_media - 183.0) / 25.0
    penalidade_par = abs(pares_medio - 3.0) / 1.0
    bonus_sinal = float(np.mean(np.sort(raw_score_dezenas)[::-1][:10]))
    score_janela = 50.0 + 18.0 * bonus_sinal - 8.0 * penalidade_soma - 10.0 * penalidade_par

    return ResumoJanela(
        n_janela=n_janela,
        score_janela=score_janela,
        soma_media=soma_media,
        soma_desvio=soma_desvio,
        pares_medio=pares_medio,
        desvio_freq_norm=desvio_freq_norm,
        atraso_medio_top6=atraso_medio_top6,
        pesos_dezenas=pesos,
        freq_dezenas=freq,
        atraso_dezenas=atraso,
    )


def varrer_janelas(
    df: pd.DataFrame,
    n_min: int,
    n_max: int,
    step: int,
) -> Tuple[List[ResumoJanela], ResumoJanela]:
    """Varre todas as janelas N entre n_min e n_max (limitadas ao total disponível)."""
    total = len(df)
    if total < n_min:
        raise ValueError(
            f"O histórico possui apenas {total} concursos, menor que --n-min ({n_min})."
        )
    n_max_efetivo = min(n_max, total)
    mat_dezenas = df[["d1", "d2", "d3", "d4", "d5", "d6"]].to_numpy(dtype=int)

    janelas: List[ResumoJanela] = []
    valores_n = list(range(n_min, n_max_efetivo + 1, step))
    for i, n in enumerate(valores_n, start=1):
        janelas.append(calcular_metricas_janela(mat_dezenas, n))
        if i % 100 == 0 or i == len(valores_n):
            print(f"[INFO] Varredura de janelas: {i}/{len(valores_n)} (N atual={n})")

    melhor = max(janelas, key=lambda r: r.score_janela)
    return janelas, melhor


def pontuar_combinacao(dezenas: Sequence[int], resumo: ResumoJanela) -> Tuple[float, Dict[str, float]]:
    """
    Calcula o score composto heurístico de uma combinação de 6 dezenas
    dentro da janela N de referência.
    """
    idx = [d - 1 for d in dezenas]
    soma = float(sum(dezenas))
    pares = sum(1 for d in dezenas if d % 2 == 0)
    impares = 6 - pares

    freq_vals = resumo.freq_dezenas[idx]
    atraso_vals = resumo.atraso_dezenas[idx]
    peso_vals = resumo.pesos_dezenas[idx]

    # Distribuição por 3 faixas (1-20, 21-40, 41-60) e 4 quadrantes (1-15, 16-30, 31-45, 46-60)
    faixas = {
        "f1": sum(1 for d in dezenas if 1 <= d <= 20),
        "f2": sum(1 for d in dezenas if 21 <= d <= 40),
        "f3": sum(1 for d in dezenas if 41 <= d <= 60),
    }
    aderencia_faixas = 1.0 - (sum(abs(v - 2.0) for v in faixas.values()) / 8.0)

    # Penalidades suaves por desvios extremos de soma e paridade
    dist_soma = abs(soma - 183.0) / 45.0
    dist_par = abs(pares - 3.0) / 3.0

    # Normalização da qualidade das dezenas
    esperado_freq = resumo.n_janela * 6.0 / 60.0
    freq_media = float(freq_vals.mean())
    atraso_medio = float(atraso_vals.mean())
    score_freq = (freq_media / max(esperado_freq, 1e-9)) * 25.0
    score_peso = float(peso_vals.mean() * 60.0) * 20.0
    score_par = (1.0 - dist_par) * 20.0
    score_soma = max(0.0, 1.0 - dist_soma) * 20.0
    score_faixas = max(0.0, aderencia_faixas) * 15.0

    score_total = score_freq + score_peso + score_par + score_soma + score_faixas

    detalhes = {
        "soma": soma,
        "pares": float(pares),
        "impares": float(impares),
        "freq_media": freq_media,
        "atraso_medio": atraso_medio,
        "aderencia_faixas": float(aderencia_faixas),
        "faixas_1_20": float(faixas["f1"]),
        "faixas_21_40": float(faixas["f2"]),
        "faixas_41_60": float(faixas["f3"]),
    }
    return float(score_total), detalhes


def gerar_combinacoes_unicas(
    resumo: ResumoJanela,
    qtd_jogos: int,
    seed: int,
) -> pd.DataFrame:
    """
    Gera exatamente `qtd_jogos` combinações únicas de 6 dezenas (01..60),
    usando amostragem ponderada pelos pesos da janela vencedora + filtros de
    sanidade (com relaxamento automático caso necessário para atingir a meta).
    """
    rng = np.random.default_rng(seed)
    universo = np.arange(1, 61, dtype=int)
    p = resumo.pesos_dezenas / resumo.pesos_dezenas.sum()

    jogos_set: set[Tuple[int, ...]] = set()
    linhas: List[Dict[str, object]] = []

    max_tentativas = qtd_jogos * 80
    tentativas = 0

    while len(jogos_set) < qtd_jogos and tentativas < max_tentativas:
        tentativas += 1
        comb = tuple(sorted(int(x) for x in rng.choice(universo, size=6, replace=False, p=p)))
        if comb in jogos_set:
            continue

        # Filtros suaves na fase inicial para favorecer equilíbrio
        if tentativas < max_tentativas * 0.7:
            soma = sum(comb)
            pares = sum(1 for d in comb if d % 2 == 0)
            if not (115 <= soma <= 255):
                continue
            if pares == 0 or pares == 6:
                continue

        jogos_set.add(comb)
        score, det = pontuar_combinacao(comb, resumo)
        linhas.append(
            {
                "id_jogo": len(linhas) + 1,
                "d1": comb[0],
                "d2": comb[1],
                "d3": comb[2],
                "d4": comb[3],
                "d5": comb[4],
                "d6": comb[5],
                "janela_n_ref": resumo.n_janela,
                "score": round(score, 4),
                "soma": int(det["soma"]),
                "pares": int(det["pares"]),
                "impares": int(det["impares"]),
                "freq_media": round(det["freq_media"], 3),
                "atraso_medio": round(det["atraso_medio"], 3),
                "aderencia_faixas": round(det["aderencia_faixas"], 3),
            }
        )

    if len(linhas) < qtd_jogos:
        raise RuntimeError(
            f"Não foi possível gerar {qtd_jogos} combinações únicas (geradas: {len(linhas)})."
        )

    df_jogos = pd.DataFrame(linhas).sort_values("score", ascending=False).reset_index(drop=True)
    df_jogos["id_jogo"] = np.arange(1, len(df_jogos) + 1)
    return df_jogos


def conferir_jogos_e_financeiro(
    df_jogos: pd.DataFrame,
    resultado: List[int],
    valor_aposta: float,
    premio_quadra: float,
    premio_quina: float,
    premio_sena: float,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Confere todos os jogos contra o resultado informado e calcula o balanço financeiro."""
    res_set = set(resultado)
    acertos_lista: List[int] = []
    faixas_lista: List[str] = []
    premios_lista: List[float] = []
    dezenas_acertadas_lista: List[str] = []

    for row in df_jogos[["d1", "d2", "d3", "d4", "d5", "d6"]].itertuples(index=False):
        hit = sorted(res_set.intersection(row))
        qtd = len(hit)
        acertos_lista.append(qtd)
        dezenas_acertadas_lista.append(" ".join(f"{x:02d}" for x in hit))
        if qtd == 4:
            faixas_lista.append("Quadra")
            premios_lista.append(premio_quadra)
        elif qtd == 5:
            faixas_lista.append("Quina")
            premios_lista.append(premio_quina)
        elif qtd == 6:
            faixas_lista.append("Sena")
            premios_lista.append(premio_sena)
        else:
            faixas_lista.append("Sem prêmio")
            premios_lista.append(0.0)

    df_conf = df_jogos.copy()
    df_conf["acertos"] = acertos_lista
    df_conf["dezenas_acertadas"] = dezenas_acertadas_lista
    df_conf["faixa_premio"] = faixas_lista
    df_conf["premio_recebido"] = np.round(premios_lista, 2)

    dist_acertos = {str(k): int((df_conf["acertos"] == k).sum()) for k in range(7)}
    qtd_quadras = dist_acertos["4"]
    qtd_quinas = dist_acertos["5"]
    qtd_senas = dist_acertos["6"]

    max_acertos = int(df_conf["acertos"].max())
    df_top = df_conf[df_conf["acertos"] == max_acertos].copy()
    melhores_jogos = []
    for r in df_top.itertuples(index=False):
        melhores_jogos.append(
            {
                "id_jogo": int(r.id_jogo),
                "dezenas": [int(r.d1), int(r.d2), int(r.d3), int(r.d4), int(r.d5), int(r.d6)],
                "dezenas_formatadas": f"{r.d1:02d} {r.d2:02d} {r.d3:02d} {r.d4:02d} {r.d5:02d} {r.d6:02d}",
                "acertos": int(r.acertos),
                "dezenas_acertadas": r.dezenas_acertadas,
                "faixa_premio": r.faixa_premio,
                "premio_recebido": float(r.premio_recebido),
            }
        )

    custo_total = len(df_conf) * valor_aposta
    retorno_bruto = (qtd_quadras * premio_quadra) + (qtd_quinas * premio_quina) + (qtd_senas * premio_sena)
    lucro_liquido = retorno_bruto - custo_total
    roi_pct = (lucro_liquido / custo_total * 100.0) if custo_total > 0 else 0.0

    relatorio = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "resultado_conferido": [f"{d:02d}" for d in resultado],
        "qtd_jogos_conferidos": int(len(df_conf)),
        "distribuicao_acertos": dist_acertos,
        "premiados": {
            "quadra_4_acertos": qtd_quadras,
            "quina_5_acertos": qtd_quinas,
            "sena_6_acertos": qtd_senas,
        },
        "pontuacao_maxima": max_acertos,
        "jogos_maior_pontuacao": melhores_jogos,
        "financeiro": {
            "valor_aposta_unitario": round(valor_aposta, 2),
            "custo_total": round(custo_total, 2),
            "premio_quadra_unitario": round(premio_quadra, 2),
            "premio_quina_unitario": round(premio_quina, 2),
            "premio_sena_unitario": round(premio_sena, 2),
            "retorno_bruto": round(retorno_bruto, 2),
            "lucro_prejuizo_liquido": round(lucro_liquido, 2),
            "roi_percentual": round(roi_pct, 2),
        },
    }
    return df_conf, relatorio


def salvar_relatorios_melhor_combinacao(
    output_dir: Path,
    fonte_dados: str,
    total_concursos: int,
    melhor_janela: ResumoJanela,
    df_jogos: pd.DataFrame,
    seed: int,
) -> Dict[str, object]:
    """Salva relatorio_melhor_combinacao.json e .md explicando a escolha."""
    top = df_jogos.iloc[0]
    dezenas = [int(top[f"d{i}"]) for i in range(1, 7)]
    dezenas_fmt = " ".join(f"{d:02d}" for d in dezenas)

    payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "fonte_dados": fonte_dados,
        "total_concursos_historico": total_concursos,
        "seed": seed,
        "janela_vencedora_n": melhor_janela.n_janela,
        "score_janela_vencedora": round(melhor_janela.score_janela, 4),
        "melhor_combinacao": {
            "id_jogo": int(top["id_jogo"]),
            "dezenas": dezenas,
            "dezenas_formatadas": dezenas_fmt,
            "score": float(top["score"]),
            "soma": int(top["soma"]),
            "pares": int(top["pares"]),
            "impares": int(top["impares"]),
            "freq_media": float(top["freq_media"]),
            "atraso_medio": float(top["atraso_medio"]),
            "aderencia_faixas": float(top["aderencia_faixas"]),
        },
        "aviso_estatistico": (
            "Sorteios da Mega-Sena são independentes e equiprováveis. "
            "A escolha da combinação e da janela N baseia-se em critérios heurísticos "
            "e estatística descritiva, não aumentando a probabilidade real de acerto."
        ),
    }

    json_path = output_dir / "relatorio_melhor_combinacao.json"
    md_path = output_dir / "relatorio_melhor_combinacao.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    md = f"""# Relatório — Melhor Combinação da Mega-Sena

> **Aviso estatístico:** sorteios da Mega-Sena são eventos independentes e equiprováveis. Este resultado usa **critério heurístico** sobre estatística descritiva e não altera a probabilidade matemática real de acerto.

## Combinação Destacada
- **Dezenas:** `{dezenas_fmt}` (ID do jogo: `#{int(top['id_jogo'])}`)
- **Janela vencedora (`N`):** últimos **{melhor_janela.n_janela}** concursos (de {total_concursos} disponíveis)
- **Score composto da combinação:** **{float(top['score']):.4f}**
- **Score da janela `N={melhor_janela.n_janela}`:** **{melhor_janela.score_janela:.4f}**

## Por que ela foi escolhida
- **Soma das dezenas:** `{int(top['soma'])}` (próxima à referência teórica de `183`)
- **Equilíbrio Par/Ímpar:** `{int(top['pares'])}` pares / `{int(top['impares'])}` ímpares
- **Frequência média na janela `N={melhor_janela.n_janela}`:** `{float(top['freq_media']):.3f}` aparições por dezena
- **Atraso médio na janela:** `{float(top['atraso_medio']):.3f}` concursos
- **Aderência às faixas (01–20, 21–40, 41–60):** `{float(top['aderencia_faixas']):.3f}`

## Metadados da Execução
- **Fonte de dados:** `{fonte_dados}`
- **Seed reprodutível:** `{seed}`
- **Total de jogos gerados:** `{len(df_jogos)}`
"""
    md_path.write_text(md, encoding="utf-8")
    return payload


def salvar_relatorios_conferencia(output_dir: Path, relatorio: Dict[str, object]) -> None:
    """Salva relatorio_conferencia.json e .md com acertos e resultado financeiro."""
    json_path = output_dir / "relatorio_conferencia.json"
    md_path = output_dir / "relatorio_conferencia.md"
    json_path.write_text(json.dumps(relatorio, indent=2, ensure_ascii=False), encoding="utf-8")

    fin = relatorio["financeiro"]
    prem = relatorio["premiados"]
    dist = relatorio["distribuicao_acertos"]
    res_fmt = " ".join(relatorio["resultado_conferido"])

    linhas_top = []
    for j in relatorio["jogos_maior_pontuacao"][:20]:
        linhas_top.append(
            f"| #{j['id_jogo']} | `{j['dezenas_formatadas']}` | {j['acertos']} | "
            f"`{j['dezenas_acertadas'] or '-'}` | {j['faixa_premio']} | R$ {j['premio_recebido']:,.2f} |"
        )
    if len(relatorio["jogos_maior_pontuacao"]) > 20:
        linhas_top.append(
            f"| ... | *(mais {len(relatorio['jogos_maior_pontuacao']) - 20} jogos empatados)* | "
            f"{relatorio['pontuacao_maxima']} | - | - | - |"
        )

    md = f"""# Relatório de Conferência e Resultado Financeiro

- **Resultado conferido:** `{res_fmt}`
- **Total de jogos conferidos:** `{relatorio['qtd_jogos_conferidos']}`
- **Pontuação máxima atingida:** **{relatorio['pontuacao_maxima']} acertos**

## Quantidade de Jogos Premiados
- **Quadra (4 acertos):** `{prem['quadra_4_acertos']}`
- **Quina (5 acertos):** `{prem['quina_5_acertos']}`
- **Sena / Prêmio Principal (6 acertos):** `{prem['sena_6_acertos']}`

## Distribuição Completa de Acertos (Auditoria)
| Acertos | Quantidade de Jogos |
| :---: | :---: |
| 0 | {dist['0']} |
| 1 | {dist['1']} |
| 2 | {dist['2']} |
| 3 | {dist['3']} |
| 4 (Quadra) | {dist['4']} |
| 5 (Quina) | {dist['5']} |
| 6 (Sena) | {dist['6']} |

## Jogo(s) com Maior Pontuação
| ID | Dezenas | Acertos | Dezenas Acertadas | Faixa | Prêmio |
| :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(linhas_top)}

## Resultado Financeiro
- **Valor unitário da aposta:** R$ {fin['valor_aposta_unitario']:,.2f}
- **Custo total:** R$ {fin['custo_total']:,.2f}
- **Prêmio unitário Quadra:** R$ {fin['premio_quadra_unitario']:,.2f}
- **Prêmio unitário Quina:** R$ {fin['premio_quina_unitario']:,.2f}
- **Prêmio unitário Sena:** R$ {fin['premio_sena_unitario']:,.2f}
- **Retorno bruto:** R$ {fin['retorno_bruto']:,.2f}
- **Lucro / Prejuízo líquido:** **R$ {fin['lucro_prejuizo_liquido']:,.2f}**
- **ROI:** **{fin['roi_percentual']:,.2f}%**
"""
    md_path.write_text(md, encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analisador Mega-Sena (janelas N=100..1000) com geração de 1.667 jogos e conferência financeira."
    )
    parser.add_argument("--cache-path", type=Path, default=DEFAULT_CACHE_PATH, help="Caminho do CSV de cache local.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Diretório de saída.")
    parser.add_argument("--fonte-url", type=str, default=None, help="URL opcional JSON com histórico completo.")
    parser.add_argument("--atualizar-cache", action="store_true", help="Força nova tentativa de download online.")
    parser.add_argument("--n-min", type=int, default=N_MIN_PADRAO, help="Tamanho mínimo da janela N (padrão: 100).")
    parser.add_argument("--n-max", type=int, default=N_MAX_PADRAO, help="Tamanho máximo da janela N (padrão: 1000).")
    parser.add_argument("--step", type=int, default=STEP_PADRAO, help="Passo da varredura entre N_min e N_max.")
    parser.add_argument("--qtd-jogos", type=int, default=QTD_JOGOS_PADRAO, help="Quantidade de combinações únicas.")
    parser.add_argument("--seed", type=int, default=SEED_PADRAO, help="Seed fixa para reprodutibilidade.")

    # Conferência e financeiro
    parser.add_argument(
        "--resultado",
        type=str,
        default=RESULTADO_ULTIMO_CONCURSO,
        help='Resultado do concurso (ex.: "05 12 23 34 45 58").',
    )
    parser.add_argument("--valor-aposta", type=float, default=VALOR_APOSTA_PADRAO, help="Custo unitário do jogo (R$).")
    parser.add_argument("--premio-quadra", type=float, default=PREMIO_QUADRA_PADRAO, help="Prêmio unitário Quadra (R$).")
    parser.add_argument("--premio-quina", type=float, default=PREMIO_QUINA_PADRAO, help="Prêmio unitário Quina (R$).")
    parser.add_argument("--premio-sena", type=float, default=PREMIO_SENA_PADRAO, help="Prêmio unitário Sena (R$).")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    df_hist, fonte = carregar_ou_atualizar_historico(
        cache_path=args.cache_path,
        fonte_url=args.fonte_url,
        atualizar_cache=args.atualizar_cache,
    )
    print(f"[INFO] Histórico validado: {len(df_hist)} concursos (último: #{int(df_hist['concurso'].max())}).")

    _, melhor_janela = varrer_janelas(df_hist, args.n_min, args.n_max, args.step)
    print(
        f"[INFO] Janela vencedora: N={melhor_janela.n_janela} "
        f"(score_janela={melhor_janela.score_janela:.4f})"
    )

    df_jogos = gerar_combinacoes_unicas(melhor_janela, args.qtd_jogos, args.seed)
    resumo_melhor = salvar_relatorios_melhor_combinacao(
        output_dir=args.output_dir,
        fonte_dados=fonte,
        total_concursos=len(df_hist),
        melhor_janela=melhor_janela,
        df_jogos=df_jogos,
        seed=args.seed,
    )

    mc = resumo_melhor["melhor_combinacao"]
    print("\n" + "=" * 72)
    print(f" MELHOR COMBINAÇÃO: {mc['dezenas_formatadas']} (Jogo #{mc['id_jogo']})")
    print(f" Janela vencedora : N = {melhor_janela.n_janela} últimos concursos")
    print(f" Score composto   : {mc['score']:.4f} | Soma: {mc['soma']} | Par/Ímpar: {mc['pares']}/{mc['impares']}")
    print("=" * 72)

    df_export = df_jogos
    if args.resultado and args.resultado.strip():
        dezenas_res = parse_dezenas_texto(args.resultado)
        df_export, rel_conf = conferir_jogos_e_financeiro(
            df_jogos=df_jogos,
            resultado=dezenas_res,
            valor_aposta=args.valor_aposta,
            premio_quadra=args.premio_quadra,
            premio_quina=args.premio_quina,
            premio_sena=args.premio_sena,
        )
        salvar_relatorios_conferencia(args.output_dir, rel_conf)
        fin = rel_conf["financeiro"]
        prem = rel_conf["premiados"]
        print("\n[CONFERÊNCIA CONCLUÍDA]")
        print(f"  Resultado       : {' '.join(rel_conf['resultado_conferido'])}")
        print(f"  Quadra / Quina / Sena: {prem['quadra_4_acertos']} / {prem['quina_5_acertos']} / {prem['sena_6_acertos']}")
        print(f"  Pontuação máx.  : {rel_conf['pontuacao_maxima']} acertos ({len(rel_conf['jogos_maior_pontuacao'])} jogo(s))")
        print(
            f"  Custo: R$ {fin['custo_total']:,.2f} | Retorno: R$ {fin['retorno_bruto']:,.2f} | "
            f"Líquido: R$ {fin['lucro_prejuizo_liquido']:,.2f} ({fin['roi_percentual']:,.2f}%)"
        )
    else:
        print("\n[INFO] Nenhum --resultado informado. Pulei o módulo de conferência financeira.")

    csv_out = args.output_dir / "combinacoes_1667.csv"
    df_export.to_csv(csv_out, index=False)
    print(f"\n[OK] Arquivos salvos em: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
