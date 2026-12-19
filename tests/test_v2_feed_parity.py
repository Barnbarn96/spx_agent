"""v2 feed: the SPY->SPX ratio is recalibrated during the session from 0DTE
SPX option prices (put-call parity: call - put + strike = SPX), because the
close-to-close ratio was found 4-6 points off live on 2026-12-07."""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

import config
from feed import MoomooFeed, _in_parity_window, parity_spx

ET = ZoneInfo("America/New_York")
DAY = _dt.date(2026, 12, 7)
SPX_PREV = 7297.07
SPY_PREV = 728.08


def at(hhmm: str, day: _dt.date = DAY) -> _dt.datetime:
    h, m = map(int, hhmm.split(":"))
    return _dt.datetime(day.year, day.month, day.day, h, m, tzinfo=ET)


def row(price, hhmm="10:00", prev_close=SPY_PREV, day=DAY):
    return {"last_price": price, "data_date": day.isoformat(), "data_time": f"{hhmm}:00", "prev_close_price": prev_close}


def feed_at(hhmm: str, day: _dt.date = DAY) -> MoomooFeed:
    feed = MoomooFeed(initial_ratio=10.0)
    feed._clock = lambda: at(hhmm, day)
    feed.calibrate_from_prev_close(SPX_PREV)
    feed._to_tick(row(723.0, hhmm, day=day))
    assert feed.ratio == pytest.approx(SPX_PREV / SPY_PREV)
    return feed


# -- parity_spx ---------------------------------------------------------------------------


def q(strike, call_bid, call_ask, put_bid, put_ask):
    return [(strike, "CALL", call_bid, call_ask), (strike, "PUT", put_bid, put_ask)]


def test_parity_spx_is_the_median_over_strikes():
    rows = q(7240, 27.8, 28.1, 22.2, 22.5) + q(7245, 24.0, 24.3, 25.5, 25.7) + q(7250, 21.6, 21.9, 27.0, 27.3)
    spx, n = parity_spx(rows)
    # implied: 7245.60, 7243.55, 7244.60 -> median 7244.60
    assert n == 3
    assert spx == pytest.approx(7244.60)


def test_parity_spx_skips_bad_quotes_and_needs_enough_strikes():
    good = q(7240, 27.8, 28.1, 22.2, 22.5) + q(7245, 24.0, 24.3, 25.5, 25.7) + q(7250, 21.6, 21.9, 27.0, 27.3)
    zero_bid = q(7255, 0.0, 19.5, 29.7, 30.0)
    wide = q(7260, 15.0, 21.0, 33.6, 34.0)  # 6-point spread on the call
    one_sided = [(7265, "CALL", 15.3, 15.4)]
    spx, n = parity_spx(good + zero_bid + wide + one_sided)
    assert n == 3
    assert spx == pytest.approx(7244.60)

    assert parity_spx(good[:4], min_strikes=3) is None  # only 2 strikes
    assert parity_spx([]) is None


# -- the session window -------------------------------------------------------------------


def test_parity_window_is_0935_to_1600_on_weekdays():
    assert not _in_parity_window(at("09:32"))
    assert _in_parity_window(at("09:35"))
    assert _in_parity_window(at("15:59"))
    assert not _in_parity_window(at("16:00"))
    assert not _in_parity_window(at("11:00", _dt.date(2026, 12, 5)))  # Saturday


# -- calibrate_from_parity ----------------------------------------------------------------


def test_parity_sets_the_ratio_and_the_estimate_follows():
    feed = feed_at("09:44")
    assert feed.calibrate_from_parity(7244.6, 723.35, 7) is None
    assert feed.ratio == pytest.approx(7244.6 / 723.35)
    assert "0DTE" in feed.ratio_source
    assert feed._to_tick(row(723.35, "09:44")).price == pytest.approx(7244.6)


def test_a_replan_does_not_undo_a_parity_calibration_the_same_day():
    feed = feed_at("09:44")
    feed.calibrate_from_parity(7244.6, 723.35, 7)
    parity_ratio = feed.ratio
    feed.calibrate_from_prev_close(7300.0)  # a replan with another previous close
    assert feed.ratio == parity_ratio
    feed._to_tick(row(723.5, "09:50", prev_close=729.0))  # a new SPY previous close too
    assert feed.ratio == parity_ratio


def test_prev_close_calibration_is_back_in_charge_the_next_day():
    feed = feed_at("15:00")
    feed.calibrate_from_parity(7244.6, 723.35, 7)
    nxt = _dt.date(2026, 12, 8)
    feed._clock = lambda: at("09:00", nxt)
    feed.calibrate_from_prev_close(7244.0)
    feed._to_tick(row(722.0, "09:00", prev_close=724.0, day=nxt))
    assert feed.ratio == pytest.approx(7244.0 / 724.0)
    assert "prev closes" in feed.ratio_source


def test_a_jump_bigger_than_the_limit_is_rejected():
    feed = feed_at("10:00")
    before = feed.ratio
    spy = 723.0
    reason = feed.calibrate_from_parity(spy * before - (config.PARITY_MAX_JUMP_PTS + 5), spy, 7)
    assert reason is not None and "rejected" in reason
    assert feed.ratio == before
    # a rejected reading doesn't count as calibrated: a replan still recalibrates
    feed.calibrate_from_prev_close(7300.0)
    assert feed.ratio == pytest.approx(7300.0 / SPY_PREV)


def test_a_change_inside_the_dead_band_keeps_the_ratio():
    feed = feed_at("10:00")
    feed.calibrate_from_parity(7244.6, 723.35, 7)
    before = feed.ratio
    small = 723.35 * before + config.PARITY_DEADBAND_PTS / 2
    feed.calibrate_from_parity(small, 723.35, 7)
    assert feed.ratio == before
    big = 723.35 * before + config.PARITY_DEADBAND_PTS * 2
    feed.calibrate_from_parity(big, 723.35, 7)
    assert feed.ratio == pytest.approx(big / 723.35)


# -- parity_once against a fake Moomoo quote API -------------------------------------------


class FakeQuotes:
    """Mimics moomoo's get_option_chain / get_market_snapshot (ret 0 = OK)."""

    def __init__(self, spy_bid=723.30, spy_ask=723.40):
        self.chain_calls = 0
        self.spy = (spy_bid, spy_ask)
        strikes = range(7200, 7300, 5)
        rows = []
        for k in strikes:
            for typ in ("CALL", "PUT"):
                rows.append({"code": f"US.SPXW261207{typ[0]}{k}000", "option_type": typ, "strike_price": float(k),
                             "option_settlement_mode": "PM"})
        # an AM-settled monthly with silly prices must be ignored
        rows.append({"code": "US.SPX261207C7245000", "option_type": "CALL", "strike_price": 7245.0,
                     "option_settlement_mode": "AM"})
        self.chain = pd.DataFrame(rows)
        self.true_spx = 7244.6

    def get_option_chain(self, owner, start=None, end=None):
        self.chain_calls += 1
        assert owner == config.MOOMOO_SPX_OPTION_OWNER and start == end == DAY.isoformat()
        return 0, self.chain

    def get_market_snapshot(self, codes):
        out = []
        for code in codes:
            if code == config.MOOMOO_SPY_CODE:
                out.append({"code": code, "bid_price": self.spy[0], "ask_price": self.spy[1], "last_price": self.spy[1]})
                continue
            r = self.chain[self.chain.code == code].iloc[0]
            if r.option_settlement_mode == "AM":
                out.append({"code": code, "bid_price": 999.0, "ask_price": 999.5, "last_price": 999.0})
                continue
            k = r.strike_price
            # intrinsic-ish fair values consistent with parity at true_spx
            time_value = 20.0
            call = max(self.true_spx - k, 0) + time_value
            put = call - (self.true_spx - k)
            mid = call if r.option_type == "CALL" else put
            out.append({"code": code, "bid_price": mid - 0.1, "ask_price": mid + 0.1, "last_price": mid})
        return 0, pd.DataFrame(out)


def test_parity_once_reads_pm_strikes_near_the_estimate_and_the_spy_mid():
    feed = feed_at("09:44")
    api = FakeQuotes()
    spx, spy, n = feed.parity_once(api, at("09:44"))
    assert spx == pytest.approx(7244.6)
    assert spy == pytest.approx(723.35)
    assert n >= config.PARITY_MIN_STRIKES
    feed.parity_once(api, at("09:46"))
    assert api.chain_calls == 1  # the chain is fetched once per day


def test_parity_once_returns_none_when_quotes_fail():
    feed = feed_at("09:44")

    class Broken(FakeQuotes):
        def get_market_snapshot(self, codes):
            return -1, "rate limited"

    assert feed.parity_once(Broken(), at("09:44")) is None
