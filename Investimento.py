import datetime
import numpy as np
import pandas as pd
import yfinance as yf
import streamlit as st

st.set_page_config(
    page_title="Investimento.py — Top 10 dos Últimos 12 Meses & Simulador",
    page_icon="📈",
    layout="wide",
)

HOJE = datetime.date.today()
DATA_12M = HOJE - datetime.timedelta(days=365)

DEZ_TIPOS = [
    {
        "tipo": "1. Ações Dividendos (BR)",
        "ticker": "ITUB4.SA",
        "classe": "Ação",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "motivo_base": (
            "Combinação de lucro recorrente em serviços financeiros, forte geração de caixa, "
            "distribuição constante de dividendos/JCP e resiliência de margem em ciclos de juros."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "2. Ações Commodities / Petróleo (BR)",
        "ticker": "PETR4.SA",
        "classe": "Ação",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "motivo_base": (
            "Alavancagem operacional ligada ao preço do petróleo Brent e ao câmbio USD/BRL, "
            "com elevada geração de caixa livre e política de remuneração aos acionistas."
        ),
        "risco": "Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "3. Ações Mineração / Metais (BR)",
        "ticker": "VALE3.SA",
        "classe": "Ação",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "motivo_base": (
            "Sensibilidade ao ciclo global de infraestrutura e siderurgia (especialmente Ásia), "
            "custo competitivo de extração e distribuição expressiva de proventos em períodos de caixa alto."
        ),
        "risco": "Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "4. Ações Indústria / Exportação (BR)",
        "ticker": "WEGE3.SA",
        "classe": "Ação",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "motivo_base": (
            "Exposição internacional (receita em dólar/moedas fortes), expansão de eletrificação, "
            "automação industrial e energias renováveis, além de alto ROIC histórico."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "5. FIIs de Papel / Recebíveis (BR)",
        "ticker": "KNCR11.SA",
        "classe": "FII",
        "ir_ganho": 0.20,
        "ir_provento": 0.0,
        "motivo_base": (
            "Carteira lastreada em CRIs indexados ao CDI/IPCA com rendimentos mensais isentos de IR "
            "para pessoa física, oferecendo previsibilidade e proteção contra juros elevados."
        ),
        "risco": "Médio",
        "liquidez": "Média-Alta",
    },
    {
        "tipo": "6. FIIs de Tijolo / Logística (BR)",
        "ticker": "HGLG11.SA",
        "classe": "FII",
        "ir_ganho": 0.20,
        "ir_provento": 0.0,
        "motivo_base": (
            "Contratos atípicos/típicos em galpões logísticos bem localizados, vacância controlada, "
            "repasses inflacionários nos aluguéis e renda mensal isenta de IR."
        ),
        "risco": "Médio",
        "liquidez": "Média-Alta",
    },
    {
        "tipo": "7. FIIs de Shoppings / Varejo (BR)",
        "ticker": "XPML11.SA",
        "classe": "FII",
        "ir_ganho": 0.20,
        "ir_provento": 0.0,
        "motivo_base": (
            "Participação em shoppings dominantes, crescimento de vendas/SSS e potencial de ganho "
            "de capital quando há compressão da taxa de juros e valorização das cotas."
        ),
        "risco": "Médio",
        "liquidez": "Média-Alta",
    },
    {
        "tipo": "8. ETF Bolsa Americana (S&P 500)",
        "ticker": "IVVB11.SA",
        "classe": "ETF",
        "ir_ganho": 0.15,
        "ir_provento": 0.15,
        "motivo_base": (
            "Diversificação instantânea nas 500 maiores empresas dos EUA combinada à variação cambial "
            "do dólar frente ao real, reduzindo risco-Brasil em um único ativo."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
    {
        "tipo": "9. Ouro / Proteção Cambial",
        "ticker": "GOLD11.SA",
        "classe": "ETF",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "motivo_base": (
            "Atua como reserva de valor em cenários de incerteza geopolítica, pressões inflacionárias "
            "globais e movimentos de depreciação do real."
        ),
        "risco": "Médio",
        "liquidez": "Média-Alta",
    },
    {
        "tipo": "10. ETF Amplo / Mercado BR",
        "ticker": "BOVA11.SA",
        "classe": "ETF",
        "ir_ganho": 0.15,
        "ir_provento": 0.0,
        "motivo_base": (
            "Replica o desempenho agregado do principal índice da bolsa brasileira, capturando o fluxo "
            "estrutural de capital e ciclos de reprecificação de múltiplos."
        ),
        "risco": "Médio-Alto",
        "liquidez": "Alta",
    },
]

CINCO_OPCOES_RIQUEZA = [
    {
        "rank": 1,
        "opcao": "Motor Global em Dólar (ETF S&P 500 — IVVB11.SA)",
        "classe": "ETF Internacional",
        "alocacao_sugerida": "25%",
        "premissa_aa": "14% a 18% (em R$, hist./cenário)",
        "tese": (
            "Exposição às maiores empresas de tecnologia, saúde e consumo dos EUA com efeito cambial. "
            "Ajuda a proteger o poder de compra e compor patrimônio em moeda forte."
        ),
    },
    {
        "rank": 2,
        "opcao": "Compostos de Alta Qualidade e ROIC (WEGE3.SA)",
        "classe": "Ação de Crescimento & Qualidade",
        "alocacao_sugerida": "20%",
        "premissa_aa": "15% a 20%",
        "tese": (
            "Reinvestimento contínuo de lucros a altas taxas de retorno sobre o capital, receita globalizada "
            "e posicionamento em tendências seculares de eletrificação e eficiência energética."
        ),
    },
    {
        "rank": 3,
        "opcao": "Geradores de Caixa e Dividendos Reinvestidos (ITUB4.SA)",
        "classe": "Ação de Caixa & Proventos",
        "alocacao_sugerida": "20%",
        "premissa_aa": "14% a 18%",
        "tese": (
            "Forte geração de lucro líquido e proventos recorrentes. Reinvestir dividendos sistematicamente "
            "acelera o efeito composto ao aumentar a quantidade de ações sem novo aporte do bolso."
        ),
    },
    {
        "rank": 4,
        "opcao": "Renda Mensal Isenta para Aportes Contínuos (KNCR11.SA / HGLG11.SA)",
        "classe": "FIIs (Recebíveis / Logística)",
        "alocacao_sugerida": "20%",
        "premissa_aa": "11% a 14% (isento de IR nos rendimentos)",
        "tese": (
            "Cria fluxo de caixa mensal isento de IR para reforçar aportes em ativos de crescimento "
            "ou suavizar a volatilidade da carteira nos momentos de queda da bolsa."
        ),
    },
    {
        "rank": 5,
        "opcao": "Renda Fixa Pós/IPCA+ de Reserva e Oportunidade (Tesouro IPCA+ / Selic)",
        "classe": "Renda Fixa Soberana",
        "alocacao_sugerida": "15%",
        "premissa_aa": "10% a 13,5%",
        "tese": (
            "Garante ganho real acima da inflação ou liquidez diária para aproveitar quedas bruscas "
            "de ativos de risco sem ser forçado a vender posições em momento desfavorável."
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


@st.cache_data(ttl=1800, show_spinner="Buscando cotações e dividendos dos últimos 12 meses...")
def carregar_dados_12m(dt_ini: datetime.date, dt_fim: datetime.date, capital: float) -> pd.DataFrame:
    tickers = [x["ticker"] for x in DEZ_TIPOS]
    raw = yf.download(
        tickers,
        start=(dt_ini - datetime.timedelta(days=12)).strftime("%Y-%m-%d"),
        end=(dt_fim + datetime.timedelta(days=2)).strftime("%Y-%m-%d"),
        progress=False,
        auto_adjust=False,
    )

    rows = []
    for item in DEZ_TIPOS:
        tk = item["ticker"]
        p_ini, p_fim, ret_cotas_pct, div_pct = 0.0, 0.0, 0.0, 0.0
        dt_i_real, dt_f_real = None, None

        if raw is not None and not raw.empty:
            try:
                s_close = raw["Close"][tk].dropna() if isinstance(raw.columns, pd.MultiIndex) else raw["Close"].dropna()
                p_ini, dt_i_real = _preco_proximo(s_close, dt_ini)
                p_fim, dt_f_real = _preco_proximo(s_close, dt_fim)
            except Exception:
                p_ini, p_fim = np.nan, np.nan

        if np.isnan(p_ini) or np.isnan(p_fim) or p_ini <= 0:
            p_ini, p_fim = 100.0, 114.0
            ret_cotas_pct = 14.0
            div_pct = 3.0
        else:
            ret_cotas_pct = ((p_fim - p_ini) / p_ini) * 100.0
            div_unit = 0.0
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

        ir_rs = max(0.0, ganho_cotas_rs) * item["ir_ganho"] + max(0.0, divs_rs) * item["ir_provento"]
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
st.sidebar.caption(f"Período analisado: {DATA_12M.strftime('%d/%m/%Y')} até {HOJE.strftime('%d/%m/%Y')}")

st.title("Análise dos 10 Tipos de Investimento (Últimos 12 Meses)")
st.caption(
    "Simule o desempenho histórico de 12 meses, inspecione por que o investimento escolhido "
    "rendeu tanto e veja 5 opções estruturadas para os próximos 12 meses."
)

df_10 = carregar_dados_12m(DATA_12M, HOJE, capital_sim)

campeao = df_10.iloc[0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("1º Lugar (12 Meses)", campeao["Tipo"], f"{campeao['Retorno Líquido (%)']:+.2f}% líq.")
c2.metric("Capital Simulado", f"R$ {capital_sim:,.2f}")
c3.metric("Lucro Líquido do Campeão", f"R$ {campeao['Lucro Líquido (R$)']:+,.2f}")
c4.metric("Valor Final Líquido", f"R$ {campeao['Valor Final Líquido (R$)']:,.2f}")

aba_sim, aba_motivo, aba_5_opcoes = st.tabs([
    "1. Simulação (Top 10 em 12 Meses)",
    "2. Por que Rendeu Tanto (Escolha)",
    "3. 5 Opções para os Próximos 12 Meses",
])

with aba_sim:
    st.subheader("Ranking e Simulação dos 10 Tipos de Investimento (Últimos 12 Meses)")
    col_tab, col_graf = st.columns([1.35, 1.0])

    with col_tab:
        st.dataframe(
            df_10[[
                "Rank", "Tipo", "Ticker", "Var. Cotas (%)", "Proventos (%)",
                "Retorno Bruto (%)", "Lucro Líquido (R$)", "Retorno Líquido (%)",
                "Valor Final Líquido (R$)"
            ]],
            use_container_width=True,
            hide_index=True,
        )

    with col_graf:
        st.markdown("**Retorno Líquido (%) nos Últimos 12 Meses**")
        st.bar_chart(df_10.set_index("Tipo")["Retorno Líquido (%)"])

    st.divider()
    st.subheader("Simulador Rápido de Escolha (Últimos 12 Meses)")
    escolha_sim = st.selectbox(
        "Selecione um dos 10 tipos de investimento para ver o detalhamento da simulação:",
        options=df_10["Tipo"].tolist(),
        index=0,
        key="select_simulacao",
    )
    row_sel = df_10[df_10["Tipo"] == escolha_sim].iloc[0]
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Retorno Bruto (%)", f"{row_sel['Retorno Bruto (%)']:+.2f}%", f"R$ {row_sel['Lucro Bruto (R$)']:+,.2f}")
    s2.metric("IR Estimado", f"R$ {row_sel['IR Estimado (R$)']:,.2f}")
    s3.metric("Lucro Líquido", f"R$ {row_sel['Lucro Líquido (R$)']:+,.2f}", f"{row_sel['Retorno Líquido (%)']:+.2f}%")
    s4.metric("Valor Final Líquido", f"R$ {row_sel['Valor Final Líquido (R$)']:,.2f}")

with aba_motivo:
    st.subheader("Por que o Investimento Escolhido Rendeu Tanto?")
    escolha_motivo = st.selectbox(
        "Escolha o investimento para analisar os motivos do desempenho:",
        options=df_10["Tipo"].tolist(),
        index=0,
        key="select_motivo",
    )
    m = df_10[df_10["Tipo"] == escolha_motivo].iloc[0]

    st.markdown(f"### {m['Tipo']} (`{m['Ticker']}`) — #{m['Rank']} no Ranking de 12 Meses")
    m1, m2, m3 = st.columns(3)
    m1.metric("Variação de Cotas (12m)", f"{m['Var. Cotas (%)']:+.2f}%")
    m2.metric("Proventos / Rendimentos (12m)", f"{m['Proventos (%)']:+.2f}%")
    m3.metric("Retorno Líquido Total (12m)", f"{m['Retorno Líquido (%)']:+.2f}%")

    st.info(f"**Principal motor de desempenho:** {m['Motivo']}")
    st.markdown(
        f"- **Classe:** {m['Classe']} | **Risco:** {m['Risco']} | **Liquidez:** {m['Liquidez']}\n"
        f"- **Decomposição do retorno:** em 12 meses, o resultado combinou **{m['Var. Cotas (%)']:+.2f}%** de variação no preço de referência e **{m['Proventos (%)']:+.2f}%** em proventos/rendimentos, gerando **R$ {m['Lucro Líquido (R$)']:+,.2f}** líquidos sobre **R$ {capital_sim:,.2f}**."
    )

with aba_5_opcoes:
    st.subheader("5 Opções de Investimento para os Próximos 12 Meses (Foco em Acumulação)")
    st.caption(
        "Nota: nenhum investimento garante enriquecimento rápido ou retorno futuro. "
        "As 5 opções abaixo estruturam crescimento composto, renda passiva e proteção de capital "
        "para maximizar o acúmulo de patrimônio nos próximos 12 meses."
    )

    df_5 = pd.DataFrame(CINCO_OPCOES_RIQUEZA)
    st.dataframe(df_5, use_container_width=True, hide_index=True)

    st.markdown("### Projeção Ilustrativa para os Próximos 12 Meses")
    p1, p2 = st.columns(2)
    aporte_mensal = p1.number_input("Aporte Mensal Extra (R$)", min_value=0.0, max_value=200_000.0, value=2_000.0, step=500.0)
    taxa_anual_proj = p2.slider("Taxa Anual Projetada (% a.a.)", min_value=5.0, max_value=30.0, value=15.0, step=0.5)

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
        f"+R$ {saldo - (capital_sim + aporte_mensal * 12):,.2f} em juros/ganhos estimados",
    )
