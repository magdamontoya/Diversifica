# Arranca el dashboard de Diversifica en http://localhost:8501
# Solo accesible desde el propio servidor (abrelo en el navegador dentro del escritorio remoto).
Set-Location C:\diversifica\dashboard
python -m streamlit run app.py `
    --server.address 127.0.0.1 `
    --server.port 8501 `
    --server.headless true `
    --browser.gatherUsageStats false
