//! Reference arithmetic for the payout rule in BIT-draft.md, in rao, with no dependencies.
//! `rustc --edition 2024 --test -O payout.rs && ./payout` runs its tests.
#![allow(dead_code)]

/// What one stake row keeps, so that alpha bought lately can be told from alpha held longer.
/// It is written only when the row's shares change. A row without one has been still since before the upgrade: all of it is held longer.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Lows {
    pub week: u32,
    /// Least held during `week`, counting what was held when it began.
    pub this: u64,
    /// The same for the week before.
    pub last: u64,
}

impl Lows {
    /// The record as it stands in `week`, for a row that held `held` until now.
    pub fn at(kept: Option<Self>, week: u32, held: u64) -> Self {
        match kept {
            Some(k) if k.week >= week => k,
            Some(k) if k.week.saturating_add(1) == week => Self { week, this: held, last: k.this },
            _ => Self { week, this: held, last: held },
        }
    }
    /// Call when the row goes from `before` to `after`.
    pub fn touch(kept: Option<Self>, week: u32, before: u64, after: u64) -> Self {
        let k = Self::at(kept, week, before);
        Self { this: k.this.min(after), ..k }
    }
    /// How much of a row that holds `held` was bought lately.
    pub fn recent(kept: Option<Self>, week: u32, held: u64) -> u64 {
        let k = Self::at(kept, week, held);
        held.saturating_sub(k.this.min(k.last))
    }
}

/// `a * b / c`, rounded down. Zero if `c` is zero or the result doesn't fit, which no amount below can cause.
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
            let (tao, alpha, funds, others, kept) = (d.size(), d.size(), if d.roll(2) == 0 { 0 } else { d.size() }, d.size(), if d.roll(2) == 0 { 0 } else { d.size() });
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
            // Two divisions on each side, each rounded down: a few rao, never more.
            assert!(late.1 as u128 <= still.1 as u128 + cost + 2, "{tao} {alpha} {funds} {others} {kept} {buy}");
            assert!(late.0 + 2 >= still.0 && late.2 + 1 >= still.2, "{tao} {alpha} {funds} {others} {kept} {buy}");
            assert!(late.0 as u128 + late.1 as u128 + late.2 as u128 <= after as u128);
        }
        assert!(tried > 100_000);
    }

    #[test]
    fn lows_agree_with_the_whole_history() {
        let mut d = Dice(7);
        for _ in 0..2_000 {
            let (mut held, mut kept) = (d.roll(100), None);
            let first = held;
            let mut story = vec![(0u32, held)];
            let mut day = 14;
            for _ in 0..d.roll(12) {
                day += d.roll(9) as u32;
                let next = d.roll(100);
                kept = Some(Lows::touch(kept, day / 7, held, next));
                held = next;
                story.push((day, held));
            }
            day += d.roll(20) as u32;
            let since = (day / 7 - 1) * 7;
            let start = story.iter().filter(|x| x.0 < since).last().map_or(first, |x| x.1);
            let least = story.iter().filter(|x| x.0 >= since).map(|x| x.1).fold(start, u64::min);
            assert_eq!(Lows::recent(kept, day / 7, held), held - least);
        }
    }
}
