with open("lotofacil_app.py", "r", encoding="utf-8") as f:
    src = f.read()

# Identify why it might fail to pick the latest contest as reference:
# 1. `@st.cache_data(ttl=1800)` caches results for 30 minutes even when `janela_concursos` changes or new draws occur, unless `limpar_cache` is clicked.
# 2. In `buscar_concursos_api`: when `dados` is a list from `loteriascaixa-api.herokuapp.com`, `regs` is built from `dados` and then `/latest` is fetched. If `dados` already had older items or `/latest` wasn't merged cleanly, or if `servicebus2.caixa.gov.br` returns a dict without `numero`/`concurso` or fails `verify=False`, or if `df.tail(qtd_desejada)` is taken when `dados` wasn't sorted ascending properly before `tail`, or if `st.session_state["resultado_wf"]` keeps old results when `iniciar` isn't re-triggered after changing `janela_concursos` or `fonte_dados`.
# 3. Also in `parse_linhas_manuais`: if lines are pasted in descending order (newest first), `sort_values("Concurso")` fixes numeric contests, but if `idx_auto` is used without contest numbers, `idx_auto` increases top-to-bottom so the last line becomes the highest `Concurso` (which works if newest is last, but if newest is first, `idx_auto` makes first line = 1 and last line = N, making the oldest draw look like the latest!). Let's inspect and make it rock-solid:
#    - Always fetch `/latest` (or `servicebus2.caixa.gov.br/portaldeloterias/api/lotofacil` + `.../lotofacil/{n}`) to discover the true latest contest number `ultimo_num`.
#    - Ensure ascending sort by `Concurso` and take `.tail(qtd_desejada)` right at the end, explicitly displaying `Concurso {ultimo_num}` and its date/numbers as the reference.
#    - Also include `qtd_desejada` in `@st.cache_data(ttl=300, show_spinner=False)` and automatically re-run when `janela_concursos` or `fonte_dados` changes, plus a button to force fresh fetch bypassing cache.

updated_code = '''import streamlit as st
import pandas as pd
import numpy as np
import requests
import io
from datetime import datetime

st.set_page_config(page_title="Analisador Estatístico Lotofácil (Walk-Forward)", layout="wide")

st.title("🍀 Analisador Estatístico Walk-Forward — Lotofácil")
st.markdown(
    "Avalia os concursos históricos em **validação sequencial (walk-forward)**: parte do concurso mais antigo da janela, "
    "testa múltiplas táticas estatísticas no concurso seguinte e recalibra os pesos a cada novo sorteio até o **último concurso disponível**. "
    "Ao final, seleciona **10 dezenas fixas** e distribui as **15 dezenas restantes em 3 jogos exclusivos (5 cada)**, "
    "cobrindo **todas as 25 dezenas do volante**."
)

# ==========================================
# 1. PARÂMETROS NA BARRA LATERAL
# ==========================================
st.sidebar.header("⚙️ Configuração da Análise")

janela_concursos = st.sidebar.selectbox(
    "Quantidade de últimos concursos para analisar:",
    options=[10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
    index=4,  # Padrão: 50 concursos
    help="Escolha de 10 em 10 até os últimos 100 concursos, sempre terminando no último concurso."
)

fonte_dados = st.sidebar.radio(
    "Fonte dos resultados da Lotofácil:",
    options=["Automática (API Caixa / Espelhos)", "Colar ou Enviar CSV manualmente"]
)

texto_manual = ""
arquivo_csv = None
ordem_manual_mais_recente_primeiro = False
if fonte_dados == "Colar ou Enviar CSV manualmente":
    arquivo_csv = st.sidebar.file_uploader("Enviar arquivo CSV (Concurso + 15 dezenas)", type=["csv", "txt"])
    texto_manual = st.sidebar.text_area(
        "Ou cole os resultados (1 concurso por linha, 15 dezenas separadas por espaço, vírgula ou traço):",
        height=140,
        placeholder="Ex:\\n3250: 01 02 04 05 07 09 10 12 14 15 18 20 21 23 25\\n3251: 02 03 05 06 08 10 11 13 15 16 19 20 22 24 25"
    )
    ordem_manual_mais_recente_primeiro = st.sidebar.checkbox(
        "Colar sem nº de concurso do mais recente para o mais antigo",
        value=False,
        help="Marque apenas se colar linhas sem número de concurso começando pelo sorteio mais novo."
    )

col_btn1, col_btn2 = st.sidebar.columns([2, 1])
with col_btn1:
    iniciar = st.button("🚀 Iniciar Análise", type="primary", use_container_width=True)
with col_btn2:
    limpar_cache = st.button("🔄 Atualizar", help="Limpa o cache e busca o último concurso atualizado", use_container_width=True)

if limpar_cache:
    st.cache_data.clear()
    iniciar = True

# ==========================================
# 2. COLETA E PARSER DOS CONCURSOS
# ==========================================
def _extrair_registro_api(item):
    if not isinstance(item, dict):
        return None
    conc_raw = item.get("concurso") or item.get("numero")
    dezs_raw = item.get("dezenas") or item.get("listaDezenas") or []
    dt = str(item.get("data") or item.get("dataApuracao") or "").strip()
    try:
        conc = int(conc_raw)
    except (TypeError, ValueError):
        return None
    dezs = []
    for d in dezs_raw:
        try:
            val = int(str(d).strip())
            if 1 <= val <= 25:
                dezs.append(val)
        except (TypeError, ValueError):
            continue
    dezs = sorted(list(dict.fromkeys(dezs)))
    if conc > 0 and len(dezs) == 15:
        return {"Concurso": conc, "Data": dt, "Dezenas": dezs}
    return None

def parse_linhas_manuais(txt, uploaded_file, mais_recente_primeiro=False):
    conteudo = ""
    if uploaded_file is not None:
        conteudo = uploaded_file.getvalue().decode("utf-8", errors="ignore")
    elif txt:
        conteudo = txt
    if not conteudo.strip():
        return pd.DataFrame()

    linhas_validas = [ln.strip() for ln in conteudo.strip().splitlines() if ln.strip()]
    if mais_recente_primeiro:
        linhas_validas = list(reversed(linhas_validas))

    registros = []
    idx_auto = 1
    for linha in linhas_validas:
        nums = [int(x) for x in pd.Series(linha).str.findall(r"\\d+").iloc[0]]
        if len(nums) >= 16:
            conc = nums[0]
            dezenas = sorted(list(dict.fromkeys([n for n in nums[1:] if 1 <= n <= 25])))[:15]
        else:
            conc = idx_auto
            dezenas = sorted(list(dict.fromkeys([n for n in nums if 1 <= n <= 25])))[:15]
        if len(dezenas) == 15:
            registros.append({"Concurso": conc, "Data": "", "Dezenas": dezenas})
            idx_auto += 1
    if not registros:
        return pd.DataFrame()
    df = pd.DataFrame(registros).drop_duplicates(subset=["Concurso"], keep="last").sort_values("Concurso").reset_index(drop=True)
    return df

@st.cache_data(ttl=300, show_spinner=False)
def buscar_concursos_api(qtd_desejada):
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    regs_map = {}
    fontes_usadas = []

    # 1) Tenta endpoint oficial / espelho mais recente primeiro para garantir o último concurso real
    endpoints_latest = [
        ("https://servicebus2.caixa.gov.br/portaldeloterias/api/lotofacil", "API Oficial Caixa"),
        ("https://loteriascaixa-api.herokuapp.com/api/lotofacil/latest", "API Loterias Caixa (/latest)"),
    ]
    ultimo_concurso_detectado = None

    for url, label in endpoints_latest:
        try:
            r = requests.get(url, headers=headers, timeout=10, verify=False)
            if r.status_code == 200:
                payload = r.json()
                if isinstance(payload, dict):
                    rec = _extrair_registro_api(payload)
                    if rec:
                        regs_map[rec["Concurso"]] = rec
                        ultimo_concurso_detectado = max(ultimo_concurso_detectado or 0, rec["Concurso"])
                        fontes_usadas.append(label)
                        break
                elif isinstance(payload, list) and len(payload) > 0:
                    for it in payload:
                        rec = _extrair_registro_api(it)
                        if rec:
                            regs_map[rec["Concurso"]] = rec
                            ultimo_concurso_detectado = max(ultimo_concurso_detectado or 0, rec["Concurso"])
                    if regs_map:
                        fontes_usadas.append(label)
                        break
        except Exception:
            continue

    # 2) Se detectamos o último concurso pela API oficial, busca os concursos anteriores até qtd_desejada
    if ultimo_concurso_detectado is not None:
        inicio = max(1, ultimo_concurso_detectado - qtd_desejada + 1)
        faltantes = [c for c in range(inicio, ultimo_concurso_detectado + 1) if c not in regs_map]
        if faltantes:
            # Tenta primeiro lista completa do espelho para economizar chamadas
            try:
                rl = requests.get("https://loteriascaixa-api.herokuapp.com/api/lotofacil", headers=headers, timeout=12, verify=False)
                if rl.status_code == 200 and isinstance(rl.json(), list):
                    for it in rl.json():
                        rec = _extrair_registro_api(it)
                        if rec and inicio <= rec["Concurso"] <= ultimo_concurso_detectado:
                            regs_map.setdefault(rec["Concurso"], rec)
            except Exception:
                pass

            # Completa quaisquer concursos que ainda faltem direto na API oficial
            for c_num in range(inicio, ultimo_concurso_detectado + 1):
                if c_num in regs_map:
                    continue
                try:
                    rc = requests.get(
                        f"https://servicebus2.caixa.gov.br/portaldeloterias/api/lotofacil/{c_num}",
                        headers=headers,
                        timeout=6,
                        verify=False,
                    )
                    if rc.status_code == 200 and isinstance(rc.json(), dict):
                        rec = _extrair_registro_api(rc.json())
                        if rec:
                            regs_map[rec["Concurso"]] = rec
                except Exception:
                    continue

        if len(regs_map) >= 5:
            df = (
                pd.DataFrame(list(regs_map.values()))
                .drop_duplicates(subset=["Concurso"], keep="last")
                .sort_values("Concurso")
                .tail(qtd_desejada)
                .reset_index(drop=True)
            )
            origem_desc = " + ".join(dict.fromkeys(fontes_usadas)) or "API Lotofácil"
            return df, f"{origem_desc} (Atualizado até Concurso {int(df.iloc[-1][\'Concurso\'])})"

    # 3) Fallback caso endpoint /latest não tenha respondido
    try:
        r = requests.get("https://loteriascaixa-api.herokuapp.com/api/lotofacil", headers=headers, timeout=12, verify=False)
        if r.status_code == 200 and isinstance(r.json(), list):
            for it in r.json():
                rec = _extrair_registro_api(it)
                if rec:
                    regs_map[rec["Concurso"]] = rec
            if len(regs_map) >= 5:
                df = (
                    pd.DataFrame(list(regs_map.values()))
                    .drop_duplicates(subset=["Concurso"], keep="last")
                    .sort_values("Concurso")
                    .tail(qtd_desejada)
                    .reset_index(drop=True)
                )
                return df, f"API Loterias Caixa (Último Concurso {int(df.iloc[-1][\'Concurso\'])})"
    except Exception:
        pass

    return pd.DataFrame(), "Falha na coleta online"

# ==========================================
# 3. MOTOR WALK-FORWARD DE TÁTICAS (1 A 25)
# ==========================================
PRIMOS = {2, 3, 5, 7, 11, 13, 17, 19, 23}
MOLDURA = {1, 2, 3, 4, 5, 6, 10, 11, 15, 16, 20, 21, 22, 23, 24, 25}
FIBONACCI = {1, 2, 3, 5, 8, 13, 21}

def pontuar_taticas_no_passo(historico_df):
    n_hist = len(historico_df)
    todas_dezenas = list(range(1, 26))
    ultimo_sorteio = set(historico_df.iloc[-1]["Dezenas"])

    freq_total = {d: 0 for d in todas_dezenas}
    for dezs in historico_df["Dezenas"]:
        for d in dezs:
            freq_total[d] += 1

    rec_df = historico_df.tail(min(5, n_hist))
    freq_rec = {d: 0 for d in todas_dezenas}
    for dezs in rec_df["Dezenas"]:
        for d in dezs:
            freq_rec[d] += 1

    atraso = {d: 0 for d in todas_dezenas}
    for d in todas_dezenas:
        cnt = 0
        for dezs in reversed(historico_df["Dezenas"].tolist()):
            if d in dezs:
                break
            cnt += 1
        atraso[d] = cnt

    trans_saiu = {d: [0, 0] for d in todas_dezenas}
    trans_nao_saiu = {d: [0, 0] for d in todas_dezenas}
    lista_hist = historico_df["Dezenas"].tolist()
    if len(lista_hist) >= 2:
        for i in range(len(lista_hist) - 1):
            s_ant = set(lista_hist[i])
            s_prox = set(lista_hist[i + 1])
            for d in todas_dezenas:
                if d in s_ant:
                    trans_saiu[d][1] += 1
                    if d in s_prox:
                        trans_saiu[d][0] += 1
                else:
                    trans_nao_saiu[d][1] += 1
                    if d in s_prox:
                        trans_nao_saiu[d][0] += 1

    taticas_scores = {
        "T1_Frequencia_Historica": {},
        "T2_Momento_Recente_5c": {},
        "T3_Reversao_Atraso": {},
        "T4_Cadeia_Markov_Transicao": {},
        "T5_Repeticao_Ultimo_Sorteio": {},
        "T6_Equilibrio_Estrutural": {},
    }

    for d in todas_dezenas:
        taticas_scores["T1_Frequencia_Historica"][d] = freq_total[d] / max(n_hist, 1)
        taticas_scores["T2_Momento_Recente_5c"][d] = freq_rec[d] / max(len(rec_df), 1)
        taticas_scores["T3_Reversao_Atraso"][d] = min(atraso[d] / 5.0, 1.5)

        if d in ultimo_sorteio:
            num, den = trans_saiu[d]
            prob = (num + 0.6) / (den + 1.0)
        else:
            num, den = trans_nao_saiu[d]
            prob = (num + 0.6) / (den + 1.0)
        taticas_scores["T4_Cadeia_Markov_Transicao"][d] = prob
        taticas_scores["T5_Repeticao_Ultimo_Sorteio"][d] = 0.62 if d in ultimo_sorteio else 0.38

        bonus_est = 0.0
        if d in MOLDURA: bonus_est += 0.35
        if d in PRIMOS: bonus_est += 0.25
        if d in FIBONACCI: bonus_est += 0.20
        taticas_scores["T6_Equilibrio_Estrutural"][d] = bonus_est + 0.20 * (freq_total[d] / max(n_hist, 1))

    return taticas_scores

def executar_walk_forward(df_concursos):
    df_concursos = df_concursos.sort_values("Concurso").reset_index(drop=True)
    n = len(df_concursos)
    nomes_taticas = [
        "T1_Frequencia_Historica",
        "T2_Momento_Recente_5c",
        "T3_Reversao_Atraso",
        "T4_Cadeia_Markov_Transicao",
        "T5_Repeticao_Ultimo_Sorteio",
        "T6_Equilibrio_Estrutural",
    ]
    acertos_taticas = {t: [] for t in nomes_taticas}
    historico_passos = []

    for t in range(1, n):
        hist_ate_agora = df_concursos.iloc[:t]
        real_t = set(df_concursos.iloc[t]["Dezenas"])
        conc_t = int(df_concursos.iloc[t]["Concurso"])

        scores_t = pontuar_taticas_no_passo(hist_ate_agora)
        passo_info = {"Concurso Testado": conc_t, "Base Anterior": f"{t} conc."}

        for tat in nomes_taticas:
            top15_tat = sorted(scores_t[tat].keys(), key=lambda x: (-scores_t[tat][x], x))[:15]
            hits = len(set(top15_tat).intersection(real_t))
            acertos_taticas[tat].append(hits)
            passo_info[tat] = hits

        historico_passos.append(passo_info)

    resumo_taticas = []
    pesos_aprendidos = {}
    for tat in nomes_taticas:
        arr = np.array(acertos_taticas[tat], dtype=float)
        media_hits = float(arr.mean()) if len(arr) > 0 else 9.0
        premiados = int(np.sum(arr >= 11))
        max_hits = int(arr.max()) if len(arr) > 0 else 0
        peso = max(0.05, (media_hits - 7.5) ** 2 + premiados * 0.25)
        pesos_aprendidos[tat] = peso
        resumo_taticas.append({
            "Tática Avaliada": tat,
            "Média Acertos (em 15)": round(media_hits, 2),
            "Máx. Acertos": max_hits,
            "Testes com 11+ pts": premiados,
            "Peso Aprendido": round(peso, 3)
        })

    soma_pesos = sum(pesos_aprendidos.values())
    for tat in pesos_aprendidos:
        pesos_aprendidos[tat] /= soma_pesos

    df_resumo_tat = pd.DataFrame(resumo_taticas).sort_values("Média Acertos (em 15)", ascending=False).reset_index(drop=True)
    df_resumo_tat["Importância (%)"] = (df_resumo_tat["Peso Aprendido"] / df_resumo_tat["Peso Aprendido"].sum() * 100).round(1)

    # Usa toda a janela até o último concurso disponível como referência final
    scores_finais_step = pontuar_taticas_no_passo(df_concursos)
    ultimo_concurso_ref = int(df_concursos.iloc[-1]["Concurso"])
    dezenas_ultimo_ref = set(df_concursos.iloc[-1]["Dezenas"])

    ranking_dezenas = []
    for d in range(1, 26):
        score_d = 0.0
        for tat in nomes_taticas:
            vals_tat = list(scores_finais_step[tat].values())
            vmin, vmax = min(vals_tat), max(vals_tat)
            norm = (scores_finais_step[tat][d] - vmin) / (vmax - vmin) if vmax > vmin else 0.5
            score_d += norm * pesos_aprendidos[tat]
        ranking_dezenas.append({
            "Dezena": d,
            "Score Walk-Forward": round(score_d * 100, 2),
            "Freq. na Janela": sum(1 for dezs in df_concursos["Dezenas"] if d in dezs),
            f"Saiu no Último ({ultimo_concurso_ref})?": "Sim" if d in dezenas_ultimo_ref else "Não"
        })

    df_rank_dez = pd.DataFrame(ranking_dezenas).sort_values(
        by=["Score Walk-Forward", "Freq. na Janela", "Dezena"],
        ascending=[False, False, True]
    ).reset_index(drop=True)
    df_rank_dez.insert(0, "Posição", df_rank_dez.index + 1)

    todas_ordenadas = df_rank_dez["Dezena"].tolist()
    fixas_10 = sorted(todas_ordenadas[:10])
    restantes_15 = todas_ordenadas[10:]

    excl_jogo1 = sorted(restantes_15[0:5])
    excl_jogo2 = sorted(restantes_15[5:10])
    excl_jogo3 = sorted(restantes_15[10:15])

    jogo_1 = sorted(fixas_10 + excl_jogo1)
    jogo_2 = sorted(fixas_10 + excl_jogo2)
    jogo_3 = sorted(fixas_10 + excl_jogo3)

    return {
        "df_resumo_tat": df_resumo_tat,
        "df_passos": pd.DataFrame(historico_passos),
        "df_rank_dez": df_rank_dez,
        "fixas_10": fixas_10,
        "excl_1": excl_jogo1,
        "excl_2": excl_jogo2,
        "excl_3": excl_jogo3,
        "jogo_1": jogo_1,
        "jogo_2": jogo_2,
        "jogo_3": jogo_3,
        "ultimo_concurso_ref": ultimo_concurso_ref,
    }

def gerar_excel_jogos(res, df_conc):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Jogos_Sugeridos"

    verde_escuro = "1B4332"
    verde_medio = "2D6A4F"
    verde_claro = "D8F3DC"
    amarelo_suave = "FEF3C7"
    cinza_zebra = "F8FAFC"
    borda_cor = "CBD5E1"

    f_titulo = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    f_sub = Font(name="Calibri", size=10, italic=True, color="E2E8F0")
    f_cab = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    f_bold = Font(name="Calibri", size=10, bold=True, color="1E293B")
    f_num_fixa = Font(name="Calibri", size=11, bold=True, color="1B4332")
    f_num_excl = Font(name="Calibri", size=11, bold=True, color="92400E")

    fill_titulo = PatternFill("solid", fgColor=verde_escuro)
    fill_sub = PatternFill("solid", fgColor=verde_medio)
    fill_fixa = PatternFill("solid", fgColor=verde_claro)
    fill_excl = PatternFill("solid", fgColor=amarelo_suave)
    fill_zebra = PatternFill("solid", fgColor=cinza_zebra)

    lado = Side(style="thin", color=borda_cor)
    borda = Border(left=lado, right=lado, top=lado, bottom=lado)

    ws.merge_cells("A1:R1")
    ws["A1"] = "LOTOFÁCIL — 3 JOGOS SUGERIDOS (FECHAMENTO 25 DEZENAS)"
    ws["A1"].font = f_titulo
    ws["A1"].fill = fill_titulo
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    c_ini = int(df_conc.iloc[0]["Concurso"])
    c_fim = int(df_conc.iloc[-1]["Concurso"])
    ws.merge_cells("A2:R2")
    ws["A2"] = f"Base: Concursos {c_ini} a {c_fim} ({len(df_conc)} sorteios) | Verde = 10 Fixas | Amarelo = 5 Exclusivas por jogo"
    ws["A2"].font = f_sub
    ws["A2"].fill = fill_sub
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20

    colunas = ["Jogo", "Estratégia"] + [f"Bola {i:02d}" for i in range(1, 16)] + ["Fixas Repetidas"]
    for idx_c, nome_c in enumerate(colunas, start=1):
        c = ws.cell(row=4, column=idx_c, value=nome_c)
        c.font = f_cab
        c.fill = fill_titulo
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = borda
    ws.row_dimensions[4].height = 24

    fixas_set = set(res["fixas_10"])
    jogos_lista = [
        ("Jogo 1", "10 Fixas + 5 Exclusivas (Grupo 1)", res["jogo_1"]),
        ("Jogo 2", "10 Fixas + 5 Exclusivas (Grupo 2)", res["jogo_2"]),
        ("Jogo 3", "10 Fixas + 5 Exclusivas (Grupo 3)", res["jogo_3"]),
    ]

    for idx_j, (nome_j, desc_j, dezenas_j) in enumerate(jogos_lista, start=5):
        c1 = ws.cell(row=idx_j, column=1, value=nome_j)
        c1.font = f_bold
        c1.alignment = Alignment(horizontal="center", vertical="center")
        c1.border = borda

        c2 = ws.cell(row=idx_j, column=2, value=desc_j)
        c2.font = f_bold
        c2.alignment = Alignment(horizontal="left", vertical="center")
        c2.border = borda

        for pos_d, dez in enumerate(dezenas_j, start=3):
            cd = ws.cell(row=idx_j, column=pos_d, value=int(dez))
            cd.number_format = "00"
            cd.alignment = Alignment(horizontal="center", vertical="center")
            cd.border = borda
            if dez in fixas_set:
                cd.fill = fill_fixa
                cd.font = f_num_fixa
            else:
                cd.fill = fill_excl
                cd.font = f_num_excl

        c_tot = ws.cell(row=idx_j, column=18, value=10)
        c_tot.font = f_bold
        c_tot.alignment = Alignment(horizontal="center", vertical="center")
        c_tot.border = borda
        ws.row_dimensions[idx_j].height = 24

    ws.cell(row=9, column=1, value="10 Fixas").font = f_bold
    ws.cell(row=9, column=1).alignment = Alignment(horizontal="center")
    ws.cell(row=9, column=1).border = borda
    ws.cell(row=9, column=2, value="Dezenas que se repetem nos 3 jogos").font = f_bold
    ws.cell(row=9, column=2).border = borda
    for pos_f, dez_f in enumerate(res["fixas_10"], start=3):
        cf = ws.cell(row=9, column=pos_f, value=int(dez_f))
        cf.number_format = "00"
        cf.fill = fill_fixa
        cf.font = f_num_fixa
        cf.alignment = Alignment(horizontal="center")
        cf.border = borda

    ws_rk = wb.create_sheet("Ranking_25_Dezenas")
    df_rk = res["df_rank_dez"].copy()
    df_rk["Papel nos 3 Jogos"] = [
        "Fixa (Todos)" if i < 10 else ("Exclusiva Jogo 1" if i < 15 else ("Exclusiva Jogo 2" if i < 20 else "Exclusiva Jogo 3"))
        for i in range(len(df_rk))
    ]
    for c_i, h in enumerate(df_rk.columns, start=1):
        ch = ws_rk.cell(row=1, column=c_i, value=h)
        ch.font = f_cab
        ch.fill = fill_titulo
        ch.alignment = Alignment(horizontal="center")
        ch.border = borda
    for r_i, row in df_rk.iterrows():
        for c_i, val in enumerate(row, start=1):
            cel = ws_rk.cell(row=r_i + 2, column=c_i, value=val)
            cel.border = borda
            if r_i % 2 == 1:
                cel.fill = fill_zebra

    ws_tat = wb.create_sheet("Eficiencia_Taticas")
    df_tat = res["df_resumo_tat"]
    for c_i, h in enumerate(df_tat.columns, start=1):
        ch = ws_tat.cell(row=1, column=c_i, value=h)
        ch.font = f_cab
        ch.fill = fill_titulo
        ch.alignment = Alignment(horizontal="center")
        ch.border = borda
    for r_i, row in df_tat.iterrows():
        for c_i, val in enumerate(row, start=1):
            cel = ws_tat.cell(row=r_i + 2, column=c_i, value=val)
            cel.border = borda
            if r_i % 2 == 1:
                cel.fill = fill_zebra

    for aba in wb.worksheets:
        for col in aba.columns:
            col_ltr = get_column_letter(col[0].column)
            if aba.title == "Jogos_Sugeridos" and 3 <= col[0].column <= 17:
                aba.column_dimensions[col_ltr].width = 10
            else:
                max_l = max((len(str(c.value or "")) for c in col if c.row > 2), default=12)
                aba.column_dimensions[col_ltr].width = max(max_l + 4, 14)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()

def formatar_dezenas(lista):
    return " - ".join(f"{d:02d}" for d in lista)

# ==========================================
# 4. EXECUÇÃO AUTOMÁTICA OU AO CLICAR NO BOTÃO
# ==========================================
assinatura_config = (janela_concursos, fonte_dados, ordem_manual_mais_recente_primeiro, texto_manual, arquivo_csv.name if arquivo_csv else None)

if "resultado_wf" not in st.session_state:
    st.session_state["resultado_wf"] = None
if "ultima_assinatura" not in st.session_state:
    st.session_state["ultima_assinatura"] = None

deve_executar = iniciar or (st.session_state["resultado_wf"] is None and fonte_dados == "Automática (API Caixa / Espelhos)") or (
    st.session_state["ultima_assinatura"] != assinatura_config and st.session_state["resultado_wf"] is not None
)

if deve_executar:
    with st.spinner(f"Buscando último concurso e executando walk-forward nos últimos {janela_concursos} sorteios..."):
        if fonte_dados == "Colar ou Enviar CSV manualmente":
            df_conc = parse_linhas_manuais(texto_manual, arquivo_csv, ordem_manual_mais_recente_primeiro)
            if not df_conc.empty:
                df_conc = df_conc.tail(janela_concursos).reset_index(drop=True)
            origem_txt = f"Entrada Manual / CSV (Último Concurso {int(df_conc.iloc[-1][\'Concurso\'])})" if not df_conc.empty else "Entrada Manual / CSV"
        else:
            df_conc, origem_txt = buscar_concursos_api(janela_concursos)

        if df_conc is None or len(df_conc) < 5:
            st.error(
                "⚠️ Não foi possível carregar os concursos online no momento ou há menos de 5 concursos válidos. "
                "Clique em **🔄 Atualizar** ou selecione **Colar ou Enviar CSV manualmente** na barra lateral."
            )
        else:
            res = executar_walk_forward(df_conc)
            res["df_conc"] = df_conc
            res["origem"] = origem_txt
            st.session_state["resultado_wf"] = res
            st.session_state["ultima_assinatura"] = assinatura_config

res = st.session_state["resultado_wf"]

if res is None:
    st.info("👈 Escolha a quantidade de concursos (10 a 100) na barra lateral e clique em **🚀 Iniciar Análise**.")
else:
    df_conc = res["df_conc"]
    c_ini = int(df_conc.iloc[0]["Concurso"])
    c_fim = int(df_conc.iloc[-1]["Concurso"])
    data_fim = str(df_conc.iloc[-1]["Data"] or "").strip()
    dezenas_fim = formatar_dezenas(df_conc.iloc[-1]["Dezenas"])
    ref_data_txt = f" ({data_fim})" if data_fim else ""
    st.success(
        f"✅ Análise concluída! Fonte: **{res[\'origem\']}** | Concursos avaliados: **{c_ini} até {c_fim}** ({len(df_conc)} sorteios).\\n\\n"
        f"📌 **Último concurso usado como referência:** **Concurso {c_fim}{ref_data_txt}** — Dezenas: `{dezenas_fim}`"
    )

    st.subheader("🎯 Sugestão Final — 3 Jogos Cobrindo Todas as 25 Dezenas")
    st.markdown(f"**🔒 10 Dezenas Fixas (repetem nos 3 jogos):** `{formatar_dezenas(res[\'fixas_10\'])}`")

    col_j1, col_j2, col_j3 = st.columns(3)
    with col_j1:
        st.info(
            f"**JOGO 1 (15 dezenas)**\\n\\n"
            f"`{formatar_dezenas(res[\'jogo_1\'])}`"
            f"\\n\\n**5 Exclusivas:** `{formatar_dezenas(res[\'excl_1\'])}`"
        )
    with col_j2:
        st.info(
            f"**JOGO 2 (15 dezenas)**\\n\\n"
            f"`{formatar_dezenas(res[\'jogo_2\'])}`"
            f"\\n\\n**5 Exclusivas:** `{formatar_dezenas(res[\'excl_2\'])}`"
        )
    with col_j3:
        st.info(
            f"**JOGO 3 (15 dezenas)**\\n\\n"
            f"`{formatar_dezenas(res[\'jogo_3\'])}`"
            f"\\n\\n**5 Exclusivas:** `{formatar_dezenas(res[\'excl_3\'])}`"
        )

    uniao_25 = sorted(list(set(res["jogo_1"]) | set(res["jogo_2"]) | set(res["jogo_3"])))
    inter_12 = sorted(list(set(res["jogo_1"]) & set(res["jogo_2"])))
    inter_13 = sorted(list(set(res["jogo_1"]) & set(res["jogo_3"])))
    inter_23 = sorted(list(set(res["jogo_2"]) & set(res["jogo_3"])))
    st.caption(
        f"Conferência estrutural: Total de dezenas distintas cobertas = {len(uniao_25)}/25 | "
        f"Repetidas entre Jogo 1 e 2 = {len(inter_12)} | Jogo 1 e 3 = {len(inter_13)} | Jogo 2 e 3 = {len(inter_23)}."
    )

    df_export_preview = pd.DataFrame([
        {"Jogo": "Jogo 1", **{f"Bola {i+1:02d}": f"{d:02d}" for i, d in enumerate(res["jogo_1"])}},
        {"Jogo": "Jogo 2", **{f"Bola {i+1:02d}": f"{d:02d}" for i, d in enumerate(res["jogo_2"])}},
        {"Jogo": "Jogo 3", **{f"Bola {i+1:02d}": f"{d:02d}" for i, d in enumerate(res["jogo_3"])}},
    ])
    st.dataframe(df_export_preview, use_container_width=True, hide_index=True)

    excel_bytes = gerar_excel_jogos(res, df_conc)
    st.download_button(
        label="📥 Exportar os 3 Jogos para Excel (.xlsx — 1 número por coluna)",
        data=excel_bytes,
        file_name=f"lotofacil_3_jogos_conc_{c_ini}_a_{c_fim}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary"
    )

    st.divider()

    aba1, aba2, aba3, aba4 = st.tabs([
        "🧠 Eficiência das Táticas (Walk-Forward)",
        "🔢 Ranking das 25 Dezenas",
        "📜 Passo a Passo Concurso a Concurso",
        "🗂️ Base de Concursos Carregada"
    ])

    with aba1:
        st.subheader("Desempenho das Táticas na Validação Sequencial")
        st.dataframe(res["df_resumo_tat"], use_container_width=True, hide_index=True)
        st.bar_chart(res["df_resumo_tat"].set_index("Tática Avaliada")["Média Acertos (em 15)"])

    with aba2:
        st.subheader("Pontuação Final das 25 Dezenas (1 a 10 = Fixas | 11 a 25 = Exclusivas)")
        df_rk = res["df_rank_dez"].copy()
        df_rk["Papel nos 3 Jogos"] = [
            "🔒 Fixa (Todos)" if i < 10 else ("🎲 Exclusiva Jogo 1" if i < 15 else ("🎲 Exclusiva Jogo 2" if i < 20 else "🎲 Exclusiva Jogo 3"))
            for i in range(len(df_rk))
        ]
        st.dataframe(df_rk, use_container_width=True, hide_index=True)

    with aba3:
        st.subheader("Histórico de Testes Sequenciais (Concurso Antigo -> Mais Recente)")
        st.dataframe(res["df_passos"], use_container_width=True, hide_index=True)

    with aba4:
        st.subheader("Concursos Utilizados na Janela")
        df_show_c = df_conc.copy()
        df_show_c["Dezenas Sorteadas"] = df_show_c["Dezenas"].apply(formatar_dezenas)
        st.dataframe(df_show_c[["Concurso", "Data", "Dezenas Sorteadas"]], use_container_width=True, hide_index=True)

st.caption(
    "Aviso: Lotofácil é um jogo de azar com sorteios independentes. Esta ferramenta realiza análise estatística histórica "
    "e fechamento combinatório de 25 dezenas apenas para fins de estudo e entretenimento, sem garantia de premiação."
)
'''

with open("lotofacil_app.py", "w", encoding="utf-8") as f:
    f.write(updated_code)
print("Updated lotofacil_app.py")