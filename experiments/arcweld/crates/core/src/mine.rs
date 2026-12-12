use crate::{HEIGHT, State, WIDTH};
use serde::Serialize;
use std::collections::VecDeque;

pub const MINE_STEP: usize = 8;
const RAIL_TIME: u16 = 12 * 60;
const WIRE_TIME: u16 = 4 * 60;
const LEAD: usize = 12;

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Serialize)]
#[serde(tag = "kind")]
pub enum Mine {
    #[default]
    Idle,
    Countdown {
        ticks: u16,
        #[serde(skip)]
        budget: u16,
    },
    Hunting {
        cell: usize,
        from: usize,
        delay: usize,
    },
}

impl Mine {
    pub fn cell(self) -> Option<usize> {
        match self {
            Self::Hunting { cell, .. } => Some(cell),
            Self::Idle | Self::Countdown { .. } => None,
        }
    }

    // Reeling in a cut restores the remaining rail time, never a fresh budget.
    pub(crate) fn on_move(self, on_rail: bool) -> Self {
        let (ticks, budget) = match self {
            Self::Idle => (RAIL_TIME, RAIL_TIME),
            Self::Countdown { ticks, budget } => (ticks, budget),
            Self::Hunting { .. } => return self,
        };
        Self::Countdown {
            ticks: if on_rail {
                budget
            } else {
                ticks.min(WIRE_TIME)
            },
            budget,
        }
    }

    pub(crate) fn advance(self, s: &State) -> Self {
        match self {
            Self::Idle => self,
            Self::Countdown { ticks: 1, .. } => {
                let cell = if s.trail.is_empty() {
                    rail_route(s, None)
                } else {
                    s.anchor
                };
                Self::Hunting {
                    cell,
                    from: cell,
                    delay: MINE_STEP - 1,
                }
            }
            Self::Countdown { ticks, budget } => Self::Countdown {
                ticks: ticks - 1,
                budget: budget - 1,
            },
            Self::Hunting { cell, delay: 0, .. } => {
                // Never jump across a fold in the wire, even if the two legs touch.
                let next = if cell == s.anchor {
                    s.trail.first().copied().unwrap_or(s.anchor)
                } else if let Some(i) = s.trail.iter().position(|&i| i == cell) {
                    s.trail.get(i + 1).copied().unwrap_or(cell)
                } else {
                    rail_route(s, Some(cell))
                };
                Self::Hunting {
                    cell: next,
                    from: cell,
                    delay: MINE_STEP - 1,
                }
            }
            Self::Hunting { cell, from, delay } => Self::Hunting {
                cell,
                from,
                delay: delay - 1,
            },
        }
    }
}

// Search backwards from the anchor. Return the next hop for a pursuer, or
// a spawn point LEAD steps away on the same connected rail. The local queue
// visits each cell once at most, including on short or branching rails.
fn rail_route(s: &State, pursuer: Option<usize>) -> usize {
    let mut seen = [false; WIDTH * HEIGHT];
    seen[s.anchor] = true;
    let mut queue = VecDeque::from([(s.anchor, 0)]);
    let mut farthest = s.anchor;
    while let Some((i, distance)) = queue.pop_front() {
        if pursuer.is_none() && distance == LEAD {
            return i;
        }
        farthest = i;
        let adjacent = [
            i.checked_sub(WIDTH),
            (i < WIDTH * (HEIGHT - 1)).then_some(i + WIDTH),
            (!i.is_multiple_of(WIDTH)).then(|| i - 1),
            (i % WIDTH < WIDTH - 1).then_some(i + 1),
        ];
        for j in adjacent.into_iter().flatten() {
            if Some(j) == pursuer {
                return i;
            }
            if !seen[j] && s.rails[j] == 1 {
                seen[j] = true;
                queue.push_back((j, distance + 1));
            }
        }
    }
    pursuer.unwrap_or(farthest)
}
