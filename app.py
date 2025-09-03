
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="Biomasa Piña — Inducción", layout="wide")

st.title("📈 Biomasa Piña — Decisión de Inducción (UAV + Campo)")
st.markdown("""
Subí el **Excel** con tus hojas **Campo_Muestras**, **Indices_UAV** y **Umbrales**.
El sistema calibrará **por etapa** (F-5 ... F+2), estimará **peso de planta** y marcará **APTO / NO APTO** según umbrales por cultivar.
""")

uploaded = st.file_uploader("Cargar Excel (.xlsx)", type=["xlsx"])

@st.cache_data
def _read_excel(file):
    xls = pd.ExcelFile(file)
    sheets = {name: xls.parse(name) for name in xls.sheet_names}
    return sheets

def _safe_cols(df):
    return [c.strip() for c in df.columns]

def compute_models(campo, indices):
    # Join by PlantaID and EtapaF (and Lote if present)
    join_keys = [k for k in ['Lote','PlantaID','EtapaF'] if k in campo.columns and k in indices.columns]
    if not join_keys:
        join_keys = ['PlantaID']
    df = pd.merge(indices, campo, on=join_keys, how='left', suffixes=('_idx','_camp'))
    idx_cols = [c for c in indices.columns if c.upper() in ['NDVI','GNDVI','OSAVI','GDVI','RDVI','MCARI','NDRE','CHM']]
    etapas = sorted(df['EtapaF'].dropna().astype(str).unique())
    models = {}  # etapa -> dict(best_idx, slope, intercept, rsq)
    for etapa in etapas:
        sub = df[(df['EtapaF'].astype(str)==etapa) & (~df['PesoPlanta_kg'].isna())].copy()
        best = None
        for idx in idx_cols:
            x = sub[idx].astype(float)
            y = sub['PesoPlanta_kg'].astype(float)
            mask = (~x.isna()) & (~y.isna())
            if mask.sum() < 3:
                continue
            x1 = x[mask].values
            y1 = y[mask].values
            A = np.vstack([x1, np.ones_like(x1)]).T
            m, b = np.linalg.lstsq(A, y1, rcond=None)[0]
            yhat = m*x1 + b
            ss_res = np.sum((y1 - yhat)**2)
            ss_tot = np.sum((y1 - np.mean(y1))**2)
            rsq = 1 - ss_res/ss_tot if ss_tot>0 else np.nan
            entry = {'best_idx': idx, 'slope': m, 'intercept': b, 'rsq': rsq}
            if (best is None) or (rsq > best['rsq']):
                best = entry
        if best is not None:
            models[etapa] = best
    return models

def predict_all(indices, campo, models, umbrales):
    df = pd.merge(indices, campo[['PlantaID','Cultivar']].drop_duplicates(), on='PlantaID', how='left')
    preds = []
    for _, row in df.iterrows():
        etapa = str(row.get('EtapaF', ''))
        model = models.get(etapa)
        pred = np.nan
        idx_used = None
        if model is not None:
            idx_name = model['best_idx']
            idx_used = idx_name
            x = row.get(idx_name, np.nan)
            if pd.notna(x):
                pred = model['slope']*float(x) + model['intercept']
        cult = row.get('Cultivar', None)
        umbral = np.nan
        if cult is not None and 'Cultivar' in umbrales.columns:
            match = umbrales[umbrales['Cultivar'].astype(str).str.lower()==str(cult).lower()]
            if not match.empty:
                umbral = match['Umbral_kg_para_inducir'].values[0]
        preds.append((pred, idx_used, umbral))
    df['Pred_Peso_kg'] = [p[0] for p in preds]
    df['Indice_Usado'] = [p[1] for p in preds]
    df['Umbral_kg'] = [p[2] for p in preds]
    df['Decision'] = np.where((~df['Pred_Peso_kg'].isna()) & (~df['Umbral_kg'].isna()) & (df['Pred_Peso_kg']>=df['Umbral_kg']), 'APTO','NO APTO')
    return df

def pct_apto(df):
    valid = df[~df['Decision'].isna()]
    if len(valid)==0:
        return np.nan
    return (valid['Decision']=='APTO').mean()

if uploaded is not None:
    try:
        sheets = _read_excel(uploaded)
        for req in ['Campo_Muestras','Indices_UAV','Umbrales']:
            if req not in sheets:
                st.error(f"Falta la hoja requerida: '{req}'")
                st.stop()
        campo = sheets['Campo_Muestras'].copy()
        indices = sheets['Indices_UAV'].copy()
        umbrales = sheets['Umbrales'].copy()

        campo.columns = _safe_cols(campo)
        indices.columns = _safe_cols(indices)
        umbrales.columns = _safe_cols(umbrales)

        required_campo = {'plantaid','etapaf','cultivar'}
        required_indices = {'plantaid','etapaf'}
        if not required_campo.issubset(set([c.lower() for c in campo.columns])):
            st.error("En Campo_Muestras faltan columnas: PlantaID, EtapaF, Cultivar")
            st.stop()
        if not required_indices.issubset(set([c.lower() for c in indices.columns])):
            st.error("En Indices_UAV faltan columnas: PlantaID, EtapaF y alguna columna de índice (NDVI/NDRE/etc.)")
            st.stop()

        models = compute_models(campo, indices)
        if len(models)==0:
            st.warning("No se pudieron calibrar modelos. Asegúrate de tener PesoPlanta_kg para varias plantas por etapa.")
        else:
            st.success(f"Modelos calibrados para {len(models)} etapa(s).")

        result = predict_all(indices, campo, models, umbrales)

        # Filtros
        col1, col2, col3 = st.columns(3)
        lotes = sorted([x for x in result['Lote'].dropna().unique()]) if 'Lote' in result.columns else []
        etapas = sorted([str(x) for x in result['EtapaF'].dropna().astype(str).unique()])
        cults = sorted([str(x) for x in result['Cultivar'].dropna().astype(str).unique()]) if 'Cultivar' in result.columns else []

        sel_lote = col1.multiselect("Lote", lotes, default=lotes)
        sel_etapa = col2.multiselect("EtapaF", etapas, default=etapas)
        sel_cult = col3.multiselect("Cultivar", cults, default=cults)

        filt = result.copy()
        if lotes:
            filt = filt[filt['Lote'].isin(sel_lote)]
        if etapas:
            filt = filt[filt['EtapaF'].astype(str).isin(sel_etapa)]
        if cults:
            filt = filt[filt['Cultivar'].astype(str).isin(sel_cult)]

        # KPIs
        k1, k2, k3 = st.columns(3)
        p_total = pct_apto(filt)
        p_total_txt = f"**{(p_total*100):.1f}%** APTO" if pd.notna(p_total) else "—"
        k1.metric("Porcentaje APTO (filtro actual)", p_total_txt)
        if 'EtapaF' in filt.columns and len(filt)>0:
            top_etapa = filt.groupby('EtapaF')['Decision'].apply(lambda s: (s=='APTO').mean()).sort_values(ascending=False).head(1)
            if len(top_etapa)>0:
                k2.metric("Etapa con mayor % APTO", f"{top_etapa.index[0]} — {top_etapa.iloc[0]*100:.1f}%")
        if 'Lote' in filt.columns and len(filt)>0:
            top_lote = filt.groupby('Lote')['Decision'].apply(lambda s: (s=='APTO').mean()).sort_values(ascending=False).head(1)
            if len(top_lote)>0:
                k3.metric("Lote con mayor % APTO", f"{top_lote.index[0]} — {top_lote.iloc[0]*100:.1f}%")

        st.subheader("Distribución APTO / NO APTO")
        import plotly.express as px
        g = filt['Decision'].value_counts(dropna=False).rename_axis('Decision').reset_index(name='n')
        g['pct'] = g['n']/g['n'].sum() if g['n'].sum()>0 else 0
        fig = px.pie(g, names='Decision', values='n', hole=0.4)
        fig.update_traces(textinfo='label+percent')
        st.plotly_chart(fig, use_container_width=True)

        colA, colB = st.columns(2)
        with colA:
            if 'EtapaF' in filt.columns:
                gg = filt.groupby(['EtapaF','Decision']).size().reset_index(name='n')
                gg['pct'] = gg.groupby('EtapaF')['n'].transform(lambda x: x/x.sum())
                fig2 = px.bar(gg, x='EtapaF', y='pct', color='Decision', barmode='stack', text='n', title='% APTO por Etapa')
                fig2.update_layout(yaxis_tickformat='.0%')
                st.plotly_chart(fig2, use_container_width=True)
        with colB:
            if 'Lote' in filt.columns:
                gg = filt.groupby(['Lote','Decision']).size().reset_index(name='n')
                gg['pct'] = gg.groupby('Lote')['n'].transform(lambda x: x/x.sum())
                fig3 = px.bar(gg, x='Lote', y='pct', color='Decision', barmode='stack', text='n', title='% APTO por Lote')
                fig3.update_layout(yaxis_tickformat='.0%')
                st.plotly_chart(fig3, use_container_width=True)

        st.subheader("Tabla de resultados")
        st.dataframe(filt, use_container_width=True)

        # Descargar resultados
        from io import BytesIO
        out = BytesIO()
        with pd.ExcelWriter(out, engine='xlsxwriter') as w:
            filt.to_excel(w, sheet_name='Resultados', index=False)
            if len(models)>0:
                # Convert models dict to a dataframe
                md = pd.DataFrame(models).T.reset_index().rename(columns={'index':'EtapaF'})
                md.to_excel(w, sheet_name='Modelos_por_etapa', index=False)
        st.download_button("⬇️ Descargar resultados (Excel)", data=out.getvalue(), file_name="resultados_induccion.xlsx")

    except Exception as e:
        st.error(f"Ocurrió un error leyendo el archivo: {e}")
else:
    st.info("Cargá tu Excel (usa el template que te compartí).")
