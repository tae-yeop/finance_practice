"""
Utility functions for backtesting
"""


def apply_slip_fee(price: float, slip_bps: float, fees_bps: float, side: str) -> float:
    """
    Apply slippage and fees to a price
    
    Args:
        price: Original price
        slip_bps: Slippage in basis points
        fees_bps: Fees in basis points
        side: 'buy' or 'sell'
        
    Returns:
        Adjusted price after slippage and fees
    """
    adj = 1.0 + (slip_bps + fees_bps) / 10000.0
    return price * adj if side == 'buy' else price / adj
