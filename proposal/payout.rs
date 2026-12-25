//! Reference arithmetic for the payout rule in BIT-draft.md, in rao, with no dependencies. Loans and uneven pool weights are in radar/payout_rules.py.
//! `rustc --edition 2024 --test -O payout.rs && ./payout` runs its tests.
#![allow(dead_code)]

/// How long alpha is held before it stops being recent: 14 days of 12-second blocks.
pub const SPAN: u32 = 14 * 7_200;

/// What one stake row keeps, so that alpha bought lately can be told from alpha held longer.
/// A row without one holds nothing recent, so a row that never buys never stores anything.
/// On the chain `long` and `next` have the type of the row's own shares.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Recent {
    /// The block this span began.
    pub since: u32,
    /// What counts as held for long now.
    pub long: u64,
    /// What will, once the span is over.
    pub next: u64,
}

impl Recent {
    /// The record as it stands at block `now`, for a row that has held `held` since it was last touched.
    pub fn at(kept: Option<Self>, now: u32, held: u64) -> Option<Self> {
        let k = kept?;
        let passed = now.saturating_sub(k.since) / SPAN;
        match passed {
            0 => Some(k),
            1 if k.next < held => Some(Self { since: k.since.saturating_add(SPAN), long: k.next, next: held }),
            _ => None,
        }
    }
    /// Call when the row goes from `before` to `after`.
    pub fn touch(kept: Option<Self>, now: u32, before: u64, after: u64) -> Option<Self> {
        let k = Self::at(kept, now, before).unwrap_or(Self { since: now, long: before, next: before.max(after) });
        (k.long < after).then(|| Self { next: k.next.min(after), ..k })
    }
    /// Call when a row of `had` sends `sent` to another row of the same subnet, which holds `held` and gets `got`. Its age goes with it, newest first.
    /// Returns both records. `sent` and `got` differ only if the rows count their shares in different units.
    pub fn sent(from: Option<Self>, to: Option<Self>, now: u32, (had, sent): (u64, u64), (held, got): (u64, u64)) -> (Option<Self>, Option<Self>) {
        let left = had.saturating_sub(sent);
        let giver = Self::at(from, now, had).unwrap_or(Self { since: now, long: had, next: had });
        let part = |x: u64| mul_div(x.saturating_sub(left), got, sent as u128);
        let (long, mut next) = (part(giver.long), part(giver.next));
        let taker = Self::at(to, now, held).unwrap_or(Self { since: giver.since, long: held, next: held });
        if giver.since > taker.since {
            next = long; // held since the giver's span began, which is later than the taker's
        }
        let taker = Self { since: taker.since, long: taker.long.saturating_add(long), next: taker.next.saturating_add(next) };
        (Self::touch(from, now, had, left), (taker.long < held.saturating_add(got)).then_some(taker))
    }
    /// How much of a row that holds `held` was bought lately.
    pub fn amount(kept: Option<Self>, now: u32, held: u64) -> u64 {
        Self::at(kept, now, held).map_or(0, |k| held.saturating_sub(k.long))
    }
}

/// `a * b / c`, rounded down. Zero if `c` is zero. Below, that means nobody holds any, and the result always fits.
pub fn mul_div(a: u64, b: u64, c: u128) -> u64 {
    (a as u128 * b as u128).checked_div(c).and_then(|x| u64::try_from(x).ok()).unwrap_or(0)
}

/// TAO that selling `recent` into a pool of equal weights brings, rounded down. On the chain this is the swap pallet's own simulation.
pub fn sale(tao: u64, alpha: u64, recent: u64) -> u64 {
    mul_div(tao, recent, alpha as u128 + recent as u128)
}

/// The part of `pot` for alpha bought lately. The rest is for alpha held longer.
/// `back` is what selling all `recent` alpha into the pool would bring, after the shared funds' alpha was sold.
pub fn recent_part(pot: u64, all: u128, recent: u64, back: u64) -> u64 {
    mul_div(pot, recent, all).min(back)
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Dice(u64);
    impl Dice {
        fn roll(&mut self, top: u64) -> u64 {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            self.0 % top.max(1)
        }
        fn size(&mut self) -> u64 {
            let bits = 10 + self.roll(42);
            1 + self.roll(1 << bits)
        }
    }

    /// What everybody but the trader is paid, and the trader, when the trader holds `kept` older and `recent` new alpha.
    fn removal(tao: u64, alpha: u64, funds: u64, others: u64, kept: u64, recent: u64) -> (u64, u64, u64) {
        let sold = sale(tao, alpha, funds);
        let (tao, alpha) = (tao - sold, alpha + funds);
        let all = others as u128 + kept as u128 + recent as u128;
        let late = recent_part(tao, all, recent, sale(tao, alpha, recent));
        let older = others as u128 + kept as u128;
        let mine = mul_div(tao - late, kept, older);
        (mul_div(tao - late, others, older), late + mine, sold)
    }

    #[test]
    fn late_buying_never_pays() {
        let mut d = Dice(0x9e37_79b9_7f4a_7c15);
        let mut tried = 0;
        for _ in 0..400_000 {
            let some = |d: &mut Dice| if d.roll(3) == 0 { 0 } else { d.size() };
            let (tao, alpha, funds, others, kept) = (d.size(), d.size(), some(&mut d), some(&mut d), some(&mut d));
            let buy = 1 + d.roll(alpha);
            if buy >= alpha {
                continue;
            }
            // The buyer pays the pool's price, rounded up.
            let cost = (tao as u128 * buy as u128).div_ceil((alpha - buy) as u128);
            let Some(after) = u64::try_from(tao as u128 + cost).ok().filter(|x| *x < 1 << 62) else { continue };
            tried += 1;
            let still = removal(tao, alpha, funds, others, kept, 0);
            let late = removal(after, alpha - buy, funds, others, kept, buy);
            // Not even by one rao, whether or not the buyer owns the shared funds.
            assert!(late.1 as u128 <= still.1 as u128 + cost, "{tao} {alpha} {funds} {others} {kept} {buy}");
            assert!(late.1 as u128 + late.2 as u128 <= still.1 as u128 + still.2 as u128 + cost, "{tao} {alpha} {funds} {others} {kept} {buy}");
            assert!(late.0 >= still.0 && late.2 >= still.2, "{tao} {alpha} {funds} {others} {kept} {buy}");
            assert!(late.0 as u128 + late.1 as u128 + late.2 as u128 <= after as u128);
        }
        assert!(tried > 100_000);
    }

    #[test]
    fn the_record_agrees_with_the_whole_history() {
        let mut d = Dice(7);
        for _ in 0..20_000 {
            let (mut held, mut kept, mut now) = (d.roll(100), None, 10 * SPAN);
            let mut story = vec![(0u32, held)];
            for _ in 0..d.roll(12) {
                now += [0, 1, d.roll(SPAN as u64) as u32, SPAN - 1, SPAN, SPAN + 1, 2 * SPAN][d.roll(7) as usize];
                let next = d.roll(100);
                kept = Recent::touch(kept, now, held, next);
                held = next;
                story.push((now, held));
            }
            for wait in [0, 1, SPAN / 2, SPAN - 1, SPAN, 2 * SPAN - 1, 2 * SPAN] {
                let long = held - Recent::amount(kept, now + wait, held);
                let least = |back: u32| {
                    let from = now + wait - back;
                    let start = story.iter().rev().find(|x| x.0 <= from).unwrap().1;
                    story.iter().filter(|x| x.0 > from).map(|x| x.1).fold(start, u64::min)
                };
                // Nothing held for less than one span counts, and everything held for two does.
                assert!(long <= least(SPAN) && long >= least(2 * SPAN));
            }
        }
        // Stake that moves keeps its age: together the two rows count exactly what they did, and a gift never makes the taker's own stake count later.
        for _ in 0..50_000 {
            let now = 10 * SPAN;
            let row = |d: &mut Dice| {
                let (mut at, mut held, mut kept) = (7 * SPAN, 0, None);
                for _ in 0..d.roll(6) {
                    let next = d.roll(100);
                    kept = Recent::touch(kept, at, held, next);
                    (at, held) = (at + d.roll(SPAN as u64 / 2) as u32, next);
                }
                (held, kept)
            };
            let ((had, from), (held, to)) = (row(&mut d), row(&mut d));
            let sent = 1 + d.roll(had);
            if sent > had {
                continue;
            }
            let (a, b) = Recent::sent(from, to, now, (had, sent), (held, sent));
            assert_eq!(Recent::amount(from, now, had) + Recent::amount(to, now, held), Recent::amount(a, now, had - sent) + Recent::amount(b, now, held + sent));
            for at in [now, now + SPAN / 2, now + SPAN, now + 3 * SPAN / 2, now + 2 * SPAN] {
                assert!(held + sent - Recent::amount(b, at, held + sent) >= held - Recent::amount(to, at, held));
            }
        }
        let one = Recent::touch(None, 500, 3, 10);
        assert_eq!((Recent::amount(one, 500 + SPAN - 1, 10), Recent::amount(one, 500 + SPAN, 10)), (7, 0));
        assert_eq!(Recent::touch(None, 500, 10, 3), None);
    }
}
