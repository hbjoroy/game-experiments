# Spawn area: what the 100 m around the start really looks like

Research notes, 2026-12-11. Scope: a circle of about 100 m around the spawn point
(lat 37.0870, lon 25.15495), which is local **(395.2, 165.9)** on Αλκίμαχου (Alkimachou).
All coordinates are game-local metres (x east, y north from ORIGIN 37.0855 / 25.1505),
the same frame as `assets/export/world.json`. The machine-readable companion is
`assets/source/spawn-area.json` (schema below).

Confidence levels used throughout:
**high** = seen clearly, and where it matters (parking) seen in two independent captures;
**medium** = seen in one capture, or position uncertain by about 2–3 m;
**low** = plausible reading of a blurry image, treat as a suggestion.
"Not verified" means nobody looked at it, or the evidence was not good enough.

---

## 1. Sources and licences

| Source | What it gave | Licence / terms | Status |
|---|---|---|---|
| OSM extract `assets/source/parikia.osm.gz` | all tagged objects within 120 m | ODbL 1.0, © OpenStreetMap contributors | used directly |
| OSM API `api.openstreetmap.org/api/0.6/map` (bbox 25.1536–25.1563, 37.0859–37.0881), fetched 2026-12-11 | live check of the same area | ODbL 1.0 | worked; **identical** to the extract (98 tagged elements, same versions; newest edit 2026-07-28) |
| Overpass API `overpass-api.de` | intended live check | ODbL | **failed**: connection reset by the network proxy twice; replaced by the OSM API call above |
| Esri World Imagery z18 (current, 2026.R05) | aerial reference | Esri terms; **reference only, no pixels in repo** | worked. Metadata: Vantor/Maxar **WorldView-3, 2024-06-13, 0.31 m** |
| Esri World Imagery z19/z20 (`server.` and `services.arcgisonline.com`) | higher zoom | — | **placeholder only** ("Map data not yet available", md5 f27d9de7…); tilemap confirms no data above z18. `clarity.maptiles.arcgis.com` returns 404 |
| Esri Wayback releases (`wayback.maptiles.arcgis.com`), z18 | older captures for persistence of parked cars | Esri terms; reference only | worked. Distinct imagery in releases 2023-04-05 = 2024-02-08 ("old capture", date not given, visibly older and blurrier) and 2024-11-18 = 2025-10-23 = current (the 2024-06-13 capture). z19/z20 404 in Wayback too |
| Bing Maps aerial z19 (`ecn.t*.tiles.virtualearth.net`) | sharpest view (0.24 m/px), used for all measurements | Microsoft Bing terms; **reference only** | worked at z19 (tile header capture range 2017-01-20…2024-11-28); z20 = "no-tile". The car pattern is identical to the Esri 2024-06-13 capture, so it is almost certainly the same satellite image (inferred) |
| Wikimedia Commons geosearch (300 m) | ground photos | per photo, below | worked through WebFetch; direct curl got HTTP 429 (rate limit) at first, later succeeded with pauses |
| Mapillary | street-level photos | CC BY-SA | **blocked**: Graph API needs an OAuth token ("Invalid OAuth 2.0 Access Token"); vector tiles 403. Not worked around |
| KartaView API `api.kartaview.org/2.0/photo` | street-level photos | CC BY-SA | worked; **zero photos within 200 m** |
| Web search: Wanderlog, Petit Futé, Airbnb listings for Little Green Rocket; booking listings for Porto Bello di Paros; imagine.paros.gr parking page | text descriptions | read only, nothing copied | worked, but no street-front photos were viewable through these tools |
| parosinnovation.com (Paros Innovation Center, Orlandou 26) | photos | site copyright; looked at only | 14 images, none show the building or street |
| hotelgrivas.gr | — | — | DNS does not resolve |

Commons photos looked at (all open licences; none copied into the repo):

| File | Author | Licence | Taken | Where | Useful for |
|---|---|---|---|---|---|
| `Paros Roman Cemetery - panoramio.jpg` | ian freeman | CC BY-SA 3.0 | 2007-06-27 | (253, 147), 142 m WSW | street edge style: see §4 |
| `Cyclades Paros Paroikia Pension Sofia Jardin - panoramio.jpg` | rene boulay | CC BY-SA 3.0 | 2014-09-06 | (551, 194), 157 m E | garden style: olive trees, stone walls, wooden utility pole |
| `Λιμάνι Πάρου.jpg` | Σουζάνα Ιωακειμίδου | CC BY-SA 4.0 | 2017-04-14 | (425, 283), 121 m N | marina basin from the quay |
| `Paros island - panoramio (4).jpg`, `(1).jpg` | sasikan | CC BY 3.0 | 1990 prints | 150–175 m S/SE | harbour at sunset; a whitewashed blue-domed chapel (outside the area) |
| `Σαν ζωγραφιά.jpg` | Σουζάνα Ιωακειμίδου | CC BY-SA 4.0 | 2017-04-14 | 195 m N | bay panorama only |
| `Paros Parikia7 tango7174.jpg`, `Paros island - panoramio.jpg` | Tango7174 (CC BY-SA 4.0), sasikan (CC BY 3.0) | | | 175–180 m | **not viewed** (HTTP 429) |

Scratch images (not in the repo; regenerate with the scripts in the scratch `tools/`):
the Bing mosaic with our footprints and paths, rotated street-aligned views, multi-date comparison sheets
and the overlay of every proposal in `spawn-area.json`.

---

## 2. Map description (the big picture)

The spawn is in the **Livadia side of Parikia**, a grid of 1960s–2000s blocks NE of the old town, about 65 m
inland of the harbour road. It is not old-town Cycladic maze. The layout is a **regular grid rotated 44°**:

* **NW–SE streets** (parallel to Αλκίμαχου, bearing about 136°): Αλκίμαχου itself through the spawn; Ευδήμου about 80 m NE;
  way 272554771 about 35 m SW at the Orlandou end.
* **NE–SW lanes** (bearing about 46°) about every 30–35 m: a lane 14 m NW of the spawn (**missing in OSM**), a lane
  20 m SE (way 272554744, which OSM stops at Αλκίμαχου although it **continues NE to Ευδήμου**), and Anastasiou
  Orlandou 58 m SE.
* NW of everything is the **harbour road Χρήστου Κωνσταντοπούλου**: an asphalt carriageway with almost continuous
  parking on both kerbs. Beyond it a wide pale concrete quay and the small-boat marina, with boats moored stern-to.

Blocks hold flat-roofed, white or off-white, 1–3 storey houses and small apartment buildings, mostly detached, with
walled yards and a lot of greenery between them (dark tree and shrub strips along nearly every lane). There are
**open plots**: a 15 × 57 m bare-earth lot used as an informal car park 40–75 m NE of the spawn, a smaller walled
bare plot, and a pale gravel car park 70–85 m WSW. There are no pavements on the inner streets.

To build the grid and the tables below, a rotated frame centred on the spawn helps:
`u` = along Αλκίμαχου towards SE (unit (0.719, −0.695)), `v` = towards NE (unit (0.695, 0.719)).
Local = (395.18, 165.86) + u·(0.719, −0.695) + v·(0.695, 0.719). The JSON uses plain local x/y.

---

## 3. OSM inventory within 120 m (extract = live data)

OSM here is **thin**: no surface, width, parking, lit (except the main road), barrier, tree, landuse or street-furniture
tags inside the radius, and no building heights, levels, colours or roof tags at all.

**Highways**

| Way | Name | Tags | Game path |
|---|---|---|---|
| 30773333 | Χρήστου Κωνσταντοπούλου | tertiary, lit=yes; no surface/width/sidewalk/parking tags | Road 6 m, Asphalt, sidewalk Right, promenade Left |
| 30773336 | Αλκίμαχου | residential, oneway=yes | Street 4 m Concrete (surface is the game's default; OSM has none) |
| 26221124, 371382643 | Αναστασίου Ορλάνδου (name:el on 26221124 says Ορφανού, a typo) | residential, oneway=yes, sidewalk=no, maxspeed:type GR:urban | Street 4 m |
| 371382646 | Αναστασίου Ορλάνδου | residential | Street 4 m |
| 715073543 | Ευδήμου | residential, oneway=yes | Street 4 m |
| 272554793 | Ευήνου | residential, source=bing | Street 4 m |
| 272554852 | Αρτεμισίων | residential, source=personal observation | Street 4 m |
| 30773334 | Ρέμα Αγίων Αναργύρων | residential, oneway, surface=concrete, lane_markings=no | Street 4 m |
| 272554744/745/771/797/803/808/814 | unnamed | residential, source=bing | Street 4 m |
| 504438496, 504438889 | — | service | Street 3.5 m |

**Points of interest** (local x, y)

| Node | Name / type | Pos |
|---|---|---|
| 4309104224 | tourism=apartment: the spawn house ("Your place") | (402.5, 173.2) |
| 4966747822 | Cosmas Paros Pension (tourism=hostel), opposite the spawn | (389.9, 161.4) |
| 5064390126 | Little Green Rocket (amenity=cafe in OSM; restaurant in listings) | (345.4, 195.6) |
| 4795208798 | Trata (restaurant, greek) | (380.5, 212.4) |
| 5064390521 | Aromas (restaurant, PH,Mo-Su 12:15-24:00) | (382.8, 220.5) |
| 5064390125 | Taberna Kali Orexi | (389.4, 226.7) |
| 4309104223 | Aeoli (restaurant, vegan/vegetarian) | (410.7, 242.3) |
| 6731326101 | Hotel Stella | (430.5, 269.1) |
| 3657084489 | Grivas Hotel | (486.7, 231.3) |
| 13829528069 | Porto Bello di Paros (guest_house) | (457.0, 109.4) |
| 6720970618 | Paros Innovation Center (prep_school), Orlandou 26 | (474.4, 152.1) |
| 13168783773 | EV charger EVziiin (1 × Type 2, 22 kW, lit) at the Innovation Center | (473.5, 157.9) |
| 1348030343 | post office | (317.6, 177.6) |
| 14056671527 / 4795207409 | Elaea / Ελαία restaurant (4795207409 is tagged amenity=parking + name Elea, almost certainly a mistagged duplicate) | (284.1, 164.5) / (287.7, 171.4) |
| 4795208602 | To Souvlaki Tou Pepe | (275.8, 165.2) |
| 4795208603 | Artopolis Bakery | (293.5, 124.2) |
| 5645704653 | laundry | (305.8, 113.4) |
| 9893258136 | drinking water tap (man_made=water_tap) | (314.0, 213.3) |
| address nodes | Αλκίμαχου 11 (437.0, 139.1), 12 (425.9, 125.1); Ορλάνδου 10, 15, 16, 22, 29, 34 | |

**Buildings**: 171 game buildings touch the 120 m circle. Inside OSM they are plain `building=yes`; two carry
**`layer=-1`** (1474966083 and 1474966084), which matters (see §6). The rest of the game footprints come from
Microsoft (ids ≥ 9e12). In the Bing overlay both sources fit the imagery well near the spawn (within about 1–2 m).
**Landuse**: only the large `landuse=residential` polygon. Seamark slipway way 1009545538 at about (355, 240).

---

## 4. Ground-level character (from the photos actually seen)

What the open-licence photos show, and how far it can be trusted for these streets:

* **Roman/Ancient Cemetery photo (2007, 140 m WSW, looking across the site to the street behind it).**
  Two-storey flat-roofed houses, **white walls**, **orange-ochre wooden shutters and doors**, one **pale yellow**
  façade, green-framed windows, a first-floor balcony with a thin metal railing, roof-top **solar water heaters /
  tanks**, a small **round window** on the ground floor. Along the street: a **rubble-stone wall with arched openings**
  topped by a **black iron railing** (the archaeological site fence), a **row of cars parked parallel** against it,
  two tall **Canary/date palms**, a leafy broadleaf tree, a **red-flowering shrub** (probably bougainvillea or
  hibiscus, not verified), and a **wooden utility pole with overhead wires** at the right.
* **Pension Sofia garden (2014, 157 m E).** **Olive trees** in a lawn, a **yucca**, **dry-stone (grey schist) walls**
  with flat capstones, **terracotta pots** with geraniums, black garden lamps, and again a **wooden utility pole with
  crossarms and overhead lines**.
* **Harbour photos.** Pale concrete quay, small fishing boats and caïques stern-to, yachts; white cubic buildings and the
  windmill in the background.

Not seen in any photo: Αλκίμαχου itself, the spawn house, Little Green Rocket's front, street lights, bins, benches or
signs in the 100 m area. Listings only say Little Green Rocket has indoor and outdoor seating "with harbour views"
and is "by the coast" (address given as Christou Konstantopoulou).

From the aerial imagery (top-down only): flat roofs almost everywhere, many with **parapets, roof terraces, stair
bulkheads and dark solar panels/water heaters**. Roofs are white to warm beige; some are a darker grey render.
Street surfaces on the inner lanes are **pale (concrete or light paving)**; the harbour road is **grey asphalt**;
the quay is **very pale concrete** with regular light stripes across it every 8–10 m (joints or markings, not verified).

---

## 5. Street-by-street and block-by-block inventory

### 5.1 Αλκίμαχου (game path 30773336), the spawn street
* Runs NW–SE from the harbour road at about (348, 211) to Orlandou at (437, 125). Spawn at (395, 166).
* **Width wall to wall about 3.5 m** at the spawn (the game uses 4.0). Pale surface (concrete in the game; not
  verified on the ground). **No pavements, no kerbside parking anywhere along it** (narrow and one-way in OSM). *high*
* At its NW end the street squeezes between a building (N side) and **a single very large tree (canopy about 13 m)
  centred at (356, 194)**, beside Little Green Rocket. The light clutter at the LGR node under/next to that canopy looks
  like the outdoor terrace (tables/umbrellas, not verified).
* **At the spawn** (u ≈ 0): on the NE side a narrow pale passage (u 0..3) runs NE with a **dark-green strip of trees or
  climbers** right beside it (u 3..6, from (399, 163) to (416, 181)). On the SW side, directly opposite, another
  **dark-green strip (tall shrubs or a tree row)** runs SW (u 1..5.5, v −3..−25). So the spawn stands in a short green
  corridor crossing the street. *medium*
* NE frontage, NW→SE: a two-volume house at u −12..0 (the spawn building, OSM 1474966089/1474966090; low front volume
  to v ≈ 13, a higher white volume behind with roof items), then the passage, then a two-volume house at u 6..17
  (1474966091/1474966092), a gap, the trees of lane M1 at u 19..22.
* SW frontage: a house at u −12..0 (Cosmas Pension node is on it), with a lower yard behind it holding two small trees;
  then the green strip; then a **walled, apparently unroofed yard at u 6..17, v −3..−17** where the game has MS building
  9000000001792 (*low*: could be a dark low roof); then a house.

### 5.2 Lane M1: NE continuation of way 272554744 (missing)
From the Αλκίμαχου junction (408.6, 151.1) NE to Ευδήμου at about (470.5, 214.8). About 3–3.5 m wide, pale, lined
on its NW side by a nearly continuous **row of trees/shrubs**. One car parked on it at about (424, 164) (the only car
near the spawn). OSM way 272554744 (source=bing) stops at Αλκίμαχου. *high*

### 5.3 Lane M2: 14 m NW of the spawn (missing)
From Αλκίμαχου at (384.1, 175.2) NE to Ευδήμου at about (442.9, 237.6). About 4 m between a planted strip on its NW
side and a kerb line on its SE side, which is the edge of the NE car park. *medium* (it is clearly an open strip; whether
it is a public paved street or part of the lot is not verified)

### 5.4 NE dirt lot / informal car park
* A **bare brown earth plot about 15 × 57 m**: u −12.5..3, v 23..80, centre about (428, 207), bounded by lane M2 (W),
  a **tall continuous hedge or tree row** (E, u ≈ 3) and Ευδήμου (N).
* Cars only in the northern half (v 50–74): **two columns of nose-in cars**, 7 along the west side and 9 against the
  east hedge, perpendicular to the lane, about 2.5 m apart. The same arrangement (including red cars in the west column)
  is in the older capture. The southern half is empty bare earth. *high*
* A second, smaller walled **bare-earth plot** at u 23..37.5, v 54..66 (about (457, 191)). No cars. *medium*

### 5.5 Χρήστου Κωνσταντοπούλου (harbour road, game path 30773333) and the quay
* **Carriageway**: grey asphalt about 6–7 m. Its centre in the imagery is **3–5 m NW (seaward)** of our path between
  (307, 195) and (394, 251). *medium* (could be imagery offset; Αλκίμαχου and the OSM footprints line up within 1–2 m,
  so a real error is likely)
* **Land-side (SE) kerb**: almost continuous parking, about 2.3–2.5 m pitch.
  * (287–329, 180–199): 16 angled cars; (338–349, 196–208): 7 angled cars, just SW of where Αλκίμαχου meets the road.
  * (356–372, 212–228): 7 perpendicular; (375–378, 229–232): 2 parallel; (385–398, 236–248): 8 perpendicular.
  * Behind the bays at the NW end of Αλκίμαχου: a pale open forecourt.
* **Sea-side (NW) kerb**: a row of 15 **angled cars** on the inner edge of the quay at (367–402, 239–266), and 7 more at
  (295–315, 196–206). Between them, around (330–350, 215–235), the quay side is mostly empty (crossing/plaza area).
* **Quay**: a 20 m wide **pale concrete** apron between the road and the water edge at about (375, 269)…(332, 227); boats
  moored stern-to along the edge. Six **dark-green rectangular objects about 2 × 5 m**, aligned with the road at
  u ≈ −77, sit at the same spots in two captures years apart, so they are fixed: planters or clipped shrubs (*low*,
  could also be dark-coloured fixtures). One small round tree at (358, 228). The **old capture** shows the quay before
  a redesign (no clear asphalt band, a dark-roofed structure near (335, 205)), so the current layout dates from roughly
  2023–24 (inferred).
* The game's palms along this road (12 trees at about 8 m spacing, (277, 168)…(407, 251)) **could not be confirmed**
  from above: no regular palm row is visible at those positions. Palms are confirmed only in the 2007 photo, along the
  cemetery street 140 m away.

### 5.6 Ευδήμου (715073543) and the curved connector
A narrow lane that leaves the harbour road at about (400, 252), curves east and runs SE past the NE lot to Orlandou. A large
courtyard tree (canopy about 10 m) at **(398, 232)**, between it and the harbour-road buildings. *high*

### 5.7 Anastasiou Orlandou (east leg, 371382643 / 371382646) and Αρτεμισίων
About 4–5 m, pale. Junction with Αρτεμισίων at about (474, 166), where the imagery puts the side street about 6 m SW
of the OSM end node (*low*). **Big gardens with several mature trees** N of Αρτεμισίων (about (480–500, 165–185)).
Parking is sparse: a few scooter-sized objects near the junction and isolated cars further SW. *low*

### 5.8 SW gravel car park and the lane west of the big building
* **Lane M3** (missing): along the north edge of the lot, from (317.3, 170.2) to (334.0, 147.1). *medium*
* **Lot**: pale compacted gravel/earth, about (300–340, 130–165). Four vehicles nose-in on its north edge (one looks
  like a white van), 6–7 cars parked irregularly in the middle, three nose-in against the north wall of the large building
  at (324–330, 133), and a **yellow van/minibus** at (297.5, 159.5). Busy in both captures. *high* for the lot, *medium*
  for individual positions.
* **Lane W of that building** (x ≈ 311–319, y 103–130): seven cars parked along it. *medium*
* **Lawn/garden** with tall trees east of the building (about (330–350, 115–140)). *medium*

### 5.9 Other blocks inside the circle
* 1474966083 (372, 203) and 1474966084 (382, 186): OSM **layer=-1**. Both read in the imagery as **flat dark-grey
  surfaces at ground level** (sunken structures, or roofs at street level), not houses. The game extrudes them to
  8 m. *medium*
* A lane SW from Αλκίμαχου at u ≈ −17..−19 (from about (383, 177) to (351, 146)) shows as a pale gap between
  buildings. It conflicts with MS footprints 9000000000784 and 9000000016336, which may overhang it. *low*
* Courtyards with small trees in most blocks; a tree-filled garden at u −15..−5, v −45..−60 (about (355, 135)). *medium*

---

## 6. Parking spots (proposed set)

109 spots, 101 within 100 m. The source for all of them is Bing z19 / Esri 2024-06-13 (same capture), checked
against the old Esri capture. `heading` = atan2(dy, dx) radians of the vehicle's front, like `Player.heading`.
Where the front cannot be told from above (nose-in or reversed), the spot assumes nose-in towards the kerb, wall or hedge.

| Cluster | Where | Layout | n | Kind | Conf. | Notes |
|---|---|---|---|---|---|---|
| SF-E1, SF-E1b | harbour road, land kerb, (385–398, 236–248) | perpendicular | 8 | car | high | dense, about 2.3 m pitch |
| SF-E2 | same kerb, (375–378, 229–232) | parallel | 2 | car | medium | |
| SF-E3 | same kerb, (356–372, 212–228) | perpendicular | 7 | car | high | |
| SF-E4 | same kerb, (338–349, 196–208) | angled | 7 | car | high | colourful (red, white, blue cars) |
| SF-E5 | same kerb, (287–329, 180–199) | angled | 16 | car | high | |
| SF-W1 | quay side, (367–402, 239–266) | angled | 15 | car | high | |
| SF-W2 | quay side, (295–315, 196–206) | angled | 7 | car | medium | |
| LOT-NE-W / LOT-NE-E | NE dirt lot, (424–446, 203–222) | perpendicular | 16 | car | high | same in old capture |
| LOT-SW-N, LOT-SW, LOT-SW-S, LOT-SW-Y | SW gravel lot, (307–330, 132–154) | nose-in / informal | 14 | car (1 van) | high/medium | |
| LANE-SW | lane W of the big building, (312–318, 104–130) | kerbside | 7 | car | medium | |
| SW-YELLOW | (297.5, 159.5) | kerbside | 1 | van | medium | yellow van/minibus |
| M1 | lane M1 (424, 164) | parallel | 1 | car | medium | the only car near the spawn |
| ORL-S, ORL-SC | Orlandou and side streets, (392–471, 74–163) | parallel / kerbside | 8 | 4 car, 4 scooter | low | |

Reading the imagery: the harbour road holds 60+ cars on both kerbs in June (photo date 2024-06-13). The inner lanes are
almost empty of cars; scooters are probably under-counted (too small to see at 0.24–0.31 m/px).

---

## 7. Prioritised changes

### 7.1 Data corrections
1. **Add the three missing lanes**: `new-M1` (*high*), `new-M2` (*medium*), `new-M3` (*medium*); `new-M4` footway (*low*).
   These break up the big blocks the game currently shows NE of the spawn. Evidence: §5.2, §5.3, §5.8.
2. **Flatten 1474966083 and 1474966084** to about 1.2 m with a dark-grey flat top (OSM layer=-1 plus imagery). *medium*
3. **Ground surfaces**: lot-NE (dirt), lot-NE2 (dirt), lot-SW (gravel) as areas; quay as pale concrete. *high/medium*
4. **Αλκίμαχου width 4.0 → 3.5 m**, no pavement. *medium*
5. **Replace MS building 9000000001792** with a walled yard (2 m walls). *low*: check before deleting.
6. **Shift the harbour road path 3–5 m NW** between (288, 180) and (408, 260). *medium*
   *Done 2026-12-11*, measured along the whole road: the offset is +5.2 m at most (at (367, 224)), and west of
   (250, 160) the asphalt is 2–4 m *inland* of OSM. See `corrections` (field `centreline`) and the README.
7. Footprints near the spawn: the OSM footprints fit well. The MS ones are approximate (1–3 m) but acceptable.
   Building heights: **not verified** per building. Typical is 2 storeys (about 6–7 m to the parapet) with some 3-storey
   blocks; the game's 7–8 m extrusions are in range.
8. Fix in OSM if wanted (ODbL, not needed for the game): node 4795207409 (Elea) is tagged amenity=parking; way 26221124
   name:el typo; missing lanes M1–M3.

### 7.2 New object types
1. **Parked vehicles** (car, van, scooter) from `parking`. Highest visual payoff: the harbour road is lined with cars.
   *high*
2. **Hedges and tree rows** (`walls` of kind Hedge): especially the two green strips at the spawn and the NE lot hedge.
   *medium/high*
3. **Big broadleaf trees**: `t-lgr` (13 m canopy, next to Little Green Rocket), `t-court`; small tree rows along M1. Species
   not verified; in the photos the neighbourhood mixes olives, palms, ficus/plane-like broadleaves and yuccas.
4. **Courtyard walls**: low rendered walls and gates around most yards (seen as thin lines in the imagery; not mapped
   one by one). Dry-stone walls appear in gardens (Pension Sofia photo).
5. **Quay fixtures**: planters (`objects`), the boats moored stern-to.
6. **Wooden utility poles with overhead wires** (seen in two photos nearby; positions not verified, so not in the JSON).
7. Not verified, so not proposed with positions: street lights (only `lit=yes` on the harbour road), bins, benches, signs.

### 7.3 Appearance
1. Walls white or off-white; shutters and doors **ochre-orange, green or blue**; some pale yellow façades. *medium*
   (one photo 140 m away, plus general Parikia practice)
2. Flat roofs with parapets, solar water heaters and small stair bulkheads on most houses. *high* (aerial)
3. Inner streets: pale concrete, no kerbs, no markings. Harbour road: grey asphalt. Quay: very pale concrete. Lots: brown
   earth / pale gravel. *high*
4. Much more greenery than a bare white town: dark tree strips along every lane and in most yards. *high*

---

## 8. Could not verify

* Anything at street level on Αλκίμαχου, M1, M2, the Little Green Rocket front, the spawn house façade, colours, doors,
  balconies, pergolas, signage. No usable street-level imagery: Mapillary needs a key, KartaView has none, the web listings
  were text only.
* Street lights, bins, benches, bollards, utility pole positions, overhead wire routes.
* Tree species (no ground photos of those trees). Whether the quay rectangles are planters.
* Whether lane M2 is a paved public street or part of the lot; surface material of any inner lane.
* Whether 9000000001792 is roofed; individual building heights.
* The harbour road palms in the game data. (Since 2026-12-11 the converter plants no palm in a surveyed parking bay.)
* Exact date of the old Esri capture; the Bing capture date (inferred to equal Esri's 2024-06-13).
* Commons photos `Paros Parikia7 tango7174.jpg` and `Paros island - panoramio.jpg` (rate-limited, not viewed).

## 8a. Status of the proposals (2026-12-11)

Done: lanes M1–M3, the two `layer=-1` structures (left out on 2026-12-11; back on 2026-12-12 as one-storey
buildings: they are the Trata building and the stub next to the home, see §10), the lot surfaces, Αλκίμαχου's width,
parked vehicles (93 placed), broadleaf trees, the harbour road's centreline (measured along its whole length), the
SF-E5 and SF-W2 clusters (moved 3.9 m SE onto their cars in the imagery), the inner streets' pale concrete, and the
trusted walls, hedges and kerbs (w-lotNE-kerb, h-lotNE-east, h-M2-west; the two long hedges stop where they run
into a mapped building). g-spawn-NE and g-spawn-SW were removed on 2026-12-12 (§10): they were the houses' shadows.

Left open:
* Low confidence, not built: wall w-yard-1792 (and replacing MS footprint 9000000001792 with that yard), the six quay
  planters p-quay-1..6, footway M4, the M1 tree row, the four scooter spots (no better evidence found: too small at
  0.24 m/px), the ORL-S/ORL-SC parking.
* SF-E4-05 (1.7 m from SF-E4-04), LOT-SW-03 (overlaps LOT-SW-02), LANE-SW-03..07 and SW-YELLOW-01 (overlap OSM
  footprints): the spots or the footprints need re-measuring.
* Utility poles, street furniture (§7.2 items 4, 6, 7); façade colours (§7.3).
* The harbour road's width (kept at OSM's 6 m; kerb to kerb it is 7–8 m at the start, with a parking aisle).

---

## 9. `spawn-area.json` schema (`schema: "spawn-area/1"`)

Top level: `origin`, `frame`, `centre`, `radius`, `sources`, then arrays.

* `parking[]`: `{id, x, y, heading, kind: car|van|scooter, layout: perpendicular|angled|parallel|kerbside|informal, confidence, cluster, dist, source}`.
  `heading` = atan2(dy, dx) radians of the vehicle front. `dist` is metres from the spawn.
* `paths[]`: new paths in world.json style: `{id, kind, width, surface, points[[x,y]...], confidence, note}`.
  Endpoints are snapped onto the existing streets they join.
* `areas[]`: ground patches: `{id, kind: Parking|OpenLot|WalledYard, surface: Dirt|Gravel|Concrete, polygon[[x,y]...], confidence, note}`.
* `walls[]`: polylines: `{id, kind: Wall|Hedge|Kerb, height, points, confidence, note?}`.
* `trees[]`: `{id, kind, species, canopy_radius, pos[x,y], confidence, note}`.
* `objects[]`: other fixtures: `{id, kind, size[w,l], heading, pos, confidence, note}`.
* `corrections[]`: `{target: building|path|place, id, field, value, confidence, note}`; `id` is the world.json id.
  The converter applies path `width` and path `centreline` (`value`: `[x, y, offset]` anchors on the OSM line,
  offset metres to the left of the way's direction, eased between anchors, 0 before the first and after the
  last); it reports the others as not applied.

---

## 10. Imagery survey of the start and the seafront (2026-12-12)

The owner reported hedges in the middle of the road near the home (Αλκίμαχου 5), lost houses and no private
gardens or patios. Imagery (Bing z19 = Esri/Vantor WorldView-3 of 2024-06-13, sun about 66° high in the ESE, so
shadows fall WNW at about 0.43 × height) was compared with the world within about 250 m of the start and along
the first two rows behind the harbour road from (60, 83) to (456, 308). Only derived coordinates are kept.

**Hedges.** g-spawn-NE and g-spawn-SW (0.3 and 0.2 m from Αλκίμαχου's centre line, so drawn across the street
in the game) were the 2.7–3 m shadows on the houses' NW sides: their colour is darkened street, not foliage
(canopy reads about [41, 59, 47], the strips [93, 105, 87]). Both removed. Lane M2 was drawn skewed, so h-M2-west
overlapped it by 8 m²; M2 is now centred between the hedge and the lot kerb (5.0 m apart in the imagery). The
converter now clips every wall, hedge and kerb at the edge of every path (`off_the_streets`), and core tests that
none reaches a path's surface and that the lanes round the start stay connected.

**Lost houses.** Between the c916ce8 world and the last one only two OSM buildings went missing here:
1474966083 and 1474966084, left out by the `layer < 0` rule of 2026-12-11, which also kept the ML footprints off
the spot. The owner says the first building on the home side of Αλκίμαχου from the harbour road is the Trata
restaurant building, then a stub, then the home (OSM 1474966089 with 1474966090 behind; the order agrees). Their
shadows give one storey each (1.3–1.5 m and 1.5–1.8 m shadow). They are the only `layer < 0` buildings in the
map; the rule is gone. Every ML footprint the `waterside` rule drops in the area was checked: all are quay car
parks, boats or café parasols, none a house. ML 9000000014544 at (434.8, 4.9) lies under tree canopy and is
removed. The map ends at x ≈ 577 (the bbox), 182 m east of the start: the houses beyond are not in it.

**Gardens and patios.** There never was a garden or courtyard cover: open ground between houses was scrub until
the ML footprints and the 7 m town-paving reach (34dc31b) turned it into town ground drawn with the lane flags.
The converter now finds the private yards (`yards()`): each face of the street network up to 3 ha, minus houses,
public paths and areas and the shore, shared out to its houses by a Voronoi split, opened to at least 1.6 m and
kept only if at least 3 m deep (thinner strips are a facade's margin to the street or a side passage); then
painted Courtyard (pale paving), Garden (green, shrubs, bougainvillea) or Dirt, and walled (1.3–1.8 m whitewashed,
gate gaps every 12 m) where they meet a street, lane or steps, never on one. Inside the survey area the kind comes
from the imagery at a labelled point (`yards.kinds`); outside it a hash picks about 45 % gardens.

### `start-and-seafront.json` (`schema: "survey/1"`)

Read by the converter like spawn-area.json (`SURVEYS`); only `high` and `medium` items are applied.

* `buildings[]`: one operation each, in file order, after the ML footprints are cut into houses:
  `{ref, op: add, footprint[[x,y]...], storeys}` (a house neither source has),
  `{ref, op: remove | replace | storeys, at[x,y] | id, footprint?, storeys?}` (the house containing `at`, or with
  world.json `id`: gone, given a new outline, or given its height as storeys × 3.1 m + 0.45 m parapet).
  An operation that finds no house is reported.
* `yards.areas[]`: polygons where yard kinds come from the imagery; `yards.kinds[]`: `{id, at[x,y], kind:
  Courtyard | Garden | Dirt | Open, confidence, ...}`: the yard containing `at` gets that kind (`Open`: no yard,
  no wall).
* `trees[]`: tree canopies read from the imagery, `{id, kind, pos, canopy_radius, confidence}`. `kind:
  "Araucaria"` (spawn-area.json t-lgr, the Norfolk Island pine at (357, 193.5)) takes `height` (21 m) and
  `trunk_radius` (0.35 m) instead and becomes a landmark (README 2026-12-12); no tree is planted within 3 m of it.
* `details[]` (2026-12-12): a building described by hand, `{ref, building: id, confidence, frame: {origin, u, v},
  storeys, roof_above_street, street_door[u,v], facade: {veranda: {at, width, height, sill, depth, floor,
  inner[u0,u1], laundry?}, entrance: {at, width, height, depth, steps, rise, landing?}, windows[{at, width,
  height, sill, shutters?, on?: "Side"}], balconies[{at, width, depth, floor, canopy?, awning?, blind?, door?,
  on?: "Side"}], lean_to: {rect[u0,v0,u1,v1], low, high}, downpipes[[u,v]...]}, parapet: {height, thickness,
  tiled_finish, bare_finish}, terrace: {split_u, bare_side, tiles, bare}, rooftop: [{rect[u0,v0,u1,v1], height,
  kind: Studio | Stair | Block}], openings: [{kind, at[u,v], faces: ±u|±v, width, height}], items: [{kind, at,
  turn?, on?, height?, size?}]}`,
  all in the local frame (u along the street, v away from it, metres). The converter (`survey_details`) sets the
  building's top to the street height at the door plus `roof_above_street`, adds its `parts` (a parapet wall per
  footprint edge, the rooftop rooms, the chimneys) for the rules and its `detail` for Blender. One entry: the
  home, Αλκίμαχου 5 (OSM 1474966089), from the owner and `docs/photo-reference.md`.
  The street front's items are projected onto the street wall (a window, balcony or downpipe with `on: "Side"`
  onto the wall nearest it, any footprint edge over 1 m); the entrance and the veranda are real openings
  (Blender cuts that stretch of wall out and models the passage with its steps, landing and door, or the arched
  veranda with its floor, low wall, terrace door, shutters and the laundry line behind the wall, `inner` being
  its extent along the street inside); a balcony's `door` shifts its door along the wall; the lean-to is its
  rectangle less the house, sloping from `low` at the street to `high` at the back, with posts only where it
  does not rest on a wall; `plain` lists the footprint edges that take no generic shutters (the street wall
  and the walls round the outside space).
  **Owner's corrections, 2026-12-20, first round** (after seeing the game, then on site): three balconies
  evenly spaced across the whole street wall (u -9.66, -5.89, -2.11, 2.7 m wide, 1.08 m margins and gaps), the
  third the owner's, with the cream awning and a broken beige roller blind (persienne) hanging askew over its
  door (which balcony: assumed); no garage door (the garage is next door); the outside space is the
  footprint's notch at the SE end, inside the building line (the surveyed `carport` stood out into the street).
  **Second round, 2026-12-20**, with the owner's architect drawings (2026-12-20: first-floor plan of the
  owner's apartment, roof plan, ground-floor outline; only dimensions are kept):
  * Outline (`b-home-outline`, replaces OSM's within about 0.5 m), in the drawing frame s along the street wall
    from its NW corner, d inwards: (0, 0), (12.45, 0), (12.45, 6.30), (14.89, 6.30), (14.89, 10.17),
    (6.59, 10.17), (6.59, 9.14), (0, 9.14). Street wall 5.54 + 1.29 + 5.62 m; the notch (outside space) 2.44 m
    along the street x 6.30 m deep; the master bedroom wing 3.87 m deep, its back wall 8.30 m, reaching 2.44 m
    past the main SE wall.
  * Ground floor, left to right from the street: an open arch (u -9.66, 1.6 m wide, crown 2.6 m, low wall
    0.8 m) into a recessed mini-veranda 1 m deep (floor 0.45 m) with a glazed terrace door and shutters at its
    back and a small laundry space with a clothes line "behind the wall" to the NW; the smaller window (u -7.75,
    kept); the entrance (u -5.89, square, 1.5 m wide, 2.7 m high, 1.5 m deep: two steps of 0.17 m, then a
    0.5 m landing at the hall floor (0.51 m) before the door); two shuttered windows, the bigger first
    (u -3.95, 0.9 x 1.35 m; u -1.6, 0.7 x 1.15 m; which is bigger and the sizes assumed).
  * First floor: balconies 1 and 2 as before; the owner's living-room window (u -4.0, 0.9 x 1.1 m) close to
    balcony 2's door; balcony 3 (kitchen) with a small window SE of its door (u -1.3, 0.55 x 0.85 m; side
    assumed). The master bedroom's balcony (2.0 x 1.15 m, canopy) is on the wing's street-facing wall in the
    notch (facing SW, set back 6.3 m), its door into the bedroom; the WC's small window (0.5 x 0.5 m, sill
    5.0 m) high on the notch's side wall, partly over that balcony.
  * Outside space: a low lean-to (sheet roof 2.35 m at the street end to 2.75 m at the back, dark fascia,
    timber rafters and posts) instead of the pergola, inside the building line. Downpipes at the SE street
    corner and in the notch.
  * Roof (roof plan): the studio smaller, s 6.0-9.29, d 5.1-9.95 (about 3.3 x 4.9 m, with the WC); the stair
    head s 4.48-6.0, d 5.1-9.14; the boiler room s 9.29-10.93, d 6.65-8.82 (1.6 x 2.2 m, door to the SE);
    terrace split (tiles SE, screed NW) at s 4.48. Between the boiler room and the notch parapet a walkway about
    1.3 m wide leads to the terrace over the master bedroom (core test
    `the_home_terrace_reaches_the_roof_over_the_master_bedroom`).
  * Furniture on the owner's part: an oval teak table 1.8 x 1.0 x 0.74 m with six chairs turned to it under
    the parasol (octagonal, 3 m, weighted base), two loungers apart by the SE parapet facing NW, six terracotta
    pots of different sizes with plants (one small tree on the wing roof).

  **First-floor layout of the owner's apartment** (from the architect's plan; for the interior, where the
  game is to start in bed in the master bedroom; not modelled yet). Dimensions approximate, s/d as above:
  | Room | Where | Size (m) |
  |---|---|---|
  | Master bedroom | SE: the wing plus the space behind the WC, double doors on the wing's street-facing wall to the notch balcony | about 3.5 (from the back wall) x 3.8 (along the street) |
  | Second bedroom | NW of the master bedroom, along the back wall | about 3.5 x 3.9 |
  | Wardrobes | between the two bedrooms | - |
  | Bedroom wing | both bedrooms along the back wall | 3.70 deep x 8.30 |
  | WC / bathroom | next to the notch, window SE into the notch about 5.4 m from the street | about 1.6 x 2.6 |
  | Kitchen | SE street corner, door to balcony 3 and a small window | about 2.3 (along the street) x 4.1 |
  | Living room | NW of the kitchen, window on the street close to balcony 2 | about 3.5 x 4.3 |
  | Hall (entrance) | middle, from the stair | - |
  | Stair | NW end of the apartment, dog-leg with winders | bay about 3 deep |
  Plan dimension marks: 3.70, 6.30, 2.50, 5.65, 8.30.

### `harbours.json` (`schema: "harbours/1"`, 2026-12-12, surveyed lines 2026-12-20)

The harbours' quays, piers, boats and decks from the imagery survey and the owner's photos, read by the converter
(`HARBOURS`; only `high` and `medium` items). Since 2026-12-20 the quay lines and pier outlines are measured on
Bing z19 imagery (reference only, never committed): each straight face fitted to the brightness step between
paving and water along many short profiles (scratch tool, not in the repo), then checked by drawing it back over
the imagery. OSM was 6-8 m inland of the real quay at the fishing harbour and the square, 8 m seaward at the port
quay; its piers 3-8 m east of the imagery (the ferry pier 3.4 m, the excursion mole 6-8 m); the marina had no
OSM piers at all; the earlier inferred finger pier was 10-14 m too far west and the fishing harbour's mole deck
about 5 m south-east of the real one.

* `quays[]`: `{id, line[[x,y],...], confidence, note}`: the land on the left of the line, the water on the
  right (like the OSM coastline). The fishing harbour's quay (from the square round the basin to the mole's
  root), the marina's south quay and east arm, the port quay to the ferry pier, the quay west of the ferry pier.
* `piers[]`: `{id, replaces?: OSM id, polygon, confidence, note}`: the deck outline (the fishing harbour's mole
  7.6 m wide, the marina's breakwater with its head, the marina's jetty about 3 m wide, the excursion mole
  replacing OSM 491212155, the ferry pier replacing OSM 975058659).
* `land[]` / `water[]`: `{id, polygon, note}`: areas set to paving or to water outright (the marina's east arm;
  the two basins, the harbour mouths and the water round the piers, where the raster had stamped land from
  paths and old outlines).
* `rows[]`: `{id, harbour, from, to, count, heading: radians | "along", length[min,max], kinds{Kind: weight},
  layout, seen, confidence}`: `count` boats with their sterns spread along from→to (bows along `heading`;
  `along`: alternately alongside and perpendicular), kind and length hashed from the id. Re-registered
  2026-12-20 onto the surveyed faces, 0.3 m into the water.
* `boats[]`: `{id, kind, berth: Afloat|Ashore, pos, heading, length, seen, confidence}`.

The converter burns the lines into the raster (water 14 m out from a quay, paving 5 m in, then the land and
water areas, then the pier outlines), keeps the OSM coastline only away from the surveyed lines (12 m), and
moves each boat out along its heading until it is clear of land, piers and the boats placed before it
(`moor_boats`), reporting what it left out: 15 of 109 on 2026-12-12; none of 110 on 2026-12-20 (109 moored,
`hauled-2` is low confidence and not read; two moved more than 3 m to clear the quay: FH-mole-E/1 7.0 m and
FH-mole-E/2 4.0 m, at the mole's root where its row starts inside the quay corner).

### `seafront-businesses.json` (`schema: "businesses/1"`, 2026-12-12)

`businesses[]`: `{name | null, name_source: OpenStreetMap | Overture, kind, type, pos, building, facade, refs,
confidence}` (55 along the seafront, duplicates dropped); `terraces[]`: `{id, style: Reeds | Vine, polygon | area,
height, confidence, note}`. See the README's Businesses section for licences.

### Needs the owner's help

| Where (local x, y) | Question |
|---|---|
| (384, 186) OSM 1474966084, the stub | One storey from its shadow, flat grey roof: is it a finished house, a garage or an unfinished concrete frame? |
| (395.5, 150.9) ML 9000000001792, opposite the home | A walled yard, or a one-storey house with a grey roof? |
| (424, 191)–(450, 218), east edge of the NE lot (h-lotNE-east) | A real hedge or tree row, or the houses' shadow (like the two removed hedges)? |
| (130, 100) OSM 1455108860 | Grey-olive strips: roofs, or open beds? |
| (491, 351) ML 9000000013184 | Striped green-grey: a shade canopy, solar panels or a house? |
| (395, 284) quay with two parasols | Is there a small kiosk building? |
| (422, -48) ML 9000000000336 and (40, 53) ML 9000000001616 | Roof or terrace? (and a 16 m² dark object) |
| x > 577 | The map ends 182 m east of the home. Extend it east? |
| (399.5, 168.5) the home's SE end, under the lean-to | What is in the outside space at ground level (paving, plants, a door into the house, a wall to the neighbour's yard)? Is the lean-to's height and slope right? |
| (389.8, 174.2) the home's arched veranda | Its floor and low-wall heights, and how far the laundry space runs behind the wall? |
| (394.7, 169.4) the home's ground-floor windows right of the door and the kitchen window | Exact sizes, and is the first the bigger? Is the kitchen window SE of the balcony door? |

