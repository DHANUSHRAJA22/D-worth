def _resolve_crypto_price(
    db: Session,
    settings: Settings,
    *,
    symbol: str,
    asset_class: str,
    purchase_date: date,
) -> ResolvedPrice:
    """Resolve crypto unit price from CoinGecko for a purchase date."""
    adapter = market_registry.get_market_provider(COINGECKO_PROVIDER, settings)

    # Try to get price on the exact purchase date (historical snapshot)
    history = adapter.fetch_history_price(symbol, purchase_date, vs_currencies=["inr", "usd"])
    if history.price_inr is not None:
        price_date = history.date
        price_kind = "eod"
        source = COINGECKO_PROVIDER
        freshness = "eod"
        unit_price_source = "provider_eod"
        unit_price = history.price_inr
        note = None
        if price_date < purchase_date:
            note = f"No crypto snapshot on {purchase_date.isoformat()} (weekend/holiday); using snapshot of {price_date.isoformat()}."
    else:
        # Fallback to current price if historical not available
        try:
            prices = adapter.fetch_simple_price([symbol], vs_currencies=["inr", "usd"])
            if symbol in prices and "inr" in prices[symbol]:
                unit_price = prices[symbol]["inr"]
                price_date = date.today()
                price_kind = "last"
                source = COINGECKO_PROVIDER
                freshness = "live"
                unit_price_source = "provider_quote"
                note = f"Current price used; no historical snapshot for {purchase_date.isoformat()}."
            else:
                raise AppError(422, "price_unavailable", f"No price available for {symbol} on or before {purchase_date.isoformat()}")
        except ProviderError as exc:
            raise _provider_unavailable(f"CoinGecko price unavailable: {safe_error_summary(exc)}") from exc

    # Get coin name for the response
    try:
        coins = adapter.search_coins(symbol, limit=10)
        coin_name = next((c.name for c in coins if c.symbol.upper() == symbol.upper() or c.id.upper() == symbol.upper()), symbol)
    except ProviderError:
        coin_name = symbol

    return ResolvedPrice(
        provider_code=COINGECKO_PROVIDER,
        exchange="COINGECKO",
        symbol=symbol,
        asset_class=asset_class,
        currency="INR",
        name=coin_name,
        isin=None,
        unit_price=validate_numeric(unit_price, "price", field="unit_price"),
        price_date=price_date,
        price_kind=price_kind,
        source=source,
        freshness=freshness,
        unit_price_source=unit_price_source,
        note=note,
    )
