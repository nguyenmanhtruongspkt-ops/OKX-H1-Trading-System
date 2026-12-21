Upload real exchange OHLCV files here, e.g. `BTC-USDT-SWAP_H1.csv` and optional `BTC-USDT-SWAP_5m.csv`.
Columns exactly: `ts,open,high,low,close,volume` where `ts` is UTC candle OPEN in milliseconds. Ascending, continuous H1/5m rows, confirmed candles only. Do not fabricate data. For S3, supply full previous UTC day of 5m bars for each H1 signal date. Avoid uploading private account records.
