from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP

VERSION = "1.3.5B"

def _to_decimal(val):
    if isinstance(val, Decimal):
        return val
    return Decimal(str(val))

def round_price(price, tick_size):
    p = _to_decimal(price)
    ts = _to_decimal(tick_size)
    
    if ts <= 0:
        raise ValueError("Tick size must be greater than zero.")
    if p < 0:
        raise ValueError("Price cannot be negative.")
        
    quantized = (p / ts).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * ts
    return quantized

def validate_trade(side, entry, stop, target):
    s = str(side).upper()
    if s not in ("LONG", "SHORT"):
        raise ValueError(f"Invalid direction: {side}. Must be 'LONG' or 'SHORT'.")
        
    e = _to_decimal(entry)
    sl = _to_decimal(stop)
    tp = _to_decimal(target)
    
    if e <= 0 or sl <= 0 or tp <= 0:
        raise ValueError("Entry, stop loss, and take profit prices must be greater than zero.")
        
    if s == "LONG":
        if not (sl < e < tp):
            raise ValueError("For LONG trades, requirements must satisfy: Stop < Entry < Target.")
    else:
        if not (tp < e < sl):
            raise ValueError("For SHORT trades, requirements must satisfy: Target < Entry < Stop.")
            
    return True

def calculate_risk(entry, stop, quantity):
    e = _to_decimal(entry)
    sl = _to_decimal(stop)
    q = _to_decimal(quantity)
    
    if e < 0 or sl < 0 or q < 0:
        raise ValueError("Values cannot be negative.")
        
    return abs(e - sl) * q

def normalize_trade(side, entry, stop, target, tick_size):
    s = str(side).upper()
    validate_trade(s, entry, stop, target)
    
    ts = _to_decimal(tick_size)
    if ts <= 0:
        raise ValueError("Tick size must be greater than zero.")
        
    e = round_price(entry, ts)
    sl = round_price(stop, ts)
    tp = round_price(target, ts)
    
    if s == "LONG":
        if sl >= e:
            sl = e - ts
        if tp <= e:
            tp = e + ts
    else:
        if sl <= e:
            sl = e + ts
        if tp >= e:
            tp = e - ts
            
    validate_trade(s, e, sl, tp)
    
    return {
        "entry": e,
        "stop": sl,
        "target": tp
    }

def calculate_contracts(
    entry,
    stop,
    capital,
    risk_fraction,
    contract_size,
    lot_size,
    min_size,
    leverage
):
    e = _to_decimal(entry)
    sl = _to_decimal(stop)
    cap = _to_decimal(capital)
    rf = _to_decimal(risk_fraction)
    cs = _to_decimal(contract_size)
    lot = _to_decimal(lot_size)
    min_s = _to_decimal(min_size)
    lev = _to_decimal(leverage)

    if e <= 0 or sl <= 0:
        raise ValueError("Entry and stop prices must be greater than zero.")
    if cap <= 0:
        raise ValueError("Capital must be greater than zero.")
    if not (Decimal('0') < rf <= Decimal('1')):
        raise ValueError("Risk fraction must be between 0 and 1.")
    if cs <= 0 or lot <= 0 or min_s < 0:
        raise ValueError("Contract specifications must be valid.")
    if lev <= 0:
        raise ValueError("Leverage must be greater than zero.")

    risk_per_unit = abs(e - sl)
    if risk_per_unit == 0:
        raise ValueError("Risk per unit cannot be zero.")

    max_risk_usdt = cap * rf
    risk_per_contract = risk_per_unit * cs

    if risk_per_contract == 0:
        raise ValueError("Risk per contract cannot be zero.")

    raw_contracts = max_risk_usdt / risk_per_contract

    if raw_contracts < min_s:
        raise ValueError("Calculated contracts below minimum order size.")

    contracts = (raw_contracts / lot).quantize(Decimal('1'), rounding=ROUND_DOWN) * lot

    if contracts < min_s:
        raise ValueError("Contracts after lot rounding fall below minimum order size.")

    risk_usdt = calculate_risk(e, sl, contracts * cs)
    if risk_usdt > max_risk_usdt:
        raise ValueError("Position exceeds risk budget.")

    notional_value = contracts * cs * e
    initial_margin = notional_value / lev

    if initial_margin > cap:
        allowed_margin_fraction = Decimal('0.999999')
        if initial_margin > cap * allowed_margin_fraction:
            max_contracts_by_margin = (cap * lev) / (cs * e)
            contracts = (max_contracts_by_margin / lot).quantize(Decimal('1'), rounding=ROUND_DOWN) * lot
            if contracts < min_s:
                raise ValueError("Position exceeds available initial margin.")
            risk_usdt = calculate_risk(e, sl, contracts * cs)
            if risk_usdt > max_risk_usdt:
                raise ValueError("Position exceeds risk budget.")
            notional_value = contracts * cs * e
            initial_margin = notional_value / lev
            if initial_margin > cap:
                raise ValueError("Position exceeds available initial margin.")
        else:
            raise ValueError("Position exceeds available initial margin.")

    return {
        "contracts": contracts,
        "risk_usdt": risk_usdt,
        "initial_margin": initial_margin
    }