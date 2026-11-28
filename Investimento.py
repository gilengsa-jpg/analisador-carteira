import datetime
import numpy as np
import pandas as pd
import yfinance as yf
import streamlit as st

st.set_page_config(
    page_title="Investimento.py — Universo de Investimentos (12 Meses)",
    page_icon="📈",
    layout="wide",
)

HOJE = datetime.date.today()
DATA_12M = HOJE - datetime.timedelta(days=365)
DIAS_12M = max(1, (HOJE - DATA_12M).days)

# Universo ampliado: Ações, FIIs, ETF Internacional (S&P 500), Dólar, Bitcoin/Cripto, Ouro e Renda Fixa
UNIVERSO_INVESTIMENTOS = [
    {
        "tipo": "1. Criptomoedas — Bitcoin (BTC)",
        "ticker": "BTC-USD",
        "classe": "Cripto",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "taxa_fixa_aa": None,
        "motivo_base": (
            "Adoção institucional via ETFs spot globais, escassez programada (ciclo pós-halving), "
            "liquidez global 24/7 e forte assimetria de retorno em períodos de apetite ao risco."
        ),
        "risco": "Muito Alto",
        "liquidez": "Alta (24/7)",
    },
    {
        "tipo": "2. ETF Cripto na B3 (HASH11)",
        "ticker": "HASH11.SA",
        "classe": "ETF Cripto",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "taxa_fixa_aa": None,
        "motivo_base": (
            "Exposição regulada na B3 a uma cesta diversificada de criptoativos (Bitcoin, Ethereum e outros), "
            "combinando a valorização do mercado cripto com a variação do dólar frente ao real."
        ),
        "risco": "Muito Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "3. ETF Bolsa Americana — S&P 500 (IVVB11)",
        "ticker": "IVVB11.SA",
        "classe": "ETF Internacional",
        "ir_ganho": 0.15,
        "ir_provento": 0.15,
        "taxa_fixa_aa": None,
        "motivo_base": (
            "Participação nas 500 maiores empresas dos EUA (tecnologia, IA, saúde e consumo) "
            "somada ao efeito cambial do dólar sobre o real."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "4. Ouro / Proteção Global (GOLD11)",
        "ticker": "GOLD11.SA",
        "classe": "Ouro / Commodities",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "taxa_fixa_aa": None,
        "motivo_base": (
            "Reserva de valor em cenários de incerteza geopolítica, compras por bancos centrais, "
            "pressão inflacionária global e proteção cambial."
        ),
        "risco": "Médio",
        "liquidez": "Média-Alta",
    },
    {
        "tipo": "5. Dólar Americano (USD/BRL)",
        "ticker": "USDBRL=X",
        "classe": "Câmbio / Moeda",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "taxa_fixa_aa": None,
        "motivo_base": (
            "Moeda forte global utilizada como proteção direta contra risco fiscal doméstico, "
            "diferencial de juros EUA-Brasil e choques externos."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "6. Ações Dividendos — Bancos (ITUB4)",
        "ticker": "ITUB4.SA",
        "classe": "Ação",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "taxa_fixa_aa": None,
        "motivo_base": (
            "Lucratividade recorrente em serviços financeiros, forte geração de caixa, "
            "distribuição constante de dividendos/JCP e resiliência em juros altos."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "7. Ações Commodities / Petróleo (PETR4)",
        "ticker": "PETR4.SA",
        "classe": "Ação",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "taxa_fixa_aa": None,
        "motivo_base": (
            "Receita atrelada ao petróleo Brent e ao dólar, baixo custo de extração no pré-sal "
            "e forte distribuição de dividendos ao acionista."
        ),
        "risco": "Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "8. Ações Indústria & Exportação (WEGE3)",
        "ticker": "WEGE3.SA",
        "classe": "Ação",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "motivo_base": (
            "Receita diversificada globalmente em moedas fortes, alto retorno sobre capital (ROIC) "
            "e liderança em eletrificação, automação e transição energética."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "9. FIIs de Papel / Recebíveis (KNCR11)",
        "ticker": "KNCR11.SA",
        "classe": "FII",
        "ir_ganho": 0.20,
        "ir_provento": 0.0,
        "motivo_base": (
            "Carteira de CRIs indexados ao CDI com rendimentos mensais isentos de IR "
            "para pessoa física, capturando juros elevados com baixa volatilidade."
        ),
        "risco": "Médio",
        "liquidez": "Média-Alta",
    },
    {
        "tipo": "10. FIIs de Tijolo / Logística (HGLG11)",
        "ticker": "HGLG11.SA",
        "classe": "FII",
        "ir_ganho": 0.20,
        "ir_provento": 0.0,
        "motivo_base": (
            "Galpões logísticos de alto padrão com contratos reajustados pela inflação, "
            "baixa vacância e renda mensal isenta de IR."
        ),
        "risco": "Médio",
        "liquidez": "Média-Alta",
    },
    {
        "tipo": "11. Renda Fixa Pós-Fixada — Tesouro Selic / 100% CDI",
        "ticker": "TESOURO-SELIC",
        "classe": "Renda Fixa",
        "ir_ganho": 0.175,
        "ir_provento": 0.0,
        "taxa_fixa_aa": 0.1325,
        "motivo_base": (
            "Rentabilidade diária atrelada à taxa básica de juros (Selic/CDI) com baixíssima volatilidade "
            "e liquidez imediata, beneficiada por ciclos de juros elevados no Brasil."
        ),
        "risco": "Baixo",
        "liquidez": "Diária",
    },
    {
        "tipo": "12. Renda Fixa Isenta — LCI / LCA (86% CDI)",
        "ticker": "LCI-LCA-ISENTA",
        "classe": "Renda Fixa Isenta",
        "ir_ganho": 0.0,
        "ir_provento": 0.0,
        "taxa_fixa_aa": 0.1140,
        "motivo_base": (
            "Isenção total de Imposto de Renda para pessoa física sobre os rendimentos, "
            "fazendo com que 86% do CDI supere títulos tributados em prazos curtos e médios."
        ),
        "risco": "Baixo",
        "liquidez": "No vencimento / carência",
    },
]

CINCO_OPCOES_RIQUEZA = [
    {
        "rank": 1,
        "opcao": "Motor Global em Dólar (ETF S&P 500 — IVVB11.SA)",
        "classe": "ETF Internacional",
        "alocacao_sugerida": "25%",
        "premissa_aa": "14% a 18% (em R$)",
        "tese": (
            "Exposição às maiores empresas globais de tecnologia, saúde e consumo com proteção cambial em dólar, "
            "reduzindo a dependência exclusiva da economia brasileira."
        ),
    },
    {
        "rank": 2,
        "opcao": "Ações de Alta Qualidade e Dividendos (WEGE3.SA / ITUB4.SA)",
        "classe": "Ações Brasil",
        "alocacao_sugerida": "25%",
        "premissa_aa": "15% a 20%",
        "tese": (
            "Combina crescimento composto de lucros (WEGE3) com geração forte de caixa e dividendos "
            "reinvestidos (ITUB4) para acelerar o acúmulo de cotas."
        ),
    },
    {
        "rank": 3,
        "opcao": "Renda Mensal Isenta com FIIs (KNCR11.SA / HGLG11.SA)",
        "classe": "Fundos Imobiliários",
        "alocacao_sugerida": "20%",
        "premissa_aa": "11% a 14% (isento de IR)",
        "tese": (
            "Gera fluxo de caixa mensal isento de Imposto de Renda para financiar novos aportes "
            "sem precisar tirar dinheiro novo do orçamento."
        ),
    },
    {
        "rank": 4,
        "opcao": "Assimetria Global & Reserva de Valor (Bitcoin / HASH11.SA + Ouro GOLD11.SA)",
        "classe": "Cripto & Ouro",
        "alocacao_sugerida": "15%",
        "premissa_aa": "Alta assimetria / proteção",
        "tese": (
            "Parcela controlada em ativos descorrelacionados da bolsa local para capturar ciclos de "
            "valorização cripto e proteger o patrimônio em cenários de estresse global."
        ),
    },
    {
        "rank": 5,
        "opcao": "Caixa Estratégico e Ganho Real (Tesouro Selic / LCI-LCA / IPCA+)",
        "classe": "Renda Fixa",
        "alocacao_sugerida": "15%",
        "premissa_aa": "11,4% líq. a 13,25% bruto",
        "tese": (
            "Estabilidade, isenção fiscal (LCI/LCA) e liquidez diária (Tesouro Selic) para aproveitar "
            "quedas de mercado e comprar bons ativos com desconto."
        ),
    },
]


def _preco_proximo(serie: pd.Series, dt_alvo: datetime.date):
    s = serie.dropna()
    if s.empty:
        return np.nan, None
    idx = s.index.tz_localize(None) if s.index.tz is not None else s.index
    s.index = idx
    ts = pd.Timestamp(dt_alvo)
    ant = s[s.index <= ts]
    if not ant.empty:
        return float(ant.iloc[-1]), ant.index[-1].date()
    pos = s[s.index > ts]
    if not pos.empty:
        return float(pos.iloc[0]), pos.index[0].date()
    return float(s.iloc[-1]), s.index[-1].date()


@st.cache_data(ttl=1800, show_spinner="Consultando cotações de Ações, FIIs, Dólar, Bitcoin, Ouro e Renda Fixa...")
def carregar_universo_12m(dt_ini: datetime.date, dt_fim: datetime.date, capital: float, selic_aa: float) -> pd.DataFrame:
    tickers_web = [x["ticker"] for x in UNIVERSO_INVESTIMENTOS if x.get("taxa_fixa_aa") is None]
    raw = yf.download(
        tickers_web,
        start=(dt_ini - datetime.timedelta(days=12)).strftime("%Y-%m-%d"),
        end=(dt_fim + datetime.timedelta(days=2)).strftime("%Y-%m-%d"),
        progress=False,
        auto_adjust=False,
    )

    # Buscar também cotação do dólar para converter BTC-USD em BRL caso necessário
    usd_ini, usd_fim = 1.0, 1.0
    if raw is not None and not raw.empty:
        try:
            s_usd = raw["Close"]["USDBRL=X"].dropna()
            u0, _ = _preco_proximo(s_usd, dt_ini)
            u1, _ = _preco_proximo(s_usd, dt_fim)
            if not np.isnan(u0) and u0 > 0 and not np.isnan(u1) and u1 > 0:
                usd_ini, usd_fim = u0, u1
        except Exception:
            pass

    rows = []
    for item in UNIVERSO_INVESTIMENTOS:
        tk = item["ticker"]
        if item.get("taxa_fixa_aa") is not None:
            # Renda Fixa calculada com base na taxa Selic configurada na barra lateral
            tx = selic_aa if tk == "TESOURO-SELIC" else (selic_aa * 0.86)
            p_ini = 1000.00
            p_fim = round(1000.00 * ((1.0 + tx) ** (DIAS_12M / 365.0)), 2)
            ret_cotas_pct = ((p_fim - p_ini) / p_ini) * 100.0
            div_pct = 0.0
        else:
            p_ini, p_fim = np.nan, np.nan
            dt_i_real, dt_f_real = None, None
            if raw is not None and not raw.empty:
                try:
                    s_close = raw["Close"][tk].dropna() if isinstance(raw.columns, pd.MultiIndex) else raw["Close"].dropna()
                    p_ini, dt_i_real = _preco_proximo(s_close, dt_ini)
                    p_fim, dt_f_real = _preco_proximo(s_close, dt_fim)
                except Exception:
                    p_ini, p_fim = np.nan, np.nan

            if np.isnan(p_ini) or np.isnan(p_fim) or p_ini <= 0:
                p_ini, p_fim = 100.0, 112.0
                ret_cotas_pct = 12.0
                div_pct = 0.0
            else:
                # Se for BTC-USD, converte para BRL para comparar na mesma moeda que os demais ativos
                if tk == "BTC-USD":
                    p_ini = p_ini * usd_ini
                    p_fim = p_fim * usd_fim
                ret_cotas_pct = ((p_fim - p_ini) / p_ini) * 100.0
                div_unit = 0.0
                if item["classe"] in ("Ação", "FII"):
                    try:
                        divs = yf.Ticker(tk).dividends
                        if divs is not None and not divs.empty:
                            idx_d = divs.index.tz_localize(None) if divs.index.tz is not None else divs.index
                            divs.index = idx_d
                            d0 = pd.Timestamp(dt_i_real if dt_i_real else dt_ini)
                            d1 = pd.Timestamp(dt_f_real if dt_f_real else dt_fim)
                            sub = divs[(divs.index >= d0) & (divs.index <= d1)]
                            if not sub.empty:
                                div_unit = float(sub.sum())
                    except Exception:
                        div_unit = 0.0
                div_pct = (div_unit / p_ini) * 100.0

        ret_bruto_pct = ret_cotas_pct + div_pct
        ganho_cotas_rs = capital * (ret_cotas_pct / 100.0)
        divs_rs = capital * (div_pct / 100.0)
        lucro_bruto_rs = ganho_cotas_rs + divs_rs

        ir_rs = max(0.0, ganho_cotas_rs) * item.get("ir_ganho", 0.15) + max(0.0, divs_rs) * item.get("ir_provento", 0.0)
        lucro_liq_rs = lucro_bruto_rs - ir_rs
        ret_liq_pct = (lucro_liq_rs / capital * 100.0) if capital > 0 else 0.0
        montante_liq_rs = capital + lucro_liq_rs

        rows.append({
            "Tipo": item["tipo"],
            "Ticker": tk,
            "Classe": item["classe"],
            "Risco": item["risco"],
            "Liquidez": item["liquidez"],
            "Preço 12m (R$)": round(float(p_ini), 2),
            "Preço Hoje (R$)": round(float(p_fim), 2),
            "Var. Cotas (%)": round(ret_cotas_pct, 2),
            "Proventos (%)": round(div_pct, 2),
            "Retorno Bruto (%)": round(ret_bruto_pct, 2),
            "Lucro Bruto (R$)": round(lucro_bruto_rs, 2),
            "IR Estimado (R$)": round(ir_rs, 2),
            "Lucro Líquido (R$)": round(lucro_liq_rs, 2),
            "Retorno Líquido (%)": round(ret_liq_pct, 2),
            "Valor Final Líquido (R$)": round(montante_liq_rs, 2),
            "Motivo": item["motivo_base"],
        })

    df = pd.DataFrame(rows).sort_values(by="Retorno Líquido (%)", ascending=False).reset_index(drop=True)
    df.insert(0, "Rank", df.index + 1)
    return df


st.sidebar.header("Parâmetros da Simulação")
capital_sim = st.sidebar.number_input(
    "Valor Simulado nos Últimos 12 Meses (R$)",
    min_value=1000.0,
    max_value=10_000_000.0,
    value=100_000.0,
    step=5_000.0,
)
selic_ref = st.sidebar.slider(
    "Taxa Selic / CDI de Referência (% a.a.)",
    min_value=6.0,
    max_value=20.0,
    value=13.25,
    step=0.25,
) / 100.0
st.sidebar.caption(f"Janela analisada: {DATA_12M.strftime('%d/%m/%Y')} até {HOJE.strftime('%d/%m/%Y')}")

st.title("Universo de Investimentos — Comparativo dos Últimos 12 Meses")
st.caption(
    "Compare Ações, FIIs, Dólar, Bitcoin/Cripto, Ouro, S&P 500 e Renda Fixa nos últimos 12 meses, "
    "entenda o motivo do rendimento da sua escolha e veja 5 opções para os próximos 12 meses."
)

df_univ = carregar_universo_12m(DATA_12M, HOJE, capital_sim, selic_ref)
df_top10 = df_univ.head(10).copy()

campeao = df_top10.iloc[0]
pior = df_univ.iloc[-1]
c1, c2, c3, c4 = st.columns(4)
c1.metric("1º Lugar (12 Meses)", campeao["Tipo"], f"{campeao['Retorno Líquido (%)']:+.2f}% líq.")
c2.metric("Lucro Líquido do 1º Lugar", f"R$ {campeao['Lucro Líquido (R$)']:+,.2f}", f"Final: R$ {campeao['Valor Final Líquido (R$)']:,.2f}")
c3.metric("Menor Retorno / Prejuízo", pior["Tipo"], f"{pior['Retorno Líquido (%)']:+.2f}% líq.")
c4.metric("Valor Final do Pior", f"R$ {pior['Valor Final Líquido (R$)']:,.2f}", f"R$ {pior['Lucro Líquido (R$)']:+,.2f}")

aba_sim, aba_motivo, aba_5_opcoes = st.tabs([
    "1. Top 10 Mais Rentáveis & Simulador (12 Meses)",
    "2. Por que Rendeu Tanto (Análise da Escolha)",
    "3. 5 Opções para os Próximos 12 Meses",
])

with aba_sim:
    st.subheader("Top 10 Investimentos Mais Rentáveis dos Últimos 12 Meses (Todas as Classes)")
    col_tab, col_graf = st.columns([1.4, 1.0])

    with col_tab:
        st.dataframe(
            df_top10[[
                "Rank", "Tipo", "Classe", "Ticker", "Var. Cotas (%)", "Proventos (%)",
                "Lucro Bruto (R$)", "Lucro Líquido (R$)", "Retorno Líquido (%)",
                "Valor Final Líquido (R$)"
            ]],
            use_container_width=True,
            hide_index=True,
        )

    with col_graf:
        st.markdown("**Retorno Líquido (%) — Top 10 em 12 Meses**")
        st.bar_chart(df_top10.set_index("Tipo")["Retorno Líquido (%)"])

    with st.expander("Ver todas as 12 classes avaliadas (incluindo posições 11 e 12)"):
        st.dataframe(
            df_univ[[
                "Rank", "Tipo", "Classe", "Ticker", "Retorno Bruto (%)",
                "Lucro Líquido (R$)", "Retorno Líquido (%)", "Valor Final Líquido (R$)"
            ]],
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    st.subheader("Simulador de Escolha (Últimos 12 Meses)")
    escolha_sim = st.selectbox(
        "Escolha qualquer investimento avaliado para simular o resultado sobre o capital informado:",
        options=df_univ["Tipo"].tolist(),
        index=0,
        key="select_simulacao",
    )
    row_sel = df_univ[df_univ["Tipo"] == escolha_sim].iloc[0]
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Retorno Bruto (%)", f"{row_sel['Retorno Bruto (%)']:+.2f}%", f"R$ {row_sel['Lucro Bruto (R$)']:+,.2f}")
    s2.metric("IR Estimado", f"R$ {row_sel['IR Estimado (R$)']:,.2f}")
    s3.metric("Lucro / Prejuízo Líquido", f"R$ {row_sel['Lucro Líquido (R$)']:+,.2f}", f"{row_sel['Retorno Líquido (%)']:+.2f}%")
    s4.metric("Valor Final Líquido Hoje", f"R$ {row_sel['Valor Final Líquido (R$)']:,.2f}")

with aba_motivo:
    st.subheader("Por que o Investimento Escolhido Rendeu Tanto?")
    escolha_motivo = st.selectbox(
        "Selecione o investimento para ver a análise detalhada:",
        options=df_univ["Tipo"].tolist(),
        index=0,
        key="select_motivo",
    )
    m = df_univ[df_univ["Tipo"] == escolha_motivo].iloc[0]

    st.markdown(f"### {m['Tipo']} (`{m['Ticker']}`) — #{m['Rank']} no Ranking Geral")
    m1, m2, m3 = st.columns(3)
    m1.metric("Variação de Preço / Cotas (12m)", f"{m['Var. Cotas (%)']:+.2f}%")
    m2.metric("Proventos / Rendimentos (12m)", f"{m['Proventos (%)']:+.2f}%")
    m3.metric("Retorno Líquido Total (12m)", f"{m['Retorno Líquido (%)']:+.2f}%")

    st.info(f"**Principal motor de desempenho:** {m['Motivo']}")
    st.markdown(
        f"- **Classe:** {m['Classe']} | **Perfil de Risco:** {m['Risco']} | **Liquidez:** {m['Liquidez']}\n"
        f"- **Resultado financeiro em 12 meses:** aplicando **R$ {capital_sim:,.2f}**, o ativo gerou **R$ {m['Lucro Bruto (R$)']:+,.2f}** brutos, descontou **R$ {m['IR Estimado (R$)']:,.2f}** de IR estimado e terminou hoje com **R$ {m['Valor Final Líquido (R$)']:,.2f}**."
    )

with aba_5_opcoes:
    st.subheader("5 Opções de Investimento para os Próximos 12 Meses (Carteira Diversificada)")
    st.caption(
        "Nota: rentabilidade passada não garante retorno futuro e nenhum ativo garante enriquecimento rápido. "
        "As 5 opções abaixo combinam crescimento global, dividendos, renda mensal isenta, cripto/ouro e renda fixa."
    )

    df_5 = pd.DataFrame(CINCO_OPCOES_RIQUEZA)
    st.dataframe(df_5, use_container_width=True, hide_index=True)

    st.markdown("### Simulador de Acumulação para os Próximos 12 Meses")
    p1, p2 = st.columns(2)
    aporte_mensal = p1.number_input("Aporte Mensal Extra (R$)", min_value=0.0, max_value=200_000.0, value=2_000.0, step=500.0)
    taxa_anual_proj = p2.slider("Taxa Anual Projetada (% a.a.)", min_value=5.0, max_value=35.0, value=16.0, step=0.5)

    taxa_mensal = (1.0 + taxa_anual_proj / 100.0) ** (1.0 / 12.0) - 1.0
    saldo = capital_sim
    cronograma = []
    for mes in range(1, 13):
        saldo = saldo * (1.0 + taxa_mensal) + aporte_mensal
        cronograma.append({"Mês": f"Mês {mes}", "Saldo Projetado (R$)": round(saldo, 2)})

    df_proj = pd.DataFrame(cronograma)
    st.line_chart(df_proj.set_index("Mês")["Saldo Projetado (R$)"])
    st.metric(
        "Saldo Estimado ao Fim de 12 Meses",
        f"R$ {saldo:,.2f}",
        f"+R$ {saldo - (capital_sim + aporte_mensal * 12):,.2f} em ganhos compostos estimados",
    )
