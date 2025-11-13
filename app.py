import streamlit as st
import pandas as pd
import numpy as np
import io
import time
import chardet
import plotly.express as px
import folium
from folium.plugins import HeatMap
from streamlit_folium import st_folium

st.set_page_config(page_title="Monitor de Queimadas - Painel", layout="wide", page_icon="🔥")
FIG_HEIGHT = 380
FALLBACK_BOUNDS_AL = [[-10.46, -38.95], [-8.82, -35.01]]
FALLBACK_CENTER_AL = [(-10.46 + -8.82) / 2, (-38.95 + -35.01) / 2]

class MetricasOrdenacao:
    def __init__(self):
        self.comparacoes = 0
        self.trocas = 0
    def reset(self):
        self.comparacoes = 0
        self.trocas = 0

def _valor_para_comparacao(v):
    if pd.isna(v):
        return (2, None)
    if isinstance(v, (pd.Timestamp, np.datetime64)):
        return (0, float(pd.Timestamp(v).timestamp()))
    try:
        return (0, float(v))
    except Exception:
        return (1, str(v).lower())

def quicksort(lista, chave, m: MetricasOrdenacao):
    if len(lista) <= 1:
        return lista
    pivot = lista[len(lista) // 2]
    menores, iguais, maiores = [], [], []
    for item in lista:
        m.comparacoes += 1
        a = _valor_para_comparacao(item.get(chave, None))
        b = _valor_para_comparacao(pivot.get(chave, None))
        if a == b:
            iguais.append(item)
        elif a < b:
            menores.append(item)
        else:
            maiores.append(item)
            m.trocas += 1
    return quicksort(menores, chave, m) + iguais + quicksort(maiores, chave, m)

def mergesort(lista, chave, m: MetricasOrdenacao):
    if len(lista) <= 1:
        return lista
    meio = len(lista) // 2
    e = mergesort(lista[:meio], chave, m)
    d = mergesort(lista[meio:], chave, m)
    return _intercalar(e, d, chave, m)

def _intercalar(e, d, chave, m: MetricasOrdenacao):
    res = []
    i = j = 0
    while i < len(e) and j < len(d):
        m.comparacoes += 1
        a = _valor_para_comparacao(e[i].get(chave, None))
        b = _valor_para_comparacao(d[j].get(chave, None))
        if a <= b:
            res.append(e[i])
            i += 1
        else:
            res.append(d[j])
            j += 1
            m.trocas += 1
    if i < len(e):
        res.extend(e[i:])
    if j < len(d):
        res.extend(d[j:])
    return res

def detectar_encoding(bytes_data):
    try:
        res = chardet.detect(bytes_data)
        return res.get('encoding') or 'utf-8'
    except Exception:
        return 'utf-8'

def ler_csv(uploaded_file):
    try:
        raw = uploaded_file.read()
        enc = detectar_encoding(raw)
        s = io.BytesIO(raw)
        for sep in [',', ';', '\t']:
            s.seek(0)
            try:
                df = pd.read_csv(s, sep=sep, encoding=enc)
                if len(df.columns) > 1:
                    return df
            except Exception:
                continue
        try:
            text = raw.decode(enc, errors='ignore')
            df = pd.read_csv(io.StringIO(text), sep=None, engine='python')
            return df
        except Exception:
            return None
    except Exception:
        return None

def normaliza(df):
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(' ', '_') for c in df.columns]
    rename_map = {}
    for c in df.columns:
        if 'data' in c and 'hora' not in c:
            rename_map[c] = 'data'
        if c in ('lat','latitude'):
            rename_map[c] = 'lat'
        if c in ('lon','longitude','long'):
            rename_map[c] = 'lon'
        if 'precip' in c or 'chuva' in c:
            rename_map[c] = 'precipitacao'
        if 'bioma' in c:
            rename_map[c] = 'bioma'
        if 'mun' in c or 'municipio' in c or 'município' in c:
            rename_map[c] = 'municipio'
    if rename_map:
        df = df.rename(columns=rename_map)
    if 'data' in df.columns:
        df['data'] = pd.to_datetime(df['data'], errors='coerce')
    if 'precipitacao' in df.columns:
        df['precipitacao'] = pd.to_numeric(df['precipitacao'], errors='coerce')
    if 'lat' in df.columns and 'lon' in df.columns:
        df['lat'] = pd.to_numeric(df['lat'], errors='coerce')
        df['lon'] = pd.to_numeric(df['lon'], errors='coerce')
    return df

def prepara(df):
    df = normaliza(df)
    if 'municipio' in df.columns:
        df['municipio'] = df['municipio'].astype(str).str.strip()
    if 'bioma' in df.columns:
        df['bioma'] = df['bioma'].astype(str).str.strip()
    must_have = [c for c in ['municipio'] if c in df.columns]
    if must_have:
        df = df.dropna(subset=must_have, how='any')
    return df

def calcular_centro_bounds(df, fallback_center=FALLBACK_CENTER_AL, fallback_bounds=FALLBACK_BOUNDS_AL):
    if 'lat' in df.columns and 'lon' in df.columns and not df['lat'].isna().all() and not df['lon'].isna().all():
        lat_min = float(df['lat'].min())
        lat_max = float(df['lat'].max())
        lon_min = float(df['lon'].min())
        lon_max = float(df['lon'].max())
        pad_lat = max(0.02, (lat_max - lat_min) * 0.06)
        pad_lon = max(0.02, (lon_max - lon_min) * 0.06)
        bounds = [[lat_min - pad_lat, lon_min - pad_lon], [lat_max + pad_lat, lon_max + pad_lon]]
        center = [(lat_min + lat_max) / 2, (lon_min + lon_max) / 2]
        return center, bounds
    return fallback_center, fallback_bounds

def criar_mapa_marcadores(df, center, cor, bounds=None, min_zoom=6, max_zoom=13):
    m = folium.Map(location=center, zoom_start=8, tiles="CartoDB positron", min_zoom=min_zoom, max_zoom=max_zoom)
    if bounds:
        try:
            m.fit_bounds(bounds)
        except Exception:
            pass
    for _, r in df.dropna(subset=['lat','lon']).iterrows():
        popup = (f"<b>Município:</b> {r.get('municipio','N/D')}<br>"
                 f"<b>Bioma:</b> {r.get('bioma','N/D')}<br>"
                 f"<b>Data:</b> {r.get('data','N/D')}<br>"
                 f"<b>Precipitação:</b> {r.get('precipitacao','N/D')}")
        folium.CircleMarker(location=[r['lat'], r['lon']],
                            radius=4,
                            color=cor,
                            fill=True,
                            fill_color=cor,
                            fill_opacity=0.7,
                            popup=popup).add_to(m)
    return m

def criar_mapa_calor(df, center, bounds=None, min_zoom=6, max_zoom=13):
    m = folium.Map(location=center, zoom_start=8, tiles="CartoDB dark_matter", min_zoom=min_zoom, max_zoom=max_zoom)
    heat = df[['lat','lon']].dropna().values.tolist()
    if heat:
        HeatMap(heat, radius=12, blur=18, max_zoom=12).add_to(m)
    if bounds:
        try:
            m.fit_bounds(bounds)
        except Exception:
            pass
    return m

def top_municipios(df, n=10):
    if 'municipio' not in df.columns:
        return pd.DataFrame(columns=['municipio','contagem'])
    t = df['municipio'].value_counts().reset_index()
    t.columns = ['municipio', 'contagem']
    return t.head(n)

def serie_mensal(df):
    if 'data' not in df.columns:
        return pd.DataFrame()
    df2 = df.copy()
    df2['data'] = pd.to_datetime(df2['data'], errors='coerce')
    s = df2.set_index('data').resample('M').size().reset_index(name='contagem')
    s['data'] = s['data'].dt.to_period('M').dt.to_timestamp()
    return s

st.sidebar.title("Configurações")
arquivo_2023 = st.sidebar.file_uploader("Carregue o CSV de 2023", type=["csv"])
arquivo_2024 = st.sidebar.file_uploader("Carregue o CSV de 2024", type=["csv"])
estado = st.sidebar.text_input("Estado analisado", "Alagoas")
algoritmo = st.sidebar.selectbox("Algoritmo de ordenação", ["MergeSort", "QuickSort"])
criterio_ui = st.sidebar.selectbox("Critério para ordenar (aplica aos 2 anos)", ["data","bioma","municipio","precipitacao"])
num_top = st.sidebar.number_input("Top N municípios (gráficos)", min_value=3, max_value=50, value=10)
botao_ordenar = st.sidebar.button("Ordenar e Atualizar")

st.title(f"Monitor de Queimadas — {estado}")
st.markdown("Painel comparativo 2023 vs 2024 — escolha arquivos, algoritmo e critério, depois clique em *Ordenar e Atualizar*")

if not (arquivo_2023 and arquivo_2024):
    st.warning("Envie os dois CSVs (2023 e 2024) pela barra lateral pra começar. Sem eles o painel fica triste.")
else:
    df1 = ler_csv(arquivo_2023)
    arquivo_2023.seek(0)
    df2 = ler_csv(arquivo_2024)
    arquivo_2024.seek(0)

    if df1 is None or df2 is None:
        st.error("Erro ao ler um dos CSVs. Verifique encoding/separador. Se não resolver, manda o CSV aqui que eu dou uma olhada.")
    else:
        df1 = prepara(df1)
        df2 = prepara(df2)
        for d in (df1, df2):
            if 'data' in d.columns:
                d['data'] = pd.to_datetime(d['data'], errors='coerce')
        colmap = {'data':'data','bioma':'bioma','municipio':'municipio','precipitacao':'precipitacao'}
        chave = colmap.get(criterio_ui, 'data')
        centro, bounds = calcular_centro_bounds(df1, fallback_center=FALLBACK_CENTER_AL, fallback_bounds=FALLBACK_BOUNDS_AL)

        if botao_ordenar:
            m1 = MetricasOrdenacao(); m2 = MetricasOrdenacao()
            lista1 = df1.to_dict(orient='records')
            lista2 = df2.to_dict(orient='records')
            t0 = time.time()
            if algoritmo == "QuickSort":
                ord1 = quicksort(lista1, chave, m1)
                ord2 = quicksort(lista2, chave, m2)
            else:
                ord1 = mergesort(lista1, chave, m1)
                ord2 = mergesort(lista2, chave, m2)
            t1 = time.time()
            tempo_total = t1 - t0
            df_ord1 = pd.DataFrame(ord1)
            df_ord2 = pd.DataFrame(ord2)
            if 'data' in df_ord1.columns:
                df_ord1['data'] = pd.to_datetime(df_ord1['data'], errors='coerce')
            if 'data' in df_ord2.columns:
                df_ord2['data'] = pd.to_datetime(df_ord2['data'], errors='coerce')
            st.success(f"Ordenação com {algoritmo} concluída em {tempo_total:.3f}s")
            with st.expander("Métricas da ordenação (detalhado)"):
                st.write(f"2023 — comparações: {m1.comparacoes} • trocas: {m1.trocas}")
                st.write(f"2024 — comparações: {m2.comparacoes} • trocas: {m2.trocas}")
        else:
            st.info("Clique em 'Ordenar e Atualizar' na barra lateral para aplicar ordenação.")
            df_ord1 = df1.copy(); df_ord2 = df2.copy()
            m1 = MetricasOrdenacao(); m2 = MetricasOrdenacao()

        for df_ord in (df_ord1, df_ord2):
            if 'data' in df_ord.columns:
                df_ord['data'] = pd.to_datetime(df_ord['data'], errors='coerce')

        left_col, right_col = st.columns(2)
        descricao_padrao = "Visualizações: (1) distribuição por critério (omitida se critério='data'); (2) top N municípios; (3) série mensal; abaixo: mapas (marcadores + calor)."

        with left_col:
            st.header("Ano 2023 — visualizações")
            st.markdown(descricao_padrao)
            if df_ord1.empty:
                st.warning("Sem dados processáveis para 2023.")
            else:
                if chave != 'data' and chave in df_ord1.columns:
                    fig_dist1 = px.pie(df_ord1, names=chave, title=f"Distribuição por {criterio_ui} — 2023")
                    fig_dist1.update_layout(height=FIG_HEIGHT)
                    st.plotly_chart(fig_dist1, use_container_width=True)
                    st.caption("Participação relativa por valor do critério (2023).")
                else:
                    st.caption("Distribuição por data desabilitada para evitar axis bagunçado.")
                top1 = top_municipios(df_ord1, num_top)
                if not top1.empty:
                    fig_bar1 = px.bar(top1, x='municipio', y='contagem',
                                      title=f"Top {num_top} municípios — 2023",
                                      labels={'contagem':'Número de focos','municipio':'Município'})
                    fig_bar1.update_layout(height=FIG_HEIGHT)
                    st.plotly_chart(fig_bar1, use_container_width=True)
                    st.caption("Municípios com mais focos em 2023 (Top N).")
                serie1 = serie_mensal(df_ord1)
                if not serie1.empty:
                    fig_ts1 = px.line(serie1, x='data', y='contagem',
                                      title="Série mensal — 2023",
                                      labels={'data':'Mês','contagem':'Número de focos'})
                    fig_ts1.update_layout(height=FIG_HEIGHT)
                    st.plotly_chart(fig_ts1, use_container_width=True)
                    st.caption("Evolução mensal (resample mensal).")
                st.subheader("Mapa (marcadores) — 2023")
                centro1, bounds1 = calcular_centro_bounds(df_ord1, fallback_center=FALLBACK_CENTER_AL, fallback_bounds=FALLBACK_BOUNDS_AL)
                mapa_marcadores_2023 = criar_mapa_marcadores(df_ord1, centro1, "red", bounds=bounds1)
                st_folium(mapa_marcadores_2023, width=700, height=420)
                st.caption("Marcadores dos focos em 2023.")
                st.subheader("Mapa de calor — 2023")
                mapa_calor_2023 = criar_mapa_calor(df_ord1, centro1, bounds=bounds1)
                st_folium(mapa_calor_2023, width=700, height=420)
                st.caption("Mapa de calor (densidade) 2023.")

        with right_col:
            st.header("Ano 2024 — visualizações")
            st.markdown(descricao_padrao)
            if df_ord2.empty:
                st.warning("Sem dados processáveis para 2024.")
            else:
                if chave != 'data' and chave in df_ord2.columns:
                    fig_dist2 = px.pie(df_ord2, names=chave, title=f"Distribuição por {criterio_ui} — 2024")
                    fig_dist2.update_layout(height=FIG_HEIGHT)
                    st.plotly_chart(fig_dist2, use_container_width=True)
                    st.caption("Participação relativa por valor do critério (2024).")
                else:
                    st.caption("Distribuição por data desabilitada para evitar axis bagunçado.")
                top2 = top_municipios(df_ord2, num_top)
                if not top2.empty:
                    fig_bar2 = px.bar(top2, x='municipio', y='contagem',
                                      title=f"Top {num_top} municípios — 2024",
                                      labels={'contagem':'Número de focos','municipio':'Município'})
                    fig_bar2.update_layout(height=FIG_HEIGHT)
                    st.plotly_chart(fig_bar2, use_container_width=True)
                    st.caption("Municípios com mais focos em 2024 (Top N).")
                serie2 = serie_mensal(df_ord2)
                if not serie2.empty:
                    fig_ts2 = px.line(serie2, x='data', y='contagem',
                                      title="Série mensal — 2024",
                                      labels={'data':'Mês','contagem':'Número de focos'})
                    fig_ts2.update_layout(height=FIG_HEIGHT)
                    st.plotly_chart(fig_ts2, use_container_width=True)
                    st.caption("Evolução mensal (resample mensal).")
                centro2, bounds2 = calcular_centro_bounds(df_ord2, fallback_center=FALLBACK_CENTER_AL, fallback_bounds=FALLBACK_BOUNDS_AL)
                if bounds2 is None:
                    bounds2 = bounds1 if 'bounds1' in locals() else FALLBACK_BOUNDS_AL
                    centro2 = centro1 if 'centro1' in locals() else FALLBACK_CENTER_AL
                st.subheader("Mapa (marcadores) — 2024")
                mapa_marcadores_2024 = criar_mapa_marcadores(df_ord2, centro2, "blue", bounds=bounds2)
                st_folium(mapa_marcadores_2024, width=700, height=420)
                st.caption("Marcadores dos focos em 2024.")
                st.subheader("Mapa de calor — 2024")
                mapa_calor_2024 = criar_mapa_calor(df_ord2, centro2, bounds=bounds2)
                st_folium(mapa_calor_2024, width=700, height=420)
                st.caption("Mapa de calor (densidade) 2024.")

        st.markdown("---")
        st.markdown("**Resumo rápido (útil pra relatório):**")
        st.markdown(f"- Linhas carregadas (pré-processamento): 2023 = {len(df1)} • 2024 = {len(df2)}")
        st.markdown(f"- Colunas padronizadas: {', '.join(sorted(list(set(df1.columns).union(set(df2.columns)) )) )}")
        nulls1 = df1.isna().sum().to_dict()
        nulls2 = df2.isna().sum().to_dict()
        presentes = {k: int(nulls1.get(k,0)) for k in ['data','lat','lon','precipitacao'] if k in df1.columns}
        presentes2 = {k: int(nulls2.get(k,0)) for k in ['data','lat','lon','precipitacao'] if k in df2.columns}
        st.json({"2023_missing_counts": presentes, "2024_missing_counts": presentes2})
        st.markdown("**Observações técnicas:** altura fixa dos gráficos para manter alinhamento; distribuição por data foi desabilitada porque costuma deixar o eixo bagunçado. Mapas tentam aplicar bounds quando há coords; senão, fallback pra Alagoas.")
