import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np

st.set_page_config(page_title="Super Analisador de Carteira (Ações + FIIs + Internacionais + ETFs + Renda Fixa)", layout="wide")

st.title("📊 Super Analisador Integrado — Ações, FIIs, Internacionais, ETFs e Renda Fixa")
st.markdown(
    "Painel unificado para avaliar **Ações BR**, **FIIs**, **Ações Internacionais (EUA/Global)**, **ETFs (BR e Globais)** "
    "e **Renda Fixa**, destacando as melhores oportunidades de cada classe, permitindo montar uma carteira "
    "combinada com sugestão de alocação por perfil (**Conservador**, **Moderado** ou **Agressivo**), "
    "ajuste livre de percentuais, **Lucro Bruto**, **Descontos com Impostos na Venda Hoje**, **Lucro Líquido (Venda Hoje)**, "
    "**Lucro Líquido após Impostos** e **evolução histórica de 30 a 360 dias**."
)

# ==========================================
# 1. BARRA LATERAL UNIFICADA
# ==========================================
st.sidebar.header("⚙️ Parâmetros Gerais e Macro")

capital_total = st.sidebar.number_input(
    "Capital Total Disponível (R$)",
    min_value=100.0,
    value=100000.0,
    step=1000.0
)

horizonte_meses = st.sidebar.slider(
    "Horizonte da Simulação (meses)",
    min_value=1,
    max_value=60,
    value=12,
    step=1
)

taxa_selic_cdi = st.sidebar.number_input(
    "SELIC / CDI de Referência (% a.a.)",
    min_value=1.0,
    max_value=30.0,
    value=13.25,
    step=0.25
)

ipca_projetado = st.sidebar.number_input(
    "IPCA Projetado (% a.a.)",
    min_value=0.5,
    max_value=20.0,
    value=4.5,
    step=0.25
)

with st.sidebar.expander("📈 Configurar Universo de AÇÕES BR", expanded=False):
    acoes_padrao = (
        "PETR4.SA, VALE3.SA, ITUB4.SA, BBDC4.SA, BBAS3.SA, "
        "WEGE3.SA, PRIO3.SA, RENT3.SA, EQTL3.SA, RADL3.SA, "
        "SBSP3.SA, ABEV3.SA, SUZB3.SA, CSAN3.SA, EMBR3.SA"
    )
    acoes_input = st.text_area("Tickers de Ações BR", value=acoes_padrao, height=80)
    peso_fund = st.slider("Peso Fundamentos (Ações)", 0, 50, 35)
    peso_tend = st.slider("Peso Técnica/Timing (Ações)", 0, 50, 30)
    peso_risco = st.slider("Peso Risco/Sharpe (Ações)", 0, 50, 20)
    peso_liq = st.slider("Peso Liquidez (Ações)", 0, 50, 15)
    ir_gc_acao = st.number_input("IR Ganho de Capital na Venda de Ações BR (%)", 0.0, 35.0, 15.0, 1.0)
    ir_div_acao = st.number_input("IR sobre Dividendos de Ações BR (%)", 0.0, 35.0, 0.0, 0.5)
    evitar_sobrecompra = st.checkbox("Bloquear compra se IFR > 72", value=True)
    exigir_tendencia_alta = st.checkbox("Priorizar Preço > MM21 ou MM50", value=True)

with st.sidebar.expander("🌎 Configurar AÇÕES INTERNACIONAIS (USD)", expanded=False):
    intl_padrao = (
        "AAPL, MSFT, NVDA, AMZN, GOOGL, "
        "META, JPM, BRK-B, JNJ, KO"
    )
    intl_input = st.text_area("Tickers Internacionais (ex.: AAPL, MSFT)", value=intl_padrao, height=70)
    ir_gc_intl = st.number_input("IR Ganho de Capital Exterior (%)", 0.0, 35.0, 15.0, 1.0)
    ir_div_intl = st.number_input("IR Retido sobre Dividendos EUA (%)", 0.0, 35.0, 30.0, 1.0)

with st.sidebar.expander("🌐 Configurar Universo de ETFs (BR e Globais)", expanded=False):
    etfs_padrao = (
        "IVVB11.SA, BOVA11.SA, SMAL11.SA, HASH11.SA, "
        "VOO, QQQ, VTI, SCHD, VNQ"
    )
    etfs_input = st.text_area("Tickers de ETFs (.SA = BRL | sem .SA = USD)", value=etfs_padrao, height=70)
    ir_gc_etf = st.number_input("IR Ganho de Capital ETFs (%)", 0.0, 35.0, 15.0, 1.0)
    ir_div_etf = st.number_input("IR sobre Dividendos ETFs Globais (%)", 0.0, 35.0, 30.0, 1.0)

with st.sidebar.expander("🏢 Configurar Universo de FIIs", expanded=False):
    fiis_padrao = (
        "KNCR11.SA, XPML11.SA, HGLG11.SA, XPLG11.SA, MXRF11.SA, "
        "BPML11.SA, VISC11.SA, RECR11.SA, HGBS11.SA, CPTS11.SA"
    )
    fiis_input = st.text_area("Tickers de FIIs", value=fiis_padrao, height=70)
    ir_gc_fii = st.number_input("IR Ganho de Capital na Venda de FII (%)", 0.0, 35.0, 20.0, 1.0)
    ir_div_fii = st.number_input("IR sobre Dividendos de FII (%)", 0.0, 35.0, 0.0, 0.5)

with st.sidebar.expander("🏦 Configurar Opções de RENDA FIXA", expanded=False):
    rf_default = pd.DataFrame([
        {"Produto": "Tesouro Selic", "Tipo": "Pós-fixado (SELIC)", "Taxa_aa": round(taxa_selic_cdi, 2), "Isento_IR": False, "Prazo_Dias": 365, "Liquidez_Dias": 1, "Risco_Score": 98.0},
        {"Produto": "CDB Liquidez Diária 100% CDI", "Tipo": "Pós-fixado (CDI)", "Taxa_aa": round(taxa_selic_cdi, 2), "Isento_IR": False, "Prazo_Dias": 365, "Liquidez_Dias": 1, "Risco_Score": 82.0},
        {"Produto": "LCI / LCA Isenta", "Tipo": "Isento IR", "Taxa_aa": round(taxa_selic_cdi * 0.94, 2), "Isento_IR": True, "Prazo_Dias": 720, "Liquidez_Dias": 720, "Risco_Score": 80.0},
        {"Produto": "Tesouro IPCA+ (Juro Real)", "Tipo": "IPCA + Juros", "Taxa_aa": round(ipca_projetado + 6.5, 2), "Isento_IR": False, "Prazo_Dias": 730, "Liquidez_Dias": 2, "Risco_Score": 90.0},
        {"Produto": "CDB Médio Prazo (115% CDI)", "Tipo": "Pós-fixado (CDI)", "Taxa_aa": round(taxa_selic_cdi * 1.15, 2), "Isento_IR": False, "Prazo_Dias": 365, "Liquidez_Dias": 365, "Risco_Score": 76.0},
    ])
    df_rf_input = st.data_editor(rf_default, num_rows="dynamic", use_container_width=True, key="rf_editor_unified")

lista_acoes = list(dict.fromkeys([t.strip().upper() for t in acoes_input.split(",") if t.strip()]))
lista_intl = list(dict.fromkeys([t.strip().upper() for t in intl_input.split(",") if t.strip()]))
lista_etfs = list(dict.fromkeys([t.strip().upper() for t in etfs_input.split(",") if t.strip()]))
lista_fiis = list(dict.fromkeys([t.strip().upper() for t in fiis_input.split(",") if t.strip()]))

if (peso_fund + peso_tend + peso_risco + peso_liq) == 0:
    peso_fund, peso_tend = 50, 50

# ==========================================
# 2. CÂMBIO E PERFIS DE ALOCAÇÃO
# ==========================================
@st.cache_data(ttl=900)
def obter_usd_brl():
    try:
        df_fx = yf.download("USDBRL=X", period="5d", interval="1d", progress=False)
        if df_fx is not None and not df_fx.empty and "Close" in df_fx.columns:
            serie = df_fx["Close"].dropna()
            if isinstance(serie, pd.DataFrame):
                serie = serie.iloc[:, 0]
            if not serie.empty:
                return float(serie.iloc[-1])
    except Exception:
        pass
    return 5.50

usd_brl = st.sidebar.number_input("Cotação USD/BRL (automática/editável)", min_value=1.0, max_value=20.0, value=round(obter_usd_brl(), 2), step=0.05)

PERFIS_ALOCACAO = {
    "Conservador": {"Renda Fixa": 55.0, "FII": 15.0, "Ação": 10.0, "Internacional": 10.0, "ETF": 10.0},
    "Moderado": {"Renda Fixa": 30.0, "FII": 20.0, "Ação": 20.0, "Internacional": 15.0, "ETF": 15.0},
    "Agressivo": {"Renda Fixa": 10.0, "FII": 15.0, "Ação": 30.0, "Internacional": 25.0, "ETF": 20.0},
}

def calcular_pesos_sugeridos(itens, perfil_nome):
    base_classes = PERFIS_ALOCACAO.get(perfil_nome, PERFIS_ALOCACAO["Moderado"])
    itens_por_classe = {"Renda Fixa": [], "FII": [], "Ação": [], "Internacional": [], "ETF": []}
    for classe, nome in itens:
        if classe in itens_por_classe:
            itens_por_classe[classe].append((classe, nome))

    peso_classes_ativas = sum(base_classes[c] for c, lst in itens_por_classe.items() if lst)
    if peso_classes_ativas <= 0:
        peso_classes_ativas = 100.0

    sugestao = {}
    for classe, lst in itens_por_classe.items():
        if not lst:
            continue
        pct_classe = (base_classes[classe] / peso_classes_ativas) * 100.0
        pct_unit = round(pct_classe / len(lst), 1)
        for i, item in enumerate(lst):
            if i < len(lst) - 1:
                sugestao[item] = pct_unit
            else:
                sugestao[item] = round(pct_classe - pct_unit * (len(lst) - 1), 1)

    if sugestao:
        diff = round(100.0 - sum(sugestao.values()), 1)
        ultimo_item = list(sugestao.keys())[-1]
        sugestao[ultimo_item] = round(sugestao[ultimo_item] + diff, 1)
    return sugestao

# ==========================================
# 3. FUNÇÕES AUXILIARES (TÉCNICA, FUNDAMENTOS E IR)
# ==========================================
def aliquota_ir_regressiva(dias):
    if dias <= 180:
        return 0.225
    elif dias <= 360:
        return 0.200
    elif dias <= 720:
        return 0.175
    return 0.150

def calcular_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50.0)

def calcular_macd(series):
    ema12 = series.ewm(span=12, adjust=False).mean()
    ema26 = series.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    sinal = macd.ewm(span=9, adjust=False).mean()
    return float(macd.iloc[-1]), float(sinal.iloc[-1]), float((macd - sinal).iloc[-1])

def obter_fundamentos_seguros(ticker_obj):
    try:
        info = ticker_obj.info or {}
    except Exception:
        info = {}
    pl = info.get("trailingPE") or info.get("forwardPE")
    pvp = info.get("priceToBook")
    roe = info.get("returnOnEquity")
    dy = info.get("dividendYield")
    mg = info.get("profitMargins")
    roe_pct = float(roe * 100) if isinstance(roe, (int, float)) and not np.isnan(roe) else np.nan
    dy_pct = float(dy * 100) if isinstance(dy, (int, float)) and not np.isnan(dy) else np.nan
    if not np.isnan(dy_pct) and dy_pct > 50:
        dy_pct = dy_pct / 100.0
    mg_pct = float(mg * 100) if isinstance(mg, (int, float)) and not np.isnan(mg) else np.nan
    return {
        "P/L": float(pl) if isinstance(pl, (int, float)) and not np.isnan(pl) and pl > 0 else np.nan,
        "P/VP": float(pvp) if isinstance(pvp, (int, float)) and not np.isnan(pvp) and pvp > 0 else np.nan,
        "ROE (%)": roe_pct,
        "DY (%)": dy_pct,
        "Margem (%)": mg_pct
    }

def pontuar_fundamentos(fund):
    notas = []
    pl, pvp, roe, dy, mg = fund["P/L"], fund["P/VP"], fund["ROE (%)"], fund["DY (%)"], fund["Margem (%)"]
    if not np.isnan(pl):
        notas.append(95.0 if 4 <= pl <= 12 else (75.0 if pl <= 18 else (50.0 if pl <= 28 else 25.0)))
    if not np.isnan(pvp):
        notas.append(95.0 if pvp <= 1.2 else (75.0 if pvp <= 2.2 else (50.0 if pvp <= 3.5 else 30.0)))
    if not np.isnan(roe):
        notas.append(95.0 if roe >= 20 else (80.0 if roe >= 14 else (55.0 if roe >= 8 else 20.0)))
    if not np.isnan(dy):
        notas.append(95.0 if dy >= 7 else (78.0 if dy >= 4.5 else (55.0 if dy >= 2 else 35.0)))
    if not np.isnan(mg):
        notas.append(90.0 if mg >= 15 else (70.0 if mg >= 8 else (50.0 if mg > 0 else 15.0)))
    return float(np.mean(notas)) if notas else 55.0

def calcular_venda_hoje_series(close_series, divs_series, cap_ref, meses_ref, aliq_gc, aliq_div):
    preco_hoje = float(close_series.iloc[-1])
    data_hoje = close_series.index[-1]
    data_alvo = data_hoje - pd.DateOffset(months=meses_ref)

    pos = close_series.index.searchsorted(data_alvo)
    if pos >= len(close_series):
        pos = len(close_series) - 1
    preco_entrada = float(close_series.iloc[pos])
    data_entrada = close_series.index[pos]

    if preco_entrada <= 0:
        return 0.0, 0.0, 0.0

    gc_bruto_hoje = cap_ref * ((preco_hoje / preco_entrada) - 1.0)
    ir_gc_hoje = max(0.0, gc_bruto_hoje) * (aliq_gc / 100.0)
    gc_liq_hoje = gc_bruto_hoje - ir_gc_hoje

    div_bruto_hoje = 0.0
    ir_div_hoje = 0.0
    div_liq_hoje = 0.0
    if divs_series is not None and not divs_series.empty:
        idx_d = divs_series.index
        dt_ini_cmp = data_entrada
        dt_fim_cmp = data_hoje
        if idx_d.tz is not None and dt_ini_cmp.tz is None:
            dt_ini_cmp = dt_ini_cmp.tz_localize(idx_d.tz)
            dt_fim_cmp = dt_fim_cmp.tz_localize(idx_d.tz)
        elif idx_d.tz is None and dt_ini_cmp.tz is not None:
            dt_ini_cmp = dt_ini_cmp.tz_localize(None)
            dt_fim_cmp = dt_fim_cmp.tz_localize(None)

        divs_periodo = float(divs_series[(idx_d > dt_ini_cmp) & (idx_d <= dt_fim_cmp)].sum())
        if divs_periodo > 0:
            qtd_teorica = cap_ref / preco_entrada
            div_bruto_hoje = qtd_teorica * divs_periodo
            ir_div_hoje = max(0.0, div_bruto_hoje) * (aliq_div / 100.0)
            div_liq_hoje = div_bruto_hoje - ir_div_hoje

    lucro_bruto_total = gc_bruto_hoje + div_bruto_hoje
    desconto_ir_total = ir_gc_hoje + ir_div_hoje
    lucro_liq_total = gc_liq_hoje + div_liq_hoje
    return lucro_bruto_total, desconto_ir_total, lucro_liq_total

def extrair_df_ticker(raw_df, tk, n_tickers):
    if raw_df is None or raw_df.empty:
        return pd.DataFrame()
    if isinstance(raw_df.columns, pd.MultiIndex):
        if tk in raw_df.columns.get_level_values(0):
            return raw_df[tk].dropna(how="all")
        return pd.DataFrame()
    return raw_df.dropna(how="all") if n_tickers == 1 else pd.DataFrame()


def estimar_retorno_futuro_conservador(close_series, dy_est_pct, meses_ref, fator_prudencia=0.60, piso_aa=-8.0, teto_aa=12.0):
    """
    Calcula uma estimativa BEM CONSERVADORA de retorno futuro (% a.a.) com base na evolução
    real dos últimos 12 meses:
    - Mede o retorno real de 12 meses (preço hoje / preço há 12 meses - 1)
    - Aplica fator de prudência (deságio conservador de 60% sobre ganhos positivos)
    - Mantém piso/teto conservadores (padrão: -8% a +12% a.a.)
    - Evita dupla contagem de dividendos quando já estão refletidos no preço ajustado
    """
    if close_series is None or close_series.empty or len(close_series) < 2:
        return 4.0, 0.0
    data_hoje = close_series.index[-1]
    data_12m = data_hoje - pd.DateOffset(months=12)
    pos = close_series.index.searchsorted(data_12m)
    if pos >= len(close_series):
        pos = len(close_series) - 1
    p_12m = float(close_series.iloc[pos])
    p_hoje = float(close_series.iloc[-1])
    if p_12m <= 0:
        return 4.0, 0.0

    ret_12m_real = ((p_hoje / p_12m) - 1.0) * 100.0
    # Deságio conservador apenas em altas (em quedas, preserva parte da cautela)
    if ret_12m_real > 0:
        ret_base_cons = ret_12m_real * fator_prudencia
    else:
        ret_base_cons = max(piso_aa, ret_12m_real * 0.50)

    # Limita no teto/piso conservador (sem inflar com outliers de curto prazo)
    ret_cons_aa = float(np.clip(ret_base_cons, piso_aa, teto_aa))
    return ret_cons_aa, ret_12m_real

def calcular_retroativo_12m_series(close_series, divs_series, cap_ref, aliq_gc, aliq_div, fx_series=None):
    """
    Simula aplicação feita há exatamente 12 meses (365 dias / 12 meses calendário)
    e retorna (valor_hoje_bruto, impostos_pagos, valor_hoje_liq, lucro_bruto, lucro_liq).
    """
    if close_series is None or close_series.empty or len(close_series) < 2:
        return cap_ref, 0.0, cap_ref, 0.0, 0.0

    data_hoje = close_series.index[-1]
    data_12m = data_hoje - pd.DateOffset(months=12)

    pos = close_series.index.searchsorted(data_12m)
    if pos >= len(close_series):
        pos = len(close_series) - 1
    data_entrada = close_series.index[pos]
    preco_entrada = float(close_series.iloc[pos])
    preco_hoje = float(close_series.iloc[-1])

    if preco_entrada <= 0:
        return cap_ref, 0.0, cap_ref, 0.0, 0.0

    if fx_series is not None and not fx_series.empty:
        pos_fx = fx_series.index.searchsorted(data_entrada)
        if pos_fx >= len(fx_series):
            pos_fx = len(fx_series) - 1
        fx_entrada = float(fx_series.iloc[pos_fx])
        fx_hoje = float(fx_series.iloc[-1])
        if fx_entrada <= 0:
            fx_entrada, fx_hoje = 1.0, 1.0
        valor_hoje_cota_bruto = cap_ref * ((preco_hoje / preco_entrada) * (fx_hoje / fx_entrada))
        fx_medio = (fx_entrada + fx_hoje) / 2.0
    else:
        fx_medio = 1.0
        valor_hoje_cota_bruto = cap_ref * (preco_hoje / preco_entrada)

    gc_bruto = valor_hoje_cota_bruto - cap_ref
    ir_gc = max(0.0, gc_bruto) * (aliq_gc / 100.0)

    div_bruto = 0.0
    if divs_series is not None and not divs_series.empty:
        idx_d = divs_series.index
        dt_ini_cmp = data_entrada
        dt_fim_cmp = data_hoje
        if idx_d.tz is not None and dt_ini_cmp.tz is None:
            dt_ini_cmp = dt_ini_cmp.tz_localize(idx_d.tz)
            dt_fim_cmp = dt_fim_cmp.tz_localize(idx_d.tz)
        elif idx_d.tz is None and dt_ini_cmp.tz is not None:
            dt_ini_cmp = dt_ini_cmp.tz_localize(None)
            dt_fim_cmp = dt_fim_cmp.tz_localize(None)
        divs_periodo = float(divs_series[(idx_d > dt_ini_cmp) & (idx_d <= dt_fim_cmp)].sum())
        if divs_periodo > 0:
            qtd_teorica = cap_ref / preco_entrada
            div_bruto = qtd_teorica * divs_periodo * fx_medio

    ir_div = max(0.0, div_bruto) * (aliq_div / 100.0)
    impostos_pagos = ir_gc + ir_div
    valor_hoje_bruto = valor_hoje_cota_bruto + div_bruto
    valor_hoje_liq = valor_hoje_bruto - impostos_pagos
    lucro_bruto = valor_hoje_bruto - cap_ref
    lucro_liq = valor_hoje_liq - cap_ref
    return valor_hoje_bruto, impostos_pagos, valor_hoje_liq, lucro_bruto, lucro_liq


# ==========================================
# 4. MOTORES DE ANÁLISE
# ==========================================
@st.cache_data(ttl=900)
def avaliar_acoes(tickers, w_fund, w_tend, w_risco, w_liq, block_ob, req_up, cap_ref, meses_ref, aliq_gc_acao, aliq_div_acao, fx_usd_brl=1.0, converter_usd=False):
    if not tickers:
        return pd.DataFrame(), pd.DataFrame()
    periodo_dl = "5y" if meses_ref > 24 else "2y"
    raw = yf.download(tickers, period=periodo_dl, interval="1d", group_by="ticker", auto_adjust=True, progress=False)
    raw_unadj = yf.download(tickers, period=periodo_dl, interval="1d", group_by="ticker", auto_adjust=False, progress=False)
    if raw is None or raw.empty:
        return pd.DataFrame(), pd.DataFrame()
    w_sum = float(w_fund + w_tend + w_risco + w_liq)
    regs, precos = [], {}
    for tk in tickers:
        try:
            df_tk = extrair_df_ticker(raw, tk, len(tickers))
            if df_tk.empty or "Close" not in df_tk.columns or len(df_tk["Close"].dropna()) < 60:
                continue
            close = df_tk["Close"].dropna()
            preco_orig = float(close.iloc[-1])
            if preco_orig <= 0:
                continue
            fator_fx = fx_usd_brl if (converter_usd and not tk.endswith(".SA")) else 1.0
            preco_brl = preco_orig * fator_fx
            precos[tk] = close * fator_fx

            close_unadj = close
            df_u = extrair_df_ticker(raw_unadj, tk, len(tickers))
            if not df_u.empty and "Close" in df_u.columns and not df_u["Close"].dropna().empty:
                close_unadj = df_u["Close"].dropna()

            mm21 = float(close.tail(21).mean()) * fator_fx
            mm50 = float(close.tail(50).mean()) * fator_fx
            mm200 = (float(close.tail(200).mean()) if len(close) >= 200 else float(close.mean())) * fator_fx
            rsi = float(calcular_rsi(close, 14).iloc[-1])
            macd_v, macd_s, macd_h = calcular_macd(close)
            ret_d = close.pct_change().dropna()
            vol_a = float(ret_d.tail(60).std() * np.sqrt(252) * 100) if len(ret_d) >= 21 else 40.0
            ret_a = float(np.clip(ret_d.tail(126).mean() * 252 * 100, -15.0, 30.0)) if len(ret_d) >= 60 else 8.0
            rf_ref = 4.5 if (converter_usd and not tk.endswith(".SA")) else 10.5
            sharpe = float((ret_a - rf_ref) / vol_a) if vol_a > 0 else 0.0
            dd_60 = float((preco_orig / float(close.tail(60).max()) - 1) * 100)
            vol_fin = float((df_tk["Close"] * df_tk["Volume"]).tail(20).mean()) * fator_fx if "Volume" in df_tk.columns else 0.0

            tk_obj = yf.Ticker(tk)
            fund = obter_fundamentos_seguros(tk_obj)
            sc_fund = pontuar_fundamentos(fund)
            sc_tend = 0.0
            if preco_brl > mm21: sc_tend += 25.0
            if mm21 > mm50: sc_tend += 20.0
            if preco_brl > mm200: sc_tend += 15.0
            if macd_v > macd_s and macd_h > 0: sc_tend += 15.0
            if 40 <= rsi <= 66: sc_tend += 25.0
            elif 30 <= rsi < 40 and preco_brl >= mm21 * 0.97: sc_tend += 18.0
            elif rsi > 72: sc_tend -= 20.0
            sc_tend = float(np.clip(sc_tend, 0.0, 100.0))

            sc_risco = float(np.clip(85.0 - max(0.0, (vol_a - 18.0) * 1.4) - abs(min(0.0, dd_60)) * 1.8 + np.clip(sharpe * 15.0, -15.0, 25.0), 0.0, 100.0))
            sc_liq = float(np.clip((np.log10(max(vol_fin, 1.0)) - 5.0) / 2.3 * 100.0, 0.0, 100.0)) if vol_fin > 0 else 50.0
            sc_final = (sc_fund * w_fund + sc_tend * w_tend + sc_risco * w_risco + sc_liq * w_liq) / w_sum

            apto = True
            if block_ob and rsi > 72: apto = False
            if req_up and (preco_brl < mm21 and preco_brl < mm50): apto = False
            sinal = "🟢 COMPRA FORTE" if (apto and sc_final >= 68) else ("🟡 COMPRA MODERADA" if (apto and sc_final >= 56) else ("🟠 AGUARDAR CORREÇÃO" if rsi > 72 else "🔴 CAUTELA"))

            vol_dia = vol_a / 100.0 / np.sqrt(252)
            stop_ref = round(preco_brl * (1.0 - 2.5 * vol_dia), 2)
            alvo_ref = round(preco_brl * (1.0 + 4.5 * vol_dia), 2)

            divs_a = pd.Series(dtype=float)
            try:
                divs_a = tk_obj.dividends
            except Exception:
                pass

            dy_est = fund["DY (%)"] if not np.isnan(fund["DY (%)"]) else (1.5 if converter_usd else 3.0)
            # Projeção futura BEM CONSERVADORA baseada na evolução real dos últimos 12m sobre o capital ORIGINAL (cap_ref)
            close_ref_cons = (close_unadj * fator_fx) if (converter_usd and not tk.endswith(".SA")) else close_unadj
            ret_cons_aa, ret_12m_real = estimar_retorno_futuro_conservador(
                close_ref_cons, dy_est, meses_ref, fator_prudencia=0.60, piso_aa=-8.0, teto_aa=12.0
            )
            # Separa parte de dividendos conservadora (até 6% a.a., evitando dupla contagem exagerada)
            dy_cons = min(dy_est, 6.0)
            div_rs = cap_ref * ((1.0 + dy_cons / 100.0) ** (meses_ref / 12.0) - 1.0)
            div_liq_proj = div_rs - max(0.0, div_rs) * (aliq_div_acao / 100.0)
            # Ganho de capital futuro conservador baseado exclusivamente no capital original (não no saldo de 12m atrás)
            gc_bruto = cap_ref * ((1.0 + (ret_cons_aa / 100.0)) ** (meses_ref / 12.0) - 1.0)
            lucro_bruto_proj = div_rs + gc_bruto
            lucro_liq_rs = div_liq_proj + (gc_bruto - max(0.0, gc_bruto) * (aliq_gc_acao / 100.0))

            _, desc_ir_hoje, lucro_liq_hoje = calcular_venda_hoje_series(
                close_unadj, divs_a, cap_ref, meses_ref, aliq_gc_acao, aliq_div_acao
            )
            val_12m_bruto, ir_12m_pago, val_12m_liq, lucro_12m_bruto, lucro_12m_liq = calcular_retroativo_12m_series(
                close_unadj, divs_a, cap_ref, aliq_gc_acao, aliq_div_acao,
                fx_series=None
            )
            if converter_usd and not tk.endswith(".SA"):
                val_12m_bruto = cap_ref * ((preco_brl / max(float(close.iloc[close.index.searchsorted(close.index[-1] - pd.DateOffset(months=12))]) * fx_usd_brl, 1e-9)) if len(close) > 1 else 1.0)
                # Usa série convertida já em BRL para consistência cambial
                close_brl_series = close_unadj * fx_usd_brl
                val_12m_bruto, ir_12m_pago, val_12m_liq, lucro_12m_bruto, lucro_12m_liq = calcular_retroativo_12m_series(
                    close_brl_series, divs_a * fx_usd_brl, cap_ref, aliq_gc_acao, aliq_div_acao
                )

            regs.append({
                "Ticker": tk,
                "Moeda Orig.": "USD" if (converter_usd and not tk.endswith(".SA")) else "BRL",
                "Score": round(sc_final, 1),
                "Indicação": sinal,
                "Preço (R$)": round(preco_brl, 2),
                "Stop Ref. (R$)": stop_ref,
                "Alvo Ref. (R$)": alvo_ref,
                f"Lucro Bruto {meses_ref}m (R$)": round(lucro_bruto_proj, 2),
                f"Desconto Impostos Venda Hoje {meses_ref}m (R$)": round(desc_ir_hoje, 2),
                f"Lucro Líq. Venda Hoje {meses_ref}m (R$)": round(lucro_liq_hoje, 2),
                f"Lucro Líq. {meses_ref}m (R$)": round(lucro_liq_rs, 2),
                "Hoje Bruto 12m (R$)": round(val_12m_bruto, 2),
                "Impostos 12m (R$)": round(ir_12m_pago, 2),
                "Hoje Líq. 12m (R$)": round(val_12m_liq, 2),
                "Ret. Real 12m (%)": round(ret_12m_real, 2),
                "Proj. Cons. (% a.a.)": round(ret_cons_aa, 2),
                "P/L": round(fund["P/L"], 1) if not np.isnan(fund["P/L"]) else None,
                "ROE (%)": round(fund["ROE (%)"], 1) if not np.isnan(fund["ROE (%)"]) else None,
                "DY (%)": round(fund["DY (%)"], 1) if not np.isnan(fund["DY (%)"]) else None,
                "MM21 (R$)": round(mm21, 2),
                "IFR (14d)": round(rsi, 1),
                "Vol. Anual (%)": round(vol_a, 1),
                "Apto": apto
            })
        except Exception:
            continue
    if not regs:
        return pd.DataFrame(), pd.DataFrame()
    df = pd.DataFrame(regs).sort_values(by=["Apto", "Score"], ascending=[False, False]).reset_index(drop=True)
    df.insert(0, "Rank", df.index + 1)
    return df, pd.DataFrame(precos).sort_index()

@st.cache_data(ttl=900)
def avaliar_etfs(tickers, cap_ref, meses_ref, aliq_gc, aliq_div, fx_usd_brl):
    if not tickers:
        return pd.DataFrame(), pd.DataFrame()
    periodo_dl = "5y" if meses_ref > 24 else "2y"
    raw = yf.download(tickers, period=periodo_dl, interval="1d", group_by="ticker", auto_adjust=True, progress=False)
    raw_unadj = yf.download(tickers, period=periodo_dl, interval="1d", group_by="ticker", auto_adjust=False, progress=False)
    if raw is None or raw.empty:
        return pd.DataFrame(), pd.DataFrame()
    regs, precos = [], {}
    for tk in tickers:
        try:
            df_tk = extrair_df_ticker(raw, tk, len(tickers))
            if df_tk.empty or "Close" not in df_tk.columns or len(df_tk["Close"].dropna()) < 40:
                continue
            close = df_tk["Close"].dropna()
            preco_orig = float(close.iloc[-1])
            if preco_orig <= 0:
                continue
            is_br = tk.endswith(".SA")
            fator_fx = 1.0 if is_br else fx_usd_brl
            preco_brl = preco_orig * fator_fx
            precos[tk] = close * fator_fx

            close_unadj = close
            df_u = extrair_df_ticker(raw_unadj, tk, len(tickers))
            if not df_u.empty and "Close" in df_u.columns and not df_u["Close"].dropna().empty:
                close_unadj = df_u["Close"].dropna()

            mm21 = float(close.tail(21).mean()) * fator_fx
            mm50 = float(close.tail(50).mean()) * fator_fx
            rsi = float(calcular_rsi(close, 14).iloc[-1])
            ret_d = close.pct_change().dropna()
            vol_a = float(ret_d.tail(60).std() * np.sqrt(252) * 100) if len(ret_d) >= 20 else 20.0
            ret_a = float(np.clip(ret_d.tail(126).mean() * 252 * 100, -15.0, 30.0)) if len(ret_d) >= 40 else 8.0
            dd_180 = float((preco_orig / float(close.tail(180).max()) - 1) * 100)
            sharpe = float((ret_a - (10.5 if is_br else 4.5)) / vol_a) if vol_a > 0 else 0.0

            divs = pd.Series(dtype=float)
            dy_12m = np.nan
            try:
                divs = yf.Ticker(tk).dividends
                if divs is not None and not divs.empty:
                    soma_d = float(divs[divs.index >= (divs.index.max() - pd.Timedelta(days=365))].sum())
                    if soma_d > 0:
                        dy_12m = (soma_d / preco_orig) * 100.0
            except Exception:
                pass

            dy_ef = dy_12m if not np.isnan(dy_12m) else (0.0 if is_br else 1.5)
            aliq_div_ef = 0.0 if is_br else aliq_div
            ret_cons_aa, ret_12m_real = estimar_retorno_futuro_conservador(
                close_unadj * fator_fx, dy_ef, meses_ref, fator_prudencia=0.60, piso_aa=-6.0, teto_aa=10.0
            )
            dy_cons = min(dy_ef, 5.0)
            rend_bruto = cap_ref * ((1.0 + dy_cons / 100.0) ** (meses_ref / 12.0) - 1.0)
            rend_liq = rend_bruto - max(0.0, rend_bruto) * (aliq_div_ef / 100.0)
            gc_bruto = cap_ref * ((1.0 + ret_cons_aa / 100.0) ** (meses_ref / 12.0) - 1.0)
            lucro_bruto_etf = rend_bruto + gc_bruto
            lucro_liq_etf = rend_liq + (gc_bruto - max(0.0, gc_bruto) * (aliq_gc / 100.0))

            _, desc_ir_hoje, lucro_liq_hoje = calcular_venda_hoje_series(
                close_unadj, divs, cap_ref, meses_ref, aliq_gc, aliq_div_ef
            )
            close_etf_brl = close_unadj * fator_fx
            divs_etf_brl = divs * fator_fx if divs is not None and not divs.empty else divs
            val_12m_bruto, ir_12m_pago, val_12m_liq, _, _ = calcular_retroativo_12m_series(
                close_etf_brl, divs_etf_brl, cap_ref, aliq_gc, aliq_div_ef
            )

            sc_ret = float(np.clip(50.0 + ret_a * 2.0 + sharpe * 15.0, 0.0, 100.0))
            sc_estab = float(np.clip(100.0 - max(0.0, (vol_a - 12.0) * 2.0) - abs(min(0.0, dd_180)) * 1.2, 0.0, 100.0))
            sc_tend = float(np.clip((45.0 if preco_brl >= mm21 else 0.0) + (35.0 if mm21 >= mm50 else 0.0) + (20.0 if 35 <= rsi <= 70 else 0.0), 0.0, 100.0))
            sc_final = 0.40 * sc_ret + 0.30 * sc_estab + 0.30 * sc_tend

            regs.append({
                "Ticker": tk,
                "Mercado": "BR (BRL)" if is_br else "Global (USD→BRL)",
                "Score": round(sc_final, 1),
                "Preço (R$)": round(preco_brl, 2),
                "DY 12m Est. (%)": round(dy_12m, 2) if not np.isnan(dy_12m) else 0.0,
                f"Lucro Bruto {meses_ref}m (R$)": round(lucro_bruto_etf, 2),
                f"Desconto Impostos Venda Hoje {meses_ref}m (R$)": round(desc_ir_hoje, 2),
                f"Lucro Líq. Venda Hoje {meses_ref}m (R$)": round(lucro_liq_hoje, 2),
                f"Lucro Líq. {meses_ref}m (R$)": round(lucro_liq_etf, 2),
                "Hoje Bruto 12m (R$)": round(val_12m_bruto, 2),
                "Impostos 12m (R$)": round(ir_12m_pago, 2),
                "Hoje Líq. 12m (R$)": round(val_12m_liq, 2),
                "Ret. Real 12m (%)": round(ret_12m_real, 2),
                "Proj. Cons. (% a.a.)": round(ret_cons_aa, 2),
                "Vol. Anual (%)": round(vol_a, 1),
                "Drawdown 180d (%)": round(dd_180, 1),
                "IFR (14d)": round(rsi, 1),
                "MM21 (R$)": round(mm21, 2)
            })
        except Exception:
            continue
    if not regs:
        return pd.DataFrame(), pd.DataFrame()
    df = pd.DataFrame(regs).sort_values(by="Score", ascending=False).reset_index(drop=True)
    df.insert(0, "Rank", df.index + 1)
    return df, pd.DataFrame(precos).sort_index()

@st.cache_data(ttl=900)
def avaliar_fiis(tickers, cap_ref, meses_ref, aliq_gc, aliq_div):
    if not tickers:
        return pd.DataFrame(), pd.DataFrame()
    periodo_dl = "5y" if meses_ref > 24 else "2y"
    raw = yf.download(tickers, period=periodo_dl, interval="1d", group_by="ticker", auto_adjust=True, progress=False)
    raw_unadj = yf.download(tickers, period=periodo_dl, interval="1d", group_by="ticker", auto_adjust=False, progress=False)
    if raw is None or raw.empty:
        return pd.DataFrame(), pd.DataFrame()
    regs, precos = [], {}
    for tk in tickers:
        try:
            df_tk = extrair_df_ticker(raw, tk, len(tickers))
            if df_tk.empty or "Close" not in df_tk.columns or len(df_tk["Close"].dropna()) < 40:
                continue
            close = df_tk["Close"].dropna()
            preco = float(close.iloc[-1])
            if preco <= 0:
                continue
            precos[tk] = close

            close_unadj = close
            df_u = extrair_df_ticker(raw_unadj, tk, len(tickers))
            if not df_u.empty and "Close" in df_u.columns and not df_u["Close"].dropna().empty:
                close_unadj = df_u["Close"].dropna()

            mm21 = float(close.tail(21).mean())
            mm50 = float(close.tail(50).mean())
            ret_d = close.pct_change().dropna()
            vol_a = float(ret_d.tail(60).std() * np.sqrt(252) * 100) if len(ret_d) >= 20 else 25.0
            dd_180 = float((preco / float(close.tail(180).max()) - 1) * 100)

            dy_12m = np.nan
            divs = pd.Series(dtype=float)
            try:
                divs = yf.Ticker(tk).dividends
                if divs is not None and not divs.empty:
                    soma_d = float(divs[divs.index >= (divs.index.max() - pd.Timedelta(days=365))].sum())
                    if soma_d > 0:
                        dy_12m = (soma_d / preco) * 100.0
            except Exception:
                pass

            dy_ef = dy_12m if not np.isnan(dy_12m) else 8.0
            rend_bruto = cap_ref * ((1.0 + dy_ef / 100.0) ** (meses_ref / 12.0) - 1.0)
            rend_liq = rend_bruto - max(0.0, rend_bruto) * (aliq_div / 100.0)
            ret_a_hist = float(np.clip(ret_d.tail(126).mean() * 252, -0.10, 0.18)) if len(ret_d) >= 40 else 0.04
            gc_bruto = cap_ref * ((1.0 + ret_a_hist) ** (meses_ref / 12.0) - 1.0)
            lucro_bruto_fii = rend_bruto + gc_bruto
            lucro_liq_fii = rend_liq + (gc_bruto - max(0.0, gc_bruto) * (aliq_gc / 100.0))

            _, desc_ir_hoje, lucro_liq_hoje = calcular_venda_hoje_series(
                close_unadj, divs, cap_ref, meses_ref, aliq_gc, aliq_div
            )
            val_12m_bruto, ir_12m_pago, val_12m_liq, _, _ = calcular_retroativo_12m_series(
                close_unadj, divs, cap_ref, aliq_gc, aliq_div
            )

            sc_renda = float(np.clip(((dy_12m - 4.0) / 10.0) * 100.0, 0.0, 100.0)) if not np.isnan(dy_12m) else 60.0
            sc_estab = float(np.clip(100.0 - max(0.0, (vol_a - 12.0) * 2.5) - abs(min(0.0, dd_180)) * 1.2, 0.0, 100.0))
            sc_tend = float(np.clip((50.0 if preco >= mm21 * 0.98 else 0.0) + (30.0 if mm21 >= mm50 * 0.98 else 0.0) + (20.0 if -18.0 <= dd_180 <= -2.0 else 0.0), 0.0, 100.0))
            sc_final = 0.40 * sc_renda + 0.30 * sc_estab + 0.30 * sc_tend

            regs.append({
                "Ticker": tk,
                "Score": round(sc_final, 1),
                "Preço (R$)": round(preco, 2),
                "DY 12m Est. (%)": round(dy_12m, 2) if not np.isnan(dy_12m) else None,
                f"Lucro Bruto {meses_ref}m (R$)": round(lucro_bruto_fii, 2),
                f"Desconto Impostos Venda Hoje {meses_ref}m (R$)": round(desc_ir_hoje, 2),
                f"Lucro Líq. Venda Hoje {meses_ref}m (R$)": round(lucro_liq_hoje, 2),
                f"Lucro Líq. {meses_ref}m (R$)": round(lucro_liq_fii, 2),
                "Hoje Bruto 12m (R$)": round(val_12m_bruto, 2),
                "Impostos 12m (R$)": round(ir_12m_pago, 2),
                "Hoje Líq. 12m (R$)": round(val_12m_liq, 2),
                "Vol. Anual (%)": round(vol_a, 1),
                "Drawdown 180d (%)": round(dd_180, 1),
                "MM21 (R$)": round(mm21, 2)
            })
        except Exception:
            continue
    if not regs:
        return pd.DataFrame(), pd.DataFrame()
    df = pd.DataFrame(regs).sort_values(by="Score", ascending=False).reset_index(drop=True)
    df.insert(0, "Rank", df.index + 1)
    return df, pd.DataFrame(precos).sort_index()

def avaliar_renda_fixa(df_rf, selic_ref, ipca_ref, cap_ref, meses_ref):
    if df_rf is None or df_rf.empty:
        return pd.DataFrame()
    regs = []
    for _, row in df_rf.iterrows():
        try:
            prod = str(row.get("Produto", "RF")).strip()
            tipo = str(row.get("Tipo", "Renda Fixa")).strip()
            taxa_b = float(row.get("Taxa_aa", selic_ref))
            isento = bool(row.get("Isento_IR", False))
            prazo_d = max(1, int(float(row.get("Prazo_Dias", meses_ref * 30))))
            liq_d = float(row.get("Liquidez_Dias", 30))
            risco_sc = float(np.clip(float(row.get("Risco_Score", 80.0)), 0.0, 100.0))

            dias_ef = max(prazo_d, int(round(meses_ref * 30.4375)))
            aliq = 0.0 if isento else aliquota_ir_regressiva(dias_ef)
            lucro_bruto = cap_ref * ((1.0 + taxa_b / 100.0) ** (meses_ref / 12.0) - 1.0)
            lucro_liq = lucro_bruto - max(0.0, lucro_bruto) * aliq

            dias_hoje = max(1, int(round(meses_ref * 30.4375)))
            aliq_hoje = 0.0 if isento else aliquota_ir_regressiva(dias_hoje)
            desc_ir_hoje = max(0.0, lucro_bruto) * aliq_hoje
            lucro_liq_hoje = lucro_bruto - desc_ir_hoje

            taxa_liq_ef = ((1.0 + lucro_liq / cap_ref) ** (12.0 / max(meses_ref, 1)) - 1.0) * 100.0 if cap_ref > 0 else 0.0

            # Retroativo exato de 12 meses (365 dias -> 17.5% IR regressivo se não isento)
            bruto_12m = cap_ref * (1.0 + taxa_b / 100.0)
            lucro_12m_rf = bruto_12m - cap_ref
            aliq_12m_rf = 0.0 if isento else aliquota_ir_regressiva(365)
            ir_12m_rf = max(0.0, lucro_12m_rf) * aliq_12m_rf
            liq_12m_rf = bruto_12m - ir_12m_rf
            ganho_real = ((1.0 + taxa_liq_ef / 100.0) / (1.0 + ipca_ref / 100.0) - 1.0) * 100.0

            sc_ret = float(np.clip(((taxa_liq_ef - (selic_ref * 0.65)) / 8.0) * 100.0, 0.0, 100.0))
            sc_liq = float(np.clip(100.0 - (np.log10(max(liq_d, 1.0)) / 3.0) * 80.0, 15.0, 100.0))
            sc_final = 0.55 * sc_ret + 0.25 * risco_sc + 0.20 * sc_liq

            regs.append({
                "Produto": prod,
                "Tipo": tipo,
                "Score": round(sc_final, 1),
                "Taxa Bruta (% a.a.)": round(taxa_b, 2),
                "IR Est. (%)": round(aliq * 100.0, 1),
                f"Lucro Bruto {meses_ref}m (R$)": round(lucro_bruto, 2),
                f"Desconto Impostos Venda Hoje {meses_ref}m (R$)": round(desc_ir_hoje, 2),
                f"Lucro Líq. Venda Hoje {meses_ref}m (R$)": round(lucro_liq_hoje, 2),
                f"Lucro Líq. {meses_ref}m (R$)": round(lucro_liq, 2),
                "Taxa Líq. (% a.a.)": round(taxa_liq_ef, 2),
                "Ganho Real (% a.a.)": round(ganho_real, 2),
                "Hoje Bruto 12m (R$)": round(bruto_12m, 2),
                "Impostos 12m (R$)": round(ir_12m_rf, 2),
                "Hoje Líq. 12m (R$)": round(liq_12m_rf, 2),
                "Liquidez (dias)": int(liq_d)
            })
        except Exception:
            continue
    if not regs:
        return pd.DataFrame()
    df = pd.DataFrame(regs).sort_values(by="Score", ascending=False).reset_index(drop=True)
    df.insert(0, "Rank", df.index + 1)
    return df

# ==========================================
# 5. EXECUÇÃO UNIFICADA
# ==========================================
with st.spinner("Analisando Ações BR, Internacionais, ETFs, FIIs e Renda Fixa simultaneamente..."):
    df_acoes, precos_acoes = avaliar_acoes(
        tuple(lista_acoes), peso_fund, peso_tend, peso_risco, peso_liq,
        evitar_sobrecompra, exigir_tendencia_alta, capital_total, horizonte_meses,
        ir_gc_acao, ir_div_acao, fx_usd_brl=1.0, converter_usd=False
    )
    df_intl, precos_intl = avaliar_acoes(
        tuple(lista_intl), peso_fund, peso_tend, peso_risco, peso_liq,
        evitar_sobrecompra, exigir_tendencia_alta, capital_total, horizonte_meses,
        ir_gc_intl, ir_div_intl, fx_usd_brl=usd_brl, converter_usd=True
    )
    df_etfs, precos_etfs = avaliar_etfs(
        tuple(lista_etfs), capital_total, horizonte_meses, ir_gc_etf, ir_div_etf, usd_brl
    )
    df_fiis, precos_fiis = avaliar_fiis(tuple(lista_fiis), capital_total, horizonte_meses, ir_gc_fii, ir_div_fii)
    df_rf = avaliar_renda_fixa(df_rf_input, taxa_selic_cdi, ipca_projetado, capital_total, horizonte_meses)

col_lucro_bruto = f"Lucro Bruto {horizonte_meses}m (R$)"
col_lucro = f"Lucro Líq. {horizonte_meses}m (R$)"
col_desc_ir_hoje = f"Desconto Impostos Venda Hoje {horizonte_meses}m (R$)"
col_venda_hoje = f"Lucro Líq. Venda Hoje {horizonte_meses}m (R$)"

# ==========================================
# 6. ABAS ORGANIZADAS EM UM ÚNICO APP
# ==========================================
aba_resumo, aba_pers, aba_acoes, aba_intl, aba_etfs, aba_fiis, aba_rf, aba_graficos = st.tabs([
    "🎯 Carteira Unificada",
    "🎚️ Percentuais Personalizados",
    "📈 Ações BR",
    "🌎 Internacionais",
    "🌐 ETFs",
    "🏢 FIIs",
    "🏦 Renda Fixa",
    "📊 Evolução Histórica"
])

df_acoes_vis = df_acoes.drop(columns=["Apto"]) if not df_acoes.empty else pd.DataFrame()
df_intl_vis = df_intl.drop(columns=["Apto"]) if not df_intl.empty else pd.DataFrame()

with aba_resumo:
    st.subheader("🏆 Melhores Oportunidades Destacadas Hoje")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**📈 Top 3 Ações BR**")
        if not df_acoes_vis.empty:
            st.dataframe(
                df_acoes_vis[["Rank", "Ticker", "Score", "Preço (R$)", col_lucro_bruto, col_lucro]].head(3),
                use_container_width=True, hide_index=True
            )
    with c2:
        st.markdown("**🌎 Top 3 Internacionais**")
        if not df_intl_vis.empty:
            st.dataframe(
                df_intl_vis[["Rank", "Ticker", "Score", "Preço (R$)", col_lucro_bruto, col_lucro]].head(3),
                use_container_width=True, hide_index=True
            )
    with c3:
        st.markdown("**🌐 Top 3 ETFs**")
        if not df_etfs.empty:
            st.dataframe(
                df_etfs[["Rank", "Ticker", "Mercado", "Score", "Preço (R$)", col_lucro]].head(3),
                use_container_width=True, hide_index=True
            )

    c4, c5 = st.columns(2)
    with c4:
        st.markdown("**🏢 Top 2 FIIs**")
        if not df_fiis.empty:
            st.dataframe(
                df_fiis[["Rank", "Ticker", "Score", "Preço (R$)", col_lucro_bruto, col_lucro]].head(2),
                use_container_width=True, hide_index=True
            )
    with c5:
        st.markdown("**🏦 Top 2 Renda Fixa**")
        if not df_rf.empty:
            st.dataframe(
                df_rf[["Rank", "Produto", "Score", "Taxa Líq. (% a.a.)", col_lucro_bruto, col_lucro]].head(2),
                use_container_width=True, hide_index=True
            )

    st.divider()
    st.subheader("💼 Seleção de Ativos para a Carteira")
    s1, s2, s3 = st.columns(3)
    with s1:
        sel_acoes = st.multiselect(
            "Ações BR (até 5):",
            options=df_acoes_vis["Ticker"].tolist() if not df_acoes_vis.empty else [],
            default=df_acoes_vis["Ticker"].head(2).tolist() if not df_acoes_vis.empty else [],
            max_selections=5
        )
    with s2:
        sel_intl = st.multiselect(
            "Ações Internacionais (até 5):",
            options=df_intl_vis["Ticker"].tolist() if not df_intl_vis.empty else [],
            default=df_intl_vis["Ticker"].head(2).tolist() if not df_intl_vis.empty else [],
            max_selections=5
        )
    with s3:
        sel_etfs = st.multiselect(
            "ETFs (até 5):",
            options=df_etfs["Ticker"].tolist() if not df_etfs.empty else [],
            default=df_etfs["Ticker"].head(2).tolist() if not df_etfs.empty else [],
            max_selections=5
        )

    s4, s5 = st.columns(2)
    with s4:
        sel_fiis = st.multiselect(
            "FIIs (até 2):",
            options=df_fiis["Ticker"].tolist() if not df_fiis.empty else [],
            default=df_fiis["Ticker"].head(2).tolist() if not df_fiis.empty else [],
            max_selections=2
        )
    with s5:
        sel_rf = st.multiselect(
            "Renda Fixa (até 2):",
            options=df_rf["Produto"].tolist() if not df_rf.empty else [],
            default=df_rf["Produto"].head(2).tolist() if not df_rf.empty else [],
            max_selections=2
        )

    itens_carteira = (
        [("Ação", a) for a in sel_acoes]
        + [("Internacional", i) for i in sel_intl]
        + [("ETF", e) for e in sel_etfs]
        + [("FII", f) for f in sel_fiis]
        + [("Renda Fixa", r) for r in sel_rf]
    )

    def buscar_linha_ativo(classe, nome):
        if classe == "Ação":
            sub = df_acoes_vis[df_acoes_vis["Ticker"] == nome] if not df_acoes_vis.empty else pd.DataFrame()
        elif classe == "Internacional":
            sub = df_intl_vis[df_intl_vis["Ticker"] == nome] if not df_intl_vis.empty else pd.DataFrame()
        elif classe == "ETF":
            sub = df_etfs[df_etfs["Ticker"] == nome] if not df_etfs.empty else pd.DataFrame()
        elif classe == "FII":
            sub = df_fiis[df_fiis["Ticker"] == nome] if not df_fiis.empty else pd.DataFrame()
        else:
            sub = df_rf[df_rf["Produto"] == nome] if not df_rf.empty else pd.DataFrame()
        return sub.iloc[0] if not sub.empty else None

    if itens_carteira:
        modo_peso = st.radio("Distribuição do capital:", ["Divisão igualitária (% igual)", "Usar percentuais da aba Personalizados"], horizontal=True)
        pesos = {}
        if modo_peso == "Divisão igualitária (% igual)":
            p_eq = round(100.0 / len(itens_carteira), 2)
            for i, it in enumerate(itens_carteira):
                pesos[it] = p_eq if i < len(itens_carteira) - 1 else round(100.0 - p_eq * (len(itens_carteira) - 1), 2)
        else:
            perfil_padrao = st.session_state.get("perfil_selecionado", "Moderado")
            sug_padrao = calcular_pesos_sugeridos(itens_carteira, perfil_padrao)
            assinatura_resumo = tuple(sorted(itens_carteira))
            chave_ass_resumo = f"assinatura_carteira_{perfil_padrao}"

            # Se houve inclusão/remoção de ativo na Carteira Unificada, redistribui na hora
            if st.session_state.get(chave_ass_resumo) != assinatura_resumo:
                for it, val_s in sug_padrao.items():
                    st.session_state[f"pers_{it[0]}_{it[1]}_{perfil_padrao}"] = float(val_s)
                st.session_state[chave_ass_resumo] = assinatura_resumo

            pesos_raw = {}
            for it in itens_carteira:
                chave_p = f"pers_{it[0]}_{it[1]}_{perfil_padrao}"
                pesos_raw[it] = float(st.session_state.get(chave_p, sug_padrao.get(it, 0.0)))

            # Normalização de segurança para garantir soma = 100% mesmo com edições parciais
            soma_raw = sum(pesos_raw.values())
            if soma_raw > 0 and abs(soma_raw - 100.0) > 0.05:
                acc = 0.0
                chaves_lista = list(pesos_raw.keys())
                for i, it in enumerate(chaves_lista):
                    if i < len(chaves_lista) - 1:
                        p_norm = round((pesos_raw[it] / soma_raw) * 100.0, 2)
                        pesos[it] = p_norm
                        acc += p_norm
                    else:
                        pesos[it] = round(100.0 - acc, 2)
            elif soma_raw <= 0:
                pesos = sug_padrao.copy()
            else:
                pesos = pesos_raw

        linhas_unif = []
        for classe, nome in itens_carteira:
            r = buscar_linha_ativo(classe, nome)
            if r is None:
                continue
            p = pesos.get((classe, nome), 0.0)
            val_aloc = round(capital_total * (p / 100.0), 2)
            if classe in ("Ação", "Internacional", "ETF", "FII"):
                pr = float(r["Preço (R$)"])
                qtd = int(val_aloc // pr) if pr > 0 else 0
                custo_ef = qtd * pr
                fator = custo_ef / max(capital_total, 1.0)
                detalhe = f"{qtd} unid. (~R$ {pr:.2f})"
            else:
                fator = val_aloc / max(capital_total, 1.0)
                detalhe = f"Taxa líq. {r['Taxa Líq. (% a.a.)']}% | IR {r['IR Est. (%)']}%"

            linhas_unif.append({
                "Classe": classe, "Ativo": nome, "Score": r["Score"], "Peso (%)": p,
                "Alocado (R$)": val_aloc, "Detalhe / Qtd.": detalhe,
                col_lucro_bruto: round(float(r[col_lucro_bruto]) * fator, 2),
                col_desc_ir_hoje: round(float(r[col_desc_ir_hoje]) * fator, 2),
                col_venda_hoje: round(float(r[col_venda_hoje]) * fator, 2),
                col_lucro: round(float(r[col_lucro]) * fator, 2),
                "Hoje Bruto 12m (R$)": round(float(r["Hoje Bruto 12m (R$)"]) * fator, 2),
                "Impostos 12m (R$)": round(float(r["Impostos 12m (R$)"]) * fator, 2),
                "Hoje Líq. 12m (R$)": round(float(r["Hoje Líq. 12m (R$)"]) * fator, 2),
            })

        df_unif = pd.DataFrame(linhas_unif)
        st.dataframe(df_unif, use_container_width=True, hide_index=True)
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Capital Total Simulado", f"R$ {capital_total:,.2f}")
        m2.metric(f"Lucro Bruto ({horizonte_meses}m)", f"R$ {df_unif[col_lucro_bruto].sum():,.2f}")
        m3.metric("Impostos (Venda Hoje)", f"R$ {df_unif[col_desc_ir_hoje].sum():,.2f}")
        m4.metric("Líq. Venda Hoje", f"R$ {df_unif[col_venda_hoje].sum():,.2f}")
        m5.metric(f"Lucro Líquido ({horizonte_meses}m)", f"R$ {df_unif[col_lucro].sum():,.2f}")
        st.info(
            f"📌 **Base de Cálculo Separada:** a projeção dos próximos **{horizonte_meses} meses** considera apenas o "
            f"**capital original de R$ {capital_total:,.2f}** (sem somar o lucro passado) e aplica critério **conservador** "
            f"(60% do retorno real dos últimos 12m em altas, com teto de 12% a.a. em ações e 10% a.a. em ETFs)."
        )
        st.markdown("#### ⏳ Se Tivesse Aplicado Há Exatamente 12 Meses (Posição Hoje)")
        r1, r2, r3 = st.columns(3)
        r1.metric("Saldo Hoje Bruto (12m)", f"R$ {df_unif['Hoje Bruto 12m (R$)'].sum():,.2f}")
        r2.metric("Impostos Pagos (12m)", f"R$ {df_unif['Impostos 12m (R$)'].sum():,.2f}")
        r3.metric("Saldo Hoje Líquido (12m)", f"R$ {df_unif['Hoje Líq. 12m (R$)'].sum():,.2f}")

with aba_pers:
    st.subheader("🎚️ Percentuais Personalizados com Sugestão por Perfil")
    perfil_escolhido = st.radio(
        "Selecione seu perfil de investidor:",
        options=["Conservador", "Moderado", "Agressivo"],
        index=1,
        horizontal=True,
        key="perfil_selecionado"
    )

    ref_perfil = PERFIS_ALOCACAO[perfil_escolhido]
    pc = st.columns(5)
    for i, (k, v) in enumerate(ref_perfil.items()):
        pc[i].metric(k, f"{v:.0f}%")

    if not itens_carteira:
        st.info("Selecione ao menos um ativo na aba Carteira Unificada para personalizar os percentuais.")
    else:
        sugestao_ativos = calcular_pesos_sugeridos(itens_carteira, perfil_escolhido)
        assinatura_atual = tuple(sorted(itens_carteira))
        chave_assinatura = f"assinatura_carteira_{perfil_escolhido}"

        # Detecta inclusão ou remoção de ativos e redistribui automaticamente para somar 100%
        if st.session_state.get(chave_assinatura) != assinatura_atual:
            for it, val_s in sugestao_ativos.items():
                st.session_state[f"pers_{it[0]}_{it[1]}_{perfil_escolhido}"] = float(val_s)
            st.session_state[chave_assinatura] = assinatura_atual

        if st.button("↩️ Restaurar Sugestão Automática do Perfil", key=f"reset_{perfil_escolhido}"):
            for it, val_s in sugestao_ativos.items():
                st.session_state[f"pers_{it[0]}_{it[1]}_{perfil_escolhido}"] = float(val_s)
            st.session_state[chave_assinatura] = assinatura_atual
            st.rerun()

        st.caption("Ao incluir ou remover qualquer ativo na aba Carteira Unificada, os percentuais se redistribuem automaticamente para fechar em 100% conforme o perfil escolhido.")

        cols_pers = st.columns(min(len(itens_carteira), 4))
        pesos_pers = {}
        soma_pers = 0.0
        for idx, (classe, nome) in enumerate(itens_carteira):
            chave_input = f"pers_{classe}_{nome}_{perfil_escolhido}"
            if chave_input not in st.session_state:
                st.session_state[chave_input] = float(sugestao_ativos.get((classe, nome), 0.0))
            with cols_pers[idx % 4]:
                v_pers = st.number_input(
                    f"% {nome} ({classe})",
                    min_value=0.0, max_value=100.0, step=1.0, key=chave_input
                )
                pesos_pers[(classe, nome)] = float(v_pers)
                soma_pers += float(v_pers)

        if abs(soma_pers - 100.0) > 0.1:
            st.warning(f"⚠️ A soma está em {soma_pers:.1f}%. Ajuste para fechar em 100%.")
        else:
            st.success("✅ Percentuais somam 100,0%.")

        linhas_pers = []
        for classe, nome in itens_carteira:
            r = buscar_linha_ativo(classe, nome)
            if r is None:
                continue
            p_item = pesos_pers[(classe, nome)]
            val_aloc = round(capital_total * (p_item / 100.0), 2)
            if classe in ("Ação", "Internacional", "ETF", "FII"):
                pr = float(r["Preço (R$)"])
                qtd = int(val_aloc // pr) if pr > 0 else 0
                custo_ef = qtd * pr
                fator = custo_ef / max(capital_total, 1.0)
                det = f"{qtd} unid."
            else:
                fator = val_aloc / max(capital_total, 1.0)
                det = f"Taxa líq. {r['Taxa Líq. (% a.a.)']}%"
            linhas_pers.append({
                "Classe": classe, "Ativo": nome,
                "Sugestão Perfil (%)": sugestao_ativos.get((classe, nome), 0.0),
                "Seu Percentual (%)": p_item, "Valor Alocado (R$)": val_aloc,
                "Qtd. Est.": det,
                col_lucro_bruto: round(float(r[col_lucro_bruto]) * fator, 2),
                col_desc_ir_hoje: round(float(r[col_desc_ir_hoje]) * fator, 2),
                col_venda_hoje: round(float(r[col_venda_hoje]) * fator, 2),
                col_lucro: round(float(r[col_lucro]) * fator, 2),
            })

        df_pers_tab = pd.DataFrame(linhas_pers)
        st.dataframe(df_pers_tab, use_container_width=True, hide_index=True)
        mp1, mp2, mp3, mp4 = st.columns(4)
        mp1.metric("Capital Total Distribuído", f"R$ {df_pers_tab['Valor Alocado (R$)'].sum():,.2f}")
        mp2.metric(f"Lucro Bruto ({horizonte_meses}m)", f"R$ {df_pers_tab[col_lucro_bruto].sum():,.2f}")
        mp3.metric("Impostos (Venda Hoje)", f"R$ {df_pers_tab[col_desc_ir_hoje].sum():,.2f}")
        mp4.metric(f"Lucro Líquido ({horizonte_meses}m)", f"R$ {df_pers_tab[col_lucro].sum():,.2f}")

with aba_acoes:
    st.subheader("📈 Análise Completa das Ações BR")
    st.dataframe(df_acoes_vis, use_container_width=True, hide_index=True) if not df_acoes_vis.empty else st.info("Nenhuma ação BR carregada.")

with aba_intl:
    st.subheader("🌎 Análise Completa das Ações Internacionais (convertidas para R$)")
    st.caption(f"Cotação USD/BRL usada na conversão: R$ {usd_brl:.2f}")
    st.dataframe(df_intl_vis, use_container_width=True, hide_index=True) if not df_intl_vis.empty else st.info("Nenhuma ação internacional carregada.")

with aba_etfs:
    st.subheader("🌐 Análise Completa dos ETFs (BR e Globais)")
    st.caption(f"ETFs sem '.SA' são convertidos para R$ usando USD/BRL = R$ {usd_brl:.2f}.")
    st.dataframe(df_etfs, use_container_width=True, hide_index=True) if not df_etfs.empty else st.info("Nenhum ETF carregado.")

with aba_fiis:
    st.subheader("🏢 Análise Completa dos Fundos Imobiliários")
    st.dataframe(df_fiis, use_container_width=True, hide_index=True) if not df_fiis.empty else st.info("Nenhum FII carregado.")

with aba_rf:
    st.subheader("🏦 Análise Completa de Renda Fixa (com IR Regressivo)")
    st.dataframe(df_rf, use_container_width=True, hide_index=True) if not df_rf.empty else st.info("Nenhuma opção de Renda Fixa configurada.")

with aba_graficos:
    st.subheader("📊 Evolução Histórica — Ações BR, Internacionais, ETFs e FIIs")
    precos_todos = pd.concat([precos_acoes, precos_intl, precos_etfs, precos_fiis], axis=1)
    precos_todos = precos_todos.loc[:, ~precos_todos.columns.duplicated()]
    if not precos_todos.empty:
        cg1, cg2, cg3 = st.columns(3)
        with cg1:
            escopo_g = st.radio("Ativos no gráfico:", ["Apenas selecionados na carteira", "Todos os analisados"])
        with cg2:
            dias_g = st.selectbox("Período (dias):", [30, 60, 90, 180, 240, 300, 360], index=2)
        with cg3:
            escala_g = st.radio("Visualização:", ["Rentabilidade (%)", "Base 100", "Preço (R$)"])

        escolhidos_var = [t for t in (sel_acoes + sel_intl + sel_etfs + sel_fiis) if t in precos_todos.columns]
        tks_g = escolhidos_var if escopo_g == "Apenas selecionados na carteira" else precos_todos.columns.tolist()
        if tks_g:
            dt_ini = precos_todos.index.max() - pd.Timedelta(days=dias_g)
            rec = precos_todos.loc[precos_todos.index >= dt_ini, tks_g].dropna(how="all")
            if len(rec) >= 2:
                prim = rec.apply(lambda c: c.dropna().iloc[0] if not c.dropna().empty else np.nan)
                if escala_g == "Rentabilidade (%)":
                    df_p = ((rec / prim) - 1.0) * 100.0
                elif escala_g == "Base 100":
                    df_p = (rec / prim) * 100.0
                else:
                    df_p = rec
                st.line_chart(df_p, use_container_width=True)
        else:
            st.info("Selecione ao menos um ativo de renda variável na aba Carteira Unificada.")

st.caption(
    "Aviso: Ferramenta quantitativa e educacional de apoio à decisão. Sugestões de perfil e cálculos fiscais são estimativas "
    "simplificadas e não constituem recomendação personalizada de investimento ou consultoria tributária."
)
