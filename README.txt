BIOMASA PIÑA — DASHBOARD WEB (Streamlit)
=======================================

Cómo ejecutar
-------------
1) Instala Python 3.10+ y pip.
2) Crea un entorno:  python -m venv .venv
   - Windows:        .venv\Scripts\activate
   - macOS/Linux:    source .venv/bin/activate
3) Instala dependencias:  pip install -r requirements.txt
4) Ejecuta:  streamlit run app.py
5) Abre el enlace local que te muestra (http://localhost:8501).

Uso
---
- Cargá el Excel con hojas: Campo_Muestras, Indices_UAV y Umbrales (usa el template Protocolo_Biomasa_Pina_M3M_v2.xlsx).
- El sistema calibra por etapa (F-5...F+2), elige el mejor índice (por R^2) y predice peso de planta.
- Muestra % APTO vs NO APTO, por etapa y por lote, con filtros.
- Podés descargar la tabla resultante (con Pred_Peso_kg, Umbral_kg y Decisión).

Notas
-----
- Si no hay suficientes datos con PesoPlanta_kg en una etapa, esa etapa no se calibrará.
- Asegurate de que PlantaID y EtapaF sean consistentes entre hojas.
