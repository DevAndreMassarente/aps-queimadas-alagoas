# Queimadas Alagoas - APS 3S

Painel interativo em Streamlit para análise comparativa de queimadas em Alagoas (2023 vs 2024), com gráficos, mapas e ordenação por critérios.

## Funcionalidades
- Upload de dois CSVs (2023 e 2024) com detecção de encoding e separador.
- Normalização de colunas e limpeza básica de dados.
- Ordenação por QuickSort ou MergeSort com métricas de comparações e trocas.
- Visualizações: distribuição, top municípios, série mensal.
- Mapas de marcadores e calor com Folium.

## Tecnologias
- Python + Streamlit + Pandas + Plotly + Folium

## Como rodar
1) Instale as dependências:
```bash
pip install -r requirements.txt
```

2) Inicie o app:
```bash
streamlit run app.py
```

3) Faça upload dos CSVs de 2023 e 2024 na barra lateral.

## Formato esperado dos CSVs (exemplos)
- `data`
- `lat` / `latitude`
- `lon` / `longitude`
- `municipio`
- `bioma`
- `precipitacao`

O app tenta normalizar nomes de colunas e tipos automaticamente.

## Observações
- Não publique bases de dados com restrições de uso ou dados sensíveis.
- Arquivos de apresentação e relatório ficam fora do repo público por padrão.
