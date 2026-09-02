import MetaTrader5 as mt5
import pandas as pd
import time
from datetime import datetime

mt5.initialize('C:/Program Files/Pepperstone MetaTrader 5/terminal64.exe')

print('Monitoreando NAS100 — esperando 2 velas SUBE consecutivas...')
print('Ctrl+C para detener\n')

while True:
    try:
        mt5.symbol_select('NAS100', True)
        rates = mt5.copy_rates_from_pos('NAS100', mt5.TIMEFRAME_M1, 0, 5)
        df = pd.DataFrame(rates)
        
        velas = []
        for _, r in df.iterrows():
            velas.append('SUBE' if r['close'] > r['open'] else 'BAJA')
        
        tick = mt5.symbol_info_tick('NAS100')
        precio = float(tick.bid)
        
        pos = mt5.positions_get(symbol='NAS100')
        pnl = sum(p.profit for p in pos) if pos else 0
        
        hora = datetime.now().strftime('%H:%M:%S')
        print(hora + ' | ' + str(precio) + ' | ' + ' → '.join(velas[-3:]) + ' | P&L: $' + str(round(pnl,2)), end='\r')
        
        # 2 velas consecutivas subiendo
        if velas[-1] == 'SUBE' and velas[-2] == 'SUBE':
            print('\n')
            print('=' * 50)
            print('🟢 SEÑAL: 2 velas SUBE consecutivas!')
            print('Precio: ' + str(precio))
            print('Considera agregar BUY ahora')
            print('=' * 50)
        
        time.sleep(30)
    
    except KeyboardInterrupt:
        print('\nDetenido')
        break

mt5.shutdown()
