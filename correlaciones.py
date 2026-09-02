import MetaTrader5 as mt5
import pandas as pd
import numpy as np

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

# Descargar H1 de los ultimos 5 dias
simbolos = ['XAUUSD', 'NAS100', 'GER40', 'USDJPY', 'EURUSD', 'SpotBrent', 'DXY.cfd']
datos = {}

for sim in simbolos:
    try:
        mt5.symbol_select(sim, True)
        rates = mt5.copy_rates_from_pos(sim, mt5.TIMEFRAME_H1, 0, 120)
        if rates is not None and len(rates) > 50:
            df = pd.DataFrame(rates)
            datos[sim] = df['close'].pct_change().dropna()
    except:
        pass

# Calcular correlaciones
df_corr = pd.DataFrame(datos).dropna()
corr = df_corr.corr().round(2)

print('CORRELACIONES (ultimas 120h):')
print('=' * 50)
for sim1 in corr.columns:
    for sim2 in corr.columns:
        if sim1 < sim2:
            val = corr.loc[sim1, sim2]
            if abs(val) > 0.5:
                tipo = 'POSITIVA fuerte' if val > 0.7 else 'NEGATIVA fuerte' if val < -0.7 else 'POSITIVA moderada' if val > 0 else 'NEGATIVA moderada'
                print(sim1 + ' / ' + sim2 + ': ' + str(val) + ' — ' + tipo)

mt5.shutdown()
