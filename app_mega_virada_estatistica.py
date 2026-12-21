import streamlit as st
import pandas as pd
import numpy as np
import requests
from collections import Counter
from itertools import combinations

st.set_page_config(
    page_title="Analisador Estatístico Mega-Sena & Mega da Virada",
    page_icon="🍀",
    layout="wide"
)

# ==========================================
# DADOS OFICIAIS DA MEGA DA VIRADA (2009–2025)
# ==========================================
MEGA_VIRADA_HISTORICO = [
    {"Edição": 2009, "Concurso": 1140, "Dezenas": [10, 27, 40, 46, 49, 58]},
    {"Edição": 2010, "Concurso": 1245, "Dezenas": [2, 10, 34, 37, 43, 50]},
    {"Edição": 2011, "Concurso": 1350, "Dezenas": [3, 4, 29, 36, 45, 55]},
    {"Edição": 2012, "Concurso": 1455, "Dezenas": [14, 32, 33, 36, 41, 52]},
    {"Edição": 2013, "Concurso": 1560, "Dezenas": [20, 30, 36, 38, 47, 53]},
    {"Edição": 2014, "Concurso": 1665, "Dezenas": [1, 5, 11, 16, 20, 56]},
    {"Edição": 2015, "Concurso": 1775, "Dezenas": [2, 18, 31, 42, 51, 56]},
    {"Edição": 2016, "Concurso": 1890, "Dezenas": [5, 11, 22, 24, 51, 53]},
    {"Edição": 2017, "Concurso": 2000, "Dezenas": [3, 6, 10, 17, 34, 37]},
    {"Edição": 2018, "Concurso": 2110, "Dezenas": [5, 10, 12, 18, 25, 33]},
    {"Edição": 2019, "Concurso": 2220, "Dezenas": [3, 35, 38, 40, 57, 58]},
    {"Edição": 2020, "Concurso": 2330, "Dezenas": [17, 20, 22, 35, 41, 42]},
    {"Edição": 2021, "Concurso": 2440, "Dezenas": [12, 15, 23, 32, 33, 46]},
    {"Edição": 2022, "Concurso": 2550, "Dezenas": [4, 5, 10, 34, 58, 59]},
    {"Edição": 2023, "Concurso": 2670, "Dezenas": [21, 24, 33, 41, 48, 56]},
    {"Edição": 2024, "Concurso": 2810, "Dezenas": [1, 17, 19, 29, 50, 57]},
    {"Edição": 2025, "Concurso": 2955, "Dezenas": [9, 13, 21, 32, 33, 59]},
]

# Preços oficiais vigentes em 2026 (R$ 6,00 aposta simples)
PRECOS_2026 = {
    6: 6.00,
    7: 42.00,
    8: 168.00,
    9: 504.00,
}

# ==========================================
# BUSCA DOS ÚLTIMOS 100 SORTEIOS (API CAIXA / FALLBACK)
# ==========================================
@st.cache_data(ttl=3600)
def buscar_ultimos_sorteios(qtd=100):
    """Tenta buscar os últimos `qtd` sorteios na API pública de loterias; retorna DataFrame e status."""
    urls_base = [
        "https://loteriascaixa-api.herokuapp.com/api/megasena",
        "https://servicebus2.caixa.gov.br/portaldeloterias/api/megasena",
    ]
    # 1) API comunitária que retorna lista completa ou últimos concursos
    try:
        r = requests.get(urls_base[0], timeout=12)
        if r.status_code == 200:
            dados = r.json()
            if isinstance(dados, list) and len(dados) >= qtd:
                dados_ord = sorted(dados, key=lambda x: int(x.get("concurso", 0)), reverse=True)[:qtd]
                linhas = []
                for d in dados_ord:
                    dezs = sorted([int(n) for n in d.get("dezenas", [])])
                    if len(dezs) == 6:
                        linhas.append({
                            "Concurso": int(d["concurso"]),
                            "Data": d.get("data", ""),
                            "Dezenas": dezs,
                        })
                if linhas:
                    return pd.DataFrame(linhas), f"Carregados {len(linhas)} sorteios via API pública."
    except Exception:
        pass

    # 2) Fallback: API oficial da Caixa (último concurso + consulta sequencial resumida)
    try:
        r_ult = requests.get(urls_base[1], timeout=10, verify=True)
        if r_ult.status_code == 200:
            ult = r_ult.json()
            num_ult = int(ult["numero"])
            linhas = []
            for c in range(num_ult, max(0, num_ult - qtd), -1):
                try:
                    rc = requests.get(f"{urls_base[1]}/{c}", timeout=5, verify=True)
                    if rc.status_code == 200:
                        jc = rc.json()
                        dezs = sorted([int(n) for n in jc.get("listaDezenas", [])])
                        if len(dezs) == 6:
                            linhas.append({
                                "Concurso": int(jc["numero"]),
                                "Data": jc.get("dataApuracao", ""),
                                "Dezenas": dezs,
                            })
                except Exception:
                    continue
            if linhas:
                return pd.DataFrame(linhas), f"Carregados {len(linhas)} sorteios via API da Caixa."
    except Exception:
        pass

    return pd.DataFrame(), "Sem conexão com as APIs externas no momento — usando apenas o histórico da Mega da Virada (2009–2025) ou CSV enviado."

# ==========================================
# ANÁLISE ESTATÍSTICA E PADRÕES
# ==========================================
def analisar_padroes(lista_dezenas):
    """Recebe lista de listas com 6 dezenas e devolve frequências, pares, somas, paridade e quadrantes."""
    todas = [n for jogo in lista_dezenas for n in jogo]
    freq = pd.Series(Counter(todas)).reindex(range(1, 61), fill_value=0).sort_index()

    pares_cnt = Counter()
    somas = []
    qtd_pares = []
    qtd_baixos = []  # 1..30
    consecutivos = 0
    for jogo in lista_dezenas:
        j = sorted(jogo)
        somas.append(sum(j))
        qtd_pares.append(sum(1 for n in j if n % 2 == 0))
        qtd_baixos.append(sum(1 for n in j if n <= 30))
        if any(j[i + 1] - j[i] == 1 for i in range(len(j) - 1)):
            consecutivos += 1
        for p in combinations(j, 2):
            pares_cnt[p] += 1

    df_freq = pd.DataFrame({
        "Dezena": freq.index,
        "Frequência": freq.values,
    }).sort_values(by=["Frequência", "Dezena"], ascending=[False, True]).reset_index(drop=True)

    df_pares = pd.DataFrame(
        [{"Par": f"{a:02d}-{b:02d}", "A": a, "B": b, "Ocorrências": c} for (a, b), c in pares_cnt.most_common(25)]
    )

    resumo = {
        "Total Jogos": len(lista_dezenas),
        "Soma Média": float(np.mean(somas)) if somas else 183.0,
        "Soma P25–P75": (float(np.percentile(somas, 25)), float(np.percentile(somas, 75))) if somas else (150.0, 215.0),
        "Pares Médio": float(np.mean(qtd_pares)) if qtd_pares else 3.0,
        "Baixos (01–30) Médio": float(np.mean(qtd_baixos)) if qtd_baixos else 3.0,
        "% com Consecutivos": (consecutivos / max(len(lista_dezenas), 1)) * 100.0,
    }
    return df_freq, df_pares, resumo

def gerar_jogo_equilibrado(tamanho, pesos_dezenas, soma_min, soma_max, pares_permitidos, seed=None, existentes=None):
    """
    Gera um jogo de `tamanho` dezenas (6, 7, 8 ou 9) respeitando equilíbrio estatístico:
    - Amostragem ponderada entre frequência combinada (Virada + últimos 100) e base uniforme (evita vício extremo)
    - Filtro de paridade, faixa de soma proporcional ao tamanho e ausência de jogos duplicados
    """
    rng = np.random.default_rng(seed)
    dezenas = np.arange(1, 61)
    probs = np.array([pesos_dezenas[n] for n in dezenas], dtype=float)
    probs = probs / probs.sum()

    existentes = existentes or set()
    fator_soma = tamanho / 6.0
    s_min = soma_min * fator_soma
    s_max = soma_max * fator_soma

    for _ in range(3000):
        escolha = tuple(sorted(rng.choice(dezenas, size=tamanho, replace=False, p=probs).tolist()))
        if escolha in existentes:
            continue
        pares = sum(1 for n in escolha if n % 2 == 0)
        baixos = sum(1 for n in escolha if n <= 30)
        soma = sum(escolha)
        # Checa equilíbrio de pares e metades (01-30 vs 31-60)
        if pares in pares_permitidos and (int(tamanho * 0.25) <= baixos <= int(np.ceil(tamanho * 0.75))):
            if s_min <= soma <= s_max:
                return escolha

    # Fallback se filtro estiver muito restrito
    escolha = tuple(sorted(rng.choice(dezenas, size=tamanho, replace=False, p=probs).tolist()))
    return escolha

# ==========================================
# INTERFACE STREAMLIT
# ==========================================
st.title("🍀 Analisador Estatístico — Mega da Virada & Últimos 100 Sorteios")
st.caption(
    "Aviso estatístico: sorteios da Mega-Sena são eventos independentes e equiprováveis. "
    "Os padrões abaixo organizam frequências históricas e filtros de equilíbrio combinatório — sem garantia de prêmio."
)

st.sidebar.header("⚙️ Configuração dos Jogos (Conforme Planilha)")
qtd_6 = st.sidebar.number_input("Jogos com 6 números (R$ 6,00 cada)", min_value=0, max_value=50, value=14, step=1)
qtd_7 = st.sidebar.number_input("Jogos com 7 números (R$ 42,00 cada)", min_value=0, max_value=50, value=10, step=1)
qtd_8 = st.sidebar.number_input("Jogos com 8 números (R$ 168,00 cada)", min_value=0, max_value=50, value=5, step=1)
qtd_9 = st.sidebar.number_input("Jogos com 9 números (R$ 504,00 cada)", min_value=0, max_value=50, value=2, step=1)

st.sidebar.divider()
peso_virada = st.sidebar.slider("Peso da Mega da Virada (2009–2025)", 0.0, 1.0, 0.55, 0.05)
peso_ult100 = st.sidebar.slider("Peso dos últimos 100 sorteios", 0.0, 1.0, 0.35, 0.05)
peso_uniforme = st.sidebar.slider("Peso de aleatoriedade pura (anti-viés)", 0.0, 1.0, 0.10, 0.05)
semente = st.sidebar.number_input("Semente aleatória (reprodutibilidade)", min_value=0, value=2026, step=1)

arquivo_csv = st.sidebar.file_uploader("Opcional: enviar CSV com últimos 100 sorteios", type=["csv"])

# Carregamento dos dados
df_virada = pd.DataFrame(MEGA_VIRADA_HISTORICO)
jogos_virada = df_virada["Dezenas"].tolist()

if arquivo_csv is not None:
    df_csv = pd.read_csv(arquivo_csv)
    cols_num = [c for c in df_csv.columns if c.lower() not in ("concurso", "data", "edicao", "edição")]
    jogos_ult100 = []
    for _, row in df_csv.iterrows():
        vals = [int(row[c]) for c in cols_num[:6] if pd.notna(row[c])]
        if len(vals) == 6:
            jogos_ult100.append(sorted(vals))
    status_ult = f"Carregados {len(jogos_ult100)} sorteios via CSV enviado."
else:
    df_ult100, status_ult = buscar_ultimos_sorteios(100)
    jogos_ult100 = df_ult100["Dezenas"].tolist() if not df_ult100.empty else []

st.info(f"**Base Mega da Virada:** {len(jogos_virada)} edições (2009–2025) | **Base Recente:** {status_ult}")

# Análises
df_freq_v, df_pares_v, res_v = analisar_padroes(jogos_virada)
if jogos_ult100:
    df_freq_u, df_pares_u, res_u = analisar_padroes(jogos_ult100)
else:
    df_freq_u = pd.DataFrame({"Dezena": range(1, 61), "Frequência": 0})
    df_pares_u = pd.DataFrame(columns=["Par", "A", "B", "Ocorrências"])
    res_u = res_v

# Pesos combinados por dezena (01..60)
fv_norm = df_freq_v.set_index("Dezena")["Frequência"]
fv_norm = fv_norm / max(fv_norm.sum(), 1)
fu_norm = df_freq_u.set_index("Dezena")["Frequência"]
fu_norm = (fu_norm / fu_norm.sum()) if fu_norm.sum() > 0 else pd.Series(1 / 60.0, index=range(1, 61))
unif = pd.Series(1 / 60.0, index=range(1, 61))

soma_w = max(peso_virada + peso_ult100 + peso_uniforme, 1e-9)
pesos_comb = ((peso_virada * fv_norm) + (peso_ult100 * fu_norm) + (peso_uniforme * unif)) / soma_w

# Resumo Financeiro da Planilha
total_6 = qtd_6 * PRECOS_2026[6]
total_7 = qtd_7 * PRECOS_2026[7]
total_8 = qtd_8 * PRECOS_2026[8]
total_9 = qtd_9 * PRECOS_2026[9]
total_geral = total_6 + total_7 + total_8 + total_9

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("6 números", f"{qtd_6} jogos", f"R$ {total_6:,.2f}")
m2.metric("7 números", f"{qtd_7} jogos", f"R$ {total_7:,.2f}")
m3.metric("8 números", f"{qtd_8} jogos", f"R$ {total_8:,.2f}")
m4.metric("9 números", f"{qtd_9} jogos", f"R$ {total_9:,.2f}")
m5.metric("Investimento Total", f"{qtd_6+qtd_7+qtd_8+qtd_9} jogos", f"R$ {total_geral:,.2f}")

tab_sug, tab_vir, tab_ult, tab_pares = st.tabs([
    "🎯 Jogos Sugeridos",
    "🎉 Mega da Virada (2009–2025)",
    "📈 Últimos 100 Sorteios",
    "🔗 Pares Mais Frequentes",
])

with tab_sug:
    st.subheader("Gerador de Combinações Equilibradas")
    if st.button("🔄 Gerar Sugestões Agora", type="primary"):
        st.session_state["seed_run"] = int(st.session_state.get("seed_run", semente)) + 1

    seed_atual = int(st.session_state.get("seed_run", semente))
    soma_min_6, soma_max_6 = res_v["Soma P25–P75"]
    planos = [
        (6, qtd_6, {2, 3, 4}),
        (7, qtd_7, {3, 4}),
        (8, qtd_8, {3, 4, 5}),
        (9, qtd_9, {3, 4, 5, 6}),
    ]

    linhas_jogos = []
    usados = set()
    for tam, qtd, pares_ok in planos:
        for i in range(1, qtd + 1):
            jogo = gerar_jogo_equilibrado(
                tam, pesos_comb, soma_min_6, soma_max_6, pares_ok,
                seed=seed_atual + tam * 100 + i, existentes=usados
            )
            usados.add(jogo)
            linhas_jogos.append({
                "Tipo": f"{tam} números",
                "Jogo #": i,
                "Dezenas": " - ".join(f"{n:02d}" for n in jogo),
                "Soma": sum(jogo),
                "Pares": sum(1 for n in jogo if n % 2 == 0),
                "Ímpares": sum(1 for n in jogo if n % 2 != 0),
                "01–30": sum(1 for n in jogo if n <= 30),
                "31–60": sum(1 for n in jogo if n > 30),
                "Custo (R$)": PRECOS_2026[tam],
            })

    df_sug = pd.DataFrame(linhas_jogos)
    st.dataframe(df_sug, use_container_width=True, hide_index=True)

    csv_bytes = df_sug.to_csv(index=False, sep=";").encode("utf-8-sig")
    st.download_button(
        "⬇️ Baixar Jogos em CSV (Excel)",
        data=csv_bytes,
        file_name="sugestoes_mega_virada_2026.csv",
        mime="text/csv",
    )

with tab_vir:
    st.subheader("Frequência das Dezenas — Mega da Virada (2009–2025)")
    c1, c2, c3 = st.columns(3)
    c1.metric("Soma Média", f"{res_v['Soma Média']:.1f}")
    c2.metric("Média de Pares", f"{res_v['Pares Médio']:.2f}")
    c3.metric("% com Consecutivos", f"{res_v['% com Consecutivos']:.1f}%")
    st.bar_chart(df_freq_v.set_index("Dezena")["Frequência"])
    st.dataframe(df_freq_v.head(20), use_container_width=True, hide_index=True)

with tab_ult:
    st.subheader("Frequência das Dezenas — Últimos 100 Sorteios")
    if jogos_ult100:
        c1, c2, c3 = st.columns(3)
        c1.metric("Soma Média", f"{res_u['Soma Média']:.1f}")
        c2.metric("Média de Pares", f"{res_u['Pares Médio']:.2f}")
        c3.metric("% com Consecutivos", f"{res_u['% com Consecutivos']:.1f}%")
        st.bar_chart(df_freq_u.set_index("Dezena")["Frequência"])
        st.dataframe(df_freq_u.head(20), use_container_width=True, hide_index=True)
    else:
        st.warning("Envie um arquivo CSV na barra lateral ou verifique o acesso à internet para carregar os últimos 100 sorteios.")

with tab_pares:
    st.subheader("Duplas que Mais Saíram Juntas")
    cp1, cp2 = st.columns(2)
    with cp1:
        st.markdown("**Mega da Virada (2009–2025)**")
        st.dataframe(df_pares_v.head(15), use_container_width=True, hide_index=True)
    with cp2:
        st.markdown("**Últimos 100 Sorteios**")
        if not df_pares_u.empty:
            st.dataframe(df_pares_u.head(15), use_container_width=True, hide_index=True)
        else:
            st.info("Aguardando dados dos últimos 100 sorteios.")
