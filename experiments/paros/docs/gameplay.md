# paros: gameplay notes

Design notes from the gameplay discussion with the owner (2026-12-20). Nothing here is built yet. The
README's Decisions section stays the record of what the game actually does; this file is where the
gameplay is going. Items marked **open** are waiting for the owner's answer.

## Goal

Emulate what is fun about having a holiday home on a Greek island, from the first arrival to being a
seasoned home owner: learning where to go, how to get help, how to save money, and who is helping you
and who is exploiting you. Also the pleasures: going out, eating and drinking at tavernas, getting to
know the staff, perhaps a romance.

Today the game is a setting without a loop (the town, parkour movement, a few locals with a
`Familiarity` level, places to discover): interesting to explore, not fun to play.

## Principles

- **Start easy, get tougher.** Forgiving at first so the player gets a grip on the loop. Difficulty
  comes from the world opening up (overlapping troubles, less honest offers, a fixed budget, reputation
  that can be lost), not from harsher numbers.
- **Depth before breadth.** The first version plays inside about 100 m of the home, so those places can
  be made deep: go inside, know the staff by name. The rest of the town is scenery until it opens up as
  progression.
- **People are the content, not tasks.** Few troubles, no punishing timers. The risk to avoid is a chore
  simulator.
- **The same need has a tourist way and a local way.** The difference is who you know.

## The two loops

**Troubles (the "must" loop).** Something is wrong at the house. You go out and ask around; who you know
decides who you can ask and what you are offered. You pick a helper and pay. Price, quality and speed
vary and are not visible up front.

**Going out (the "want" loop).** An evening out is a short scene: where you sit, what you order, who you
talk to. Looking at the fresh fish, complimenting the chef and chatting with the waiter are actions with
outcomes. Regulars get regular treatment (the off-menu dish, the carafe on the house, the honest bill).
What you overhear here feeds the troubles loop: this is where you learn who fixes pumps.

**The day.** Morning (errands), afternoon (siesta, DIY, later the beach), evening (out, or home). The day
ends on the roof terrace, and that evening is what gets scored.

## The first errand: drinking water

You arrive, the tap water is not for drinking and the fridge is empty. A newcomer walks to Market Point
and carries home a six-pack of plastic bottles. A local takes empty bottles 30 m to the filtered water
kiosk and fills them for cents. Nobody tells you the kiosk exists until you talk to someone.

Early house troubles (confirmed by the owner): a tripped fuse board, the hot-water boiler switch nobody
explained, a water cut. Stoves in Greece are electric: no gas bottles.

From the owner's own experience, a trouble that is about people more than plumbing: the water is shut
off without warning because a handyman is fixing something at a neighbour's. Another neighbour is
clearly unhappy about it but only explains in Greek, so you understand nothing. And you are treated
somewhat like an intruder. This is the starting point of the Greek skill and of Belonging: the same
scene replayed later, when you understand the words and they know your face, plays out differently.

## Helper or exploiter

- Each person has hidden traits: honesty, skill, price tier, reliability ("avrio"). The player only sees
  outcomes.
- Gossip is the information system. The neighbour, the café and the baker tell you about others; some
  are wrong or have their own interests.
- A notebook records what the player has learned about each person. That is the real progress.
- Traits are seeded per playthrough (seeded RNG in state), so who is the cowboy plumber changes.
- Mostly not villains: the same person charges a stranger a tourist price and a known face a fair one.
  Relationships change the price, they do not only reveal it.
- Discovering something bad (for example yesterday's fish relabelled) is a choice: stay quiet, tell the
  owner privately, or warn other guests. Each moves different relationships.

## Scoring

Three numbers that pull against each other:

- **Euros**: the budget for the stay.
- **House**: condition and comfort.
- **Belonging**: from *xenos* to "one of ours", shown as a title ladder (Tourist, Summer guest,
  Neighbour, Regular).

The headline score is the **terrace evening**, rated each day and summed over the stay: how the house
is, what is on the table, who dropped by, and who you share it with.

## Skills and specialisation

Skills grow by use, and they cannot all be maxed:

- **Greek**: more dialogue options, local prices.
- **Handiness**: fix small things yourself, once you have found the hardware store.
- **Connections**: referrals, favours, people who come to you.
- **Paperwork**: the electricity company, the tax number, permits.
- **Town knowledge**: shortcuts, opening hours and siesta. This is what gives the parkour a purpose.

## Romance

Not a morality meter; it runs on the same risk-and-information system as everything else.

- The character may start single. Flirting is a way to meet people and opens social circles.
- Later a steady relationship: the partner is the biggest multiplier on the terrace evening, and shares
  troubles and budget.
- Flirting while attached is allowed and tempting: a short-term glow, sometimes a favour. But it is a
  small town and everyone talks, so the gossip system now works against you.
- Consequences are social, never a game over: a cold week at home, a neighbour who goes quiet.
- The player character is chosen at the start (decided by the owner), with romance options open
  regardless of gender.

## Characters

The gameplay above depends on recognising people and caring about them, so the stick figures had to
go. Built 2026-12-20 (see `characters.md`): a character kit that makes realistic rigged people from
recipes (body, age, skin, hair, clothes). The five locals are modelled, and the player picks one of
four characters on the title card. Still to come for the gameplay: facial expressions, more distinct
faces, a sitting pose, and a wider wardrobe (aprons, sandals, sun hats).

## Changing objectives

| Stage | Objective | What gets harder |
|---|---|---|
| First week | Make the house livable | One trouble at a time, honest people, plenty of money |
| First summer | Get through the season | Overlapping troubles, a first dishonest offer, August prices |
| Second year | Improvements you choose (pergola, garden, solar heater) | A fixed budget, people who remember slights, a partner with wishes of their own |
| Later | Host guests, a winter visit, help a friend open a business | Paperwork, reputation that can be lost; newcomers now ask *you* |

## The neighbourhood

From the owner's memory (2026-12-20), to be improved later. The owner's marks
are kept as given: `+`, `++`, `+++` are how much the owner likes the place and `n` is neutral
(confirmed). Use them as how warm and rewarding a place can become, not as honesty.

Down the street from the home:

| Place | Mark | Role in the game |
|---|---|---|
| Trata, fish taverna (on the right) | + | The fish counter, the chef, learning what is fresh |
| Little Green Rocket (on the left) | ++ | The "regular" place: where being recognised pays off first |
| Water works, a small technical building (across the road from Little Green Rocket) | | Where a water cut comes from, and someone to know |
| Filtered water kiosk (30 m to the left of the water works) | | The first errand |
| Iria car rental | n | Closed door at first; later the gate to beaches and the island |
| The abandoned post office | | Late-game objective: help an acquaintance or friend start a business there |
| Elaia, restaurant (part of Pepes Souvlaki) | n | The nicer dinner against the cheap one, same owner |
| Pepes Souvlaki | + | The cheap dinner: a money lesson |
| Masoutis supermarket (extending the circle) | n | Further and cheaper: the weekly shop once you know better |
| The pharmacy (extending the circle) | ++ | First-line help for sunburn, stings and stomach; a pharmacist who knows you |

The other direction, past Trata:

| Place | Mark | Role in the game |
|---|---|---|
| A new place where Kali Orexi was | | The unknown: nobody can vouch for it yet |
| Aromas | | Newcomers passing through |
| A hotel | | A stream of newcomers; later they are the ones asking you |
| Aeoli | +++ | A larger taverna with fairly high capacity, family-run; see below |
| Market Point (on the corner before the beachfront) | ++ | Close and convenient: daily shopping and chat |

**Aeoli: a family, not just a place.** Three people run it: the father, the patriarch; the eldest
child, a daughter, who manages the kitchen; and a son who is taking over as the formal manager. The
father cannot let go, so there is a small tension between father and son. For the player this is a
place where it matters who you talk to: whose word counts on a table, a bill or a favour changes over
the years as the handover happens, and a regular gets to see it. Game names: Antonis (the father), Marina (the daughter), Ioannis (the son; John in English, Johannes in Norwegian).

**Real places, similar-but-different people** (decided by the owner). Businesses keep their real
names. The people in them are game characters modelled on the real ones, with names that are similar
but not the same, so there is familiarity without portraying anyone by name. A changed name alone does
not hide who a character is when the business is real, so two rules go with it: characters based on
real people are portrayed warmly, and the bad discoveries (a relabelled fish, an inflated bill) are
never pinned to a real business. Those sit with wholly invented characters or are seeded per
playthrough, with the new unnamed place as the natural home for uncertainty.

## Later

- **Beaches**: a "going to the beach" sub-game in the afternoon slot, once the map grows beyond the
  neighbourhood.
- **The post office**: needs connections, paperwork, money and a real friendship, so it uses every skill.

## First slice (built)

One day inside the circle, playable from start to terrace.

**Morning.** You wake in your own bed (`docs/home.md`) with €40 and no drinking water. Two ways to solve it:

- *The tourist way*: Giorgos at the mini-market sells a six-pack for €4.50.
- *The local way*: Kyria Katerina, the neighbour, tells you about the water machine on the sea road. Take the
  crate of empty bottles from your kitchen, fill them for €0.50, carry them back up. (Walking up to the machine teaches you
  the same thing; and if you come home with a six-pack, Katerina teases you and tells you anyway.)

**Evening.** Putting the water on the kitchen's worktop turns the day to evening (the light changes). What you
carry hangs from your hand on the way. At the new
taverna past Trata, Vangelis the waiter recommends the swordfish (€22). Kyra Rena, the cook, shows you the
counter if you ask her first: the red mullet came in this morning (€16), the swordfish is from the freezer.
A salad with house wine is €11. Thank the cook after dinner and she gives you the first piece of gossip:
who to call when something breaks (Nikos the electrician), which is the hook for day two. You may also
stay in.

**Night.** Home again (at the street door, or in the kitchen), you sit down on the terrace and the day is scored, one to five stars, a reason
for each:

| Star | Earned by |
|------|-----------|
| Your own terrace | always |
| Local water | filling your own bottles at the machine |
| Fresh fish | ordering what the cook showed you |
| Knows the cook | thanking her after dinner |
| Known faces | three people who are no longer strangers |

What you learned stays in the notebook (journal, `J`): the water machine, asking at the counter, Nikos.

Where things are: rules in `crates/core/src/day.rs`, words in `script.rs`, the four people and the
machine in `assets/source/neighbourhood.json`, tests in `day_tests.rs` (both routes played through,
invariants, placement on the real map). Controls: `E` talk / use, `1`–`4` choose (or click / tap), move
to leave a menu.

Not in the slice yet, deliberately: money beyond the purse (no House/Belonging ledger), skills, hidden
traits and randomness (the day is the same every time: it is the tutorial), romance, more than one day.
Known rough edges: the mini-market has no shopfront (Giorgos stands at a corner), the taverna pair stand
on the pavement outside the vine canopy rather than at a counter, nobody sits down to eat, and home's
door gives no sign until there is something to do there.

## Next slices

1. **Day two: the fuse.** Something electrical fails (all electric, no gas). The big sign on the port road
   is dear and slow; Nikos is fair if Rena sent you. First hidden trait (fair / padding the bill), first
   use of the notebook as a key that opens a better option.
2. **Day three: the water is cut.** A handyman at one neighbour's, another neighbour angry in Greek you
   do not understand; first use of the Greek skill, and being treated as an intruder.
3. Then: the ledger (Euros / House / Belonging), skills that grow with use, and the day as data.
