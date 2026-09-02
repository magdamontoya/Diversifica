param([string]$sim = "nasdaq", [int]$min = 15)
$mapa = @{
    "nasdaq"="analisis_nas100.py"; "nas"="analisis_nas100.py"
    "oro"="analisis_oro.py"; "gold"="analisis_oro.py"
    "brent"="analisis_xbrusd.py"; "xbrusd"="analisis_xbrusd.py"
    "wti"="analisis_xtiusd.py"; "xtiusd"="analisis_xtiusd.py"
    "sp500"="analisis_sp500.py"; "sp"="analisis_sp500.py"
}
$k = $sim.ToLower()
python C:\diversifica\checklist.py $k
if ($mapa.ContainsKey($k)) { python "C:\diversifica\$($mapa[$k])" }
python C:\diversifica\confluencia.py (& python -c "
a={'nasdaq':'NAS100','nas':'NAS100','oro':'XAUUSD','gold':'XAUUSD','brent':'XBRUSD','xbrusd':'XBRUSD','wti':'XTIUSD','dow':'US30','dax':'GER40','sp':'SP500','plata':'XAGUSD'}
print(a.get('$k','$k'.upper()))
")
python C:\diversifica\flujo.py $k $min
