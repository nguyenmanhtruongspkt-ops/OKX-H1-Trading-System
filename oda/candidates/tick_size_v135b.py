from decimal import Decimal, ROUND_HALF_UP

VERSION = "1.3.5B"

def _to_decimal(val):
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val))
    except Exception as e:
        raise ValueError(f"Invalid numeric input: {val}") from e

def round_price(price, tick_size):
    p = _to_decimal(price)
    t = _to_decimal(tick_size)
    
    if t <= 0:
        raise ValueError("Tick size must be greater than zero.")
        
    quantized = (p / t).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * t
    return quantized

def validate_trade(side, entry, stop, target):
    if side not in ("LONG", "SHORT"):
        raise ValueError(f"Invalid side: {side}. Must be 'LONG' or 'SHORT'.")
        
    e = _to_decimal(entry)
    s = _to_decimal(stop)
    tp = _to_decimal(target)
    
    if side == "LONG":
        if not (s < e < tp):
            raise ValueError("For LONG trades, stop loss must be less than entry, and entry must be less than take profit.")
    else: # SHORT
        if not (tp < e < s):
            raise ValueError("For SHORT trades, take profit must be less than entry, and entry must be less than stop loss.")
            
    return True

def calculate_risk(entry, stop, quantity):
    e = _to_decimal(entry)
    s = _to_decimal(stop)
    q = _to_decimal(quantity)
    
    if q < 0:
        raise ValueError("Quantity cannot be negative.")
        
    risk_per_unit = abs(e - s)
    total_risk = risk_per_unit * q
    return total_risk