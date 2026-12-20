# Photo reference: Parikia and Paros (descriptions only)

A written index of the project owner's own photos of Paros (2014-2019), made on 2026-12-12 to guide the
model. **No photo is in this repository, nor any crop of one; none may be added.** People in the photos
were ignored and are not described. Photos are named by the date and time they were taken (UTC, from the
file names), plus the short label the survey gave them (H = the home, N = near the home, C/E = elsewhere),
which the home's description refers to. Positions are local metres (x east, y north from 37.0855, 25.1505,
as in world.json); phone GPS is often 10-100 m off, so camera positions were corrected by content where
possible. Confidence is the surveyor's. Use this as reference when the map is extended (README roadmap):
each new chunk is checked against the aerial imagery and the entries for its area here.

## The archive

- 10203 items in the owner's camera-roll archive; Yes: 7005 of 10203 items have GPS (location lat/lon). Paros selected by GPS. Phone GPS is often 10-100 m off and sometimes stale (e.g. port promenade tagged 100 m inland, a view from across the bay tagged in the port), so camera positions below are corrected by content where possible.
- From contact sheets roughly 35-45% of Paros pictures show places/buildings usefully; the rest are people, food, drinks, interiors. Paros visits: 2014-04, 2014-11, 2015-03/04, 2015-06/07, 2016-03/04, 2016-07, 2017-03, 2017-04, 2017-07, 2017-09, 2018-02/03, 2018-05, 2018-07, 2018-10, 2019-02/03, 2019-04, 2019-07.
- Per year (items with GPS on Paros / in Parikia / within 30 m of the home): 2014 34/22/0; 2015 479/390/192; 2016 337/263/76; 2017 741/512/145; 2018 1165/721/101; 2019 550/351/73
- Photos without GPS taken on Paros days: 774 over 139 days (not indexed by place).

## The home, Αλκίμαχου 5 (house_model)

What the model uses is in assets/source/start-and-seafront.json (`details`, home-alkimachou-5) and the
README's decisions; this is the full description it was taken from.

- **location**: 
  - **osm building polygon local**: 
    [[388, 176], [397, 167], [401, 171], [403, 170], [406, 173], [405, 174], [401, 178], [400, 179], [399, 178], [395, 182]]
  - **note**: OSM building (from the earlier extract osm/parikia.osm) on the NE side of Αλκίμαχου, third from the harbour road: corner building (Trata, ~(372-402,190-209)) -> small stub plot (~(376-392,178-194)) -> house. An OSM apartment node for the house sits at ~(403,173).
  - **confidence**: high
- **orientation**: 
  - **street**: Αλκίμαχου runs from the harbour road at ~(348,211) toward SE (bearing ~135°) past the house to ~(409,151)
  - **street facade faces**: SW (azimuth ~225°)
  - **sea side**: NW end of the roof (toward the stub, Trata and the harbour road ~45-70 m away)
  - **back**: NE side (lower neighbour roofs, then the gravel parking lot further E/NE)
  - **confidence**: high
- **footprint**: 
  - **along street m**: 11-12.5 (plan: 8.3 + ~3 m stair bay; OSM 12.7)
  - **depth m**: 10 (plan 3.70 + 6.30; OSM ~10)
  - **confidence**: medium
- **storeys**: 2 full storeys + rooftop structure (stair head + studio)
- **heights m**: 
  - **ground floor**: ~3.2
  - **first floor**: ~3.0
  - **roof terrace level above street**: ~6.5 (medium)
  - **parapet top above street**: ~7.5
  - **rooftop structure top above street**: ~9.2-9.4
  - **chimney tops above street**: ~10.5
  - **confidence**: medium-low (from storey counts and door/chair scale)
- **roof terrace**: 
  - **shape**: Whole roof (~11.5 x 10 m) minus the rooftop structure; a U/L-shaped terrace wrapping the SW (street) side, the NW end and the SE end of the structure.
  - **tiled zone**: SE ~2/3 of the roof plus the strip between the structure and the street parapet; the tile edge runs across the roof roughly in line with the structure's NW end wall (~3.5-4 m from the NW parapet). Relative polygon (u along street from NW end 0..1, v from street 0..1): tiles cover u 0.33-1.0, all v except where the structure stands.
  - **tiles**: Pale cream/light-grey ceramic, square ~40 x 40 cm (could be 33 cm), straight grid parallel to the walls, thin light grout, no border. Laid between April and June 2015.
  - **bare zone**: NW ~1/3 (u 0-0.33, full depth): unpainted grey-beige cement screed with a dark bitumen upturn along the parapet base (2015); whitewashed but heavily stained/mottled by 2019. Holds the A/C condenser by the structure's NW wall, a small sink on an iron stand, loose bricks.
  - **confidence**: high for the zones, medium for exact proportions
- **parapet**: 
  - **type**: solid masonry wall, no railing
  - **height m**: ~1.0 above tiles (top level with the top of the reclining-chair backs; seated adult shoulder height); bare-zone parapet ~1.0-1.1
  - **thickness m**: ~0.2
  - **tiled zone finish**: smooth white paint, flat top without visible coping
  - **bare zone finish**: unpainted beige-grey rough render, rounded weathered top, rust streaks
  - **neighbours**: SE neighbour's wall rises ~1-2 m above our SE parapet; NW and NE neighbours are lower (about one storey)
  - **confidence**: high
- **rooftop structure**: 
  - **position**: Along the NE (back) edge, roughly centred along the street direction, its NW end ~3.5-4 m from the NW parapet; its back wall probably on or near the NE outer wall.
  - **size m**: ~6 long (NW-SE) x ~3-3.5 deep x ~2.7 high above the terrace (medium-low)
  - **roof**: flat, small upstand; 2-3 TV antenna masts with yagi antennas, guy wires and loose cables
  - **SW wall openings**: door at the NW end (~0.8 x 2.1 m, grey aluminium frame, white/glazed leaf); window centre-right (~1.0 x 1.1 m) with dark/cobalt-blue double louvred shutters and white marble sill; two white globe wall lamps high near both ends (~2.2-2.4 m); white downpipe at the SE corner
  - **chimneys**: tall white rendered stack (~0.4 x 0.5 m, ~1.2-1.5 m above the roof, small cap) at the SE end; a short white square stub at the NW roof corner
  - **SE end**: steps down to a lower white block (~2 m) that continues to the NE edge, with a nook used for chairs and pots
  - **NW end wall**: plain white with the A/C condenser at its base
  - **pergola or awning**: none; a large square cream parasol (~3 x 3 m, wooden ribs) on a white base is used on the tiled area
  - **interior use**: stair arrives behind the door (NW end); studio room behind the window
  - **confidence**: high for layout of the SW wall, medium for size
- **other roof items**: 
  - **bare zone chimney**: square beige rough-rendered chimney (~0.5 x 0.5 m, ~1.5 m above parapet top, overhanging flat cap with side openings) built into the NW parapet, with a guyed TV antenna mast clamped next to it
  - **solar water heater**: none seen on our roof (neighbours have stainless-tank units)
  - **water tanks**: none seen on our roof
  - **clothes lines**: none on our roof (seen on the lower NE neighbour roof)
  - **planters**: a few terracotta pots (small tree/shrub), placed in the corner by the structure
  - **furniture**: oval extendable teak table, 4-6 teak reclining chairs with cream cushions, white plastic chairs, a sun lounger, a blue bin
  - **confidence**: high
- **street facade**: 
  - **material**: white render, slightly weathered at the base
  - **ground floor**: semicircular arched recess (~2.0 m wide, ~3.0 m high, ~1 m deep) with a dark red-brown wooden door at its back - this is the 'slightly inset' front door; a window ~0.8 x 1.0 m with dark brown louvred shutters to its SE; blue street sign ΟΔΟΣ ΘΕΟΞΕΝΙΩΝ / THEOXENION and a small meter box on the plain wall NW of the arch
  - **first floor**: cantilevered concrete balcony ~3.5-4 m wide x ~1 m deep, ~0.15 m slab, white vertical-bar railing ~1 m, in front of white louvred double doors; small black rectangular lamp above; projecting hood/cornice; probably a second, smaller balcony near the NW end (H24)
  - **roofline**: flat with a thin projecting band; parapet not visible from the street
  - **steps**: none at the arch door; the SE neighbour has 2-3 marble steps up into a recessed doorway
  - **cables**: overhead power/telephone cables across the street from a wooden pole on the SW side
  - **house number**: not legible in any picture
  - **confidence**: medium (arch building identified as the house from the building order in H24/H297)
- **side and rear**: 
  - **NW side**: faces the low stub plot; upper part possibly set back with a small balcony, dark-blue louvred door and A/C (H37, low confidence)
  - **NE rear**: not photographed directly; lower neighbour roofs behind
  - **external stairs**: none seen
  - **confidence**: low
- **interior layout from plan**: Upper apartment '4': 10.0 m wide; bedroom wing 3.70 x 8.30 m (two bedrooms) along one long side; WC and hall in the middle; kitchen (with door to a side balcony) and living room (2 windows) along the other side, 6.30 m wide x 5.65 m; stair bay ~3 m deep along one end with a dog-leg stair with winders; double doors from the upper bedroom to a ~1 x 2 m balcony in the 6.30 x 2.50 m notch.
- **unknowns**: 
  - Exact orientation of the floor plan (north arrow unclear) and therefore which corner the notch is in
  - Exact terrace dimensions and the structure's exact length/depth (no picture shows the whole roof)
  - NE (rear) facade and NW side wall details
  - Whether the second-floor balconies seen in H24 belong to the house or the neighbour
  - House number
  - Whether the bare zone was tiled after 2019 (latest pictures 2019-07 show it still bare)

Best pictures for the home: H67, H276, H41, H555, H24, H297, H439, H23.

**Checked 2026-12-20 (third iteration).** The game's street front now follows H297 for the look: balcony slabs
white and deep-edged (about 0.22 m), white vertical-bar railings, white louvred doors under small flat hoods,
the arched recess in shade with the dark red-brown door at its back and a marble step, the cream awning over the
SE balcony. Open conflict, left as the owner described it (2026-12-12): H297 shows one large balcony (about
3.5 m) above the arch and smaller ones further SE, while the survey has three 2.7 m balconies at even spacing
plus the recessed one; to be settled with the owner. The footprint and the rooftop structure were re-checked
on Bing z19 imagery: they agree within about a metre, so they were not moved. The stub next door has a white
bar railing round its roof.

**Owner's correction, 2026-12-20 (on site).** The arch is the head of the wide ground-floor window on the
left, not the door: left to right from the street, the arched window, a smaller window, the entrance (a
square opening about 1 m deep, three steps up inside to the door) and another window. Three balconies evenly
spaced across the front; the beige band in the pictures is a broken roller blind (persienne) hanging over a
balcony door. No garage door (the garage is next door); the outside space at the SE end has a pergola over it.
The descriptions above are left as they were read from the photos.

## Parikia round the home and the seafront (surroundings_and_town)

**Backdrop (2026-12-20).** The views from the roof (H322, H399, H542, H553 N/NW; H41, H340, H292, H415 S/SE/E)
are what the distant backdrop is checked against: the ridge to the S/SE with the monastery of Agioi Anargyroi
on its slope (OpenStreetMap way 449402219, about 1.4 km SE of the seafront: high confidence), the hills to the
E, Krios across the bay, the islets at the bay mouth. Further monasteries mapped in OSM, for when the map grows
or the backdrop gets more landmarks: Christou tou Dasous and Agios Arsenios (about 4 km S, on the hill above
the road south), Panagia Thapsana (about 3.5 km SE), Longovarda (about 5 km NE, above the Naoussa road).

- **pine**: Norfolk Island pine next to the Little Green Rocket terrace, WNW of the house (bearing ~290°, ~50-55 m). Single straight trunk, tiered horizontal branches, conical crown; ~18-22 m tall, i.e. its top is roughly as far above the house roof as the roof is above the street. March sunsets fall left (S) of it, July sunsets right of/behind it. (H2, H17, H86, H302, H555, N11, N177, N191)
- **neighbours**: NW: the stub = low open rough-stone/concrete-frame one-storey structure (H24); then the Trata corner building with blue-white striped awnings and flat roof with solar heater (H70, H302, H553, N61). SE: taller two-storey (+) neighbour with a recessed doorway, awnings and balconies; its roof wall rises 1-2 m above ours (H41, H297). NE/E: lower flat roofs with clothes lines (H139/140), then a gravel parking lot with cars, hedges and low block walls (H292, H346, H510). Across the street (SW): two-storey white houses with arched ground-floor loggias, blue shutters and balconies (H340, H546).
- **views from roof**: N/NW: marina masts, ferry quay with Blue Star/SeaJets/Hellenic ferries, the bay with anchored yachts and the low north shore (Krios) with scattered houses (H322, H399, H542, H553). W/WNW: sunset over the hills across the bay. S/SE: the long flat-topped mountain ridge with a steep scarp, terraces and a monastery/white buildings on its slope; conical hills to the E (H41, H340, H292, H415).
- **street**: Αλκίμαχου: ~3.5-4 m wall to wall, concrete/asphalt, no sidewalks, white-painted wall bases, wooden poles with street lamps and many overhead cables, occasional parked cars/scooters, low white garden walls with trees; street-name signs are blue enamel (one on the house reads ΘΕΟΞΕΝΙΩΝ, another nearby ΑΛΚΙΜΑΧΟΥ) (H24, H297, H427).
- **seafront**: Harbour road (asphalt, no kerbs) with tavernas: Trata (blue sign, fish taverna) at the Alkimachou corner, Aeoli (two-storey, first-floor veranda, cream awnings), waterfront terraces with yellow wooden chairs and cream umbrellas, grey lantern lamp posts, white marble promenade paths and crazy-paving squares with white marble bands, tamarisk trees, transformer pole and recycling bins on the square by the pine (N3, N4, N11, N13, N61, N177).
- **boats**: Fishing harbour right N of the house: caiques with blue hulls/white topsides/ochre wheelhouses, small white boats with coloured gunwale stripes, moored bow- or stern-to rubble and concrete quays; rock breakwater; marina with yachts stern-to a yellow-edged quay to the W; large ferries at the ferry quay by the windmill (N6, N12, N131, C240,180#0, C180,120#4).
- **ground height**: Seafront squares are only ~0.5-1 m above sea level; quay coping ~0.5-0.7 m above calm water; waves overtop the seawall in storms (N3, N131, N51-60); the house street rises gently inland.
- **landmarks**: Windmill at the port roundabout (white, conical roof, 8 spars); Kastro with Agios Konstantinos (blue dome, bell gable, terraced white walls, palms); Panagia Ekatontapyliani (Byzantine stone church, tiled domes, flagstone courtyard); hilltop windmill on the SW headland; many small blue-domed chapels; whole-town views from the monastery hill (E562/E563) and from across the bay (C-60,0#5).

## Parikia: the picked photos by area

Each: label, when, camera position and view, confidence; what it shows; the facts it gives for modelling.

### The home and Αλκίμαχου (41)

- **H2** 2015-03-27 17:06; camera bare zone, looking W-NW; confidence high. Silhouette of the beige chimney (cap with openings) and the Norfolk pine, sun low over the bay.
  - Pine is a classic Norfolk Island pine: straight single trunk, tiered horizontal branches, conical crown; top roughly 2x the height of the rooftop chimney above the horizon line at ~50 m distance (estimated ~18-22 m tall).
- **H8** 2015-03-29 18:50; camera ~(410,173), looking up/NE; confidence low. Upward view of upper-floor balconies (white railings), a large window under a cream scalloped awning, a white window grille; neighbouring blue shutters.
  - Probably the SE neighbour (has the awning in H297).
- **H17** 2015-03-31 19:24; camera house roof, looking W (~270°); confidence high. Sunset over the harbour in March: sun left, Norfolk pine right, ferry silhouette, roofs.
  - March sun sets left of the pine; July sun sets right/behind it (see H86, H497); pine bearing ~290° from the roof.
- **H23** 2015-04-02 17:35; camera bare zone / NW part, looking NW (~310°); confidence high. The bare zone in March 2015: rough grey-beige concrete surface, beige parapet with a grey bitumen upturn along its base, square beige chimney with guyed TV antenna at the right; roofs and sea beyond.
  - Bare zone surface: unpainted concrete screed, stained; waterproofing upturn ~10-15 cm along the parapet base.
  - Parapet ~1.0-1.1 m, rough rendered, unpainted, rounded top.
  - Chimney ~0.5 x 0.5 m, rising ~1.5 m above the parapet, flat overhanging cap slab with openings.
- **H24** 2015-04-03 08:44; camera in the street in front of the SE neighbour, ~(398,170), looking NW (~315°); confidence high. Alkimachou street looking NW to the harbour: NE-side facades (right), SW-side white houses (left), utility pole, sea and far shore at the end.
  - Order of buildings on the NE side going toward the sea: recessed-door building (nearest, faded blue + grey-green louvred shutters, air vent, 2-3 marble steps up into a deep recessed doorway) -> arched building with balconies (house) -> low open rough-stone/concrete-frame structure (the 'stub', one storey, unfinished, flat concrete roof, stone infill walls) -> corner building at the harbour road.
  - Street: concrete/asphalt, about 3.5-4 m wall to wall, no sidewalk, manhole cover, white-painted house bases; wooden utility pole with street lamp on the SW side; overhead cables.
  - Norfolk pine top visible above the SW-side houses near the sea end.
- **H37** 2015-06-27 19:58; camera ~(403,161)? GPS uncertain, looking NE-E (up at the building); confidence low. Corner of a two-storey white building lit by evening sun: street face with long balcony and cream scalloped awning; side wall with a set-back upper part holding a small balcony, dark-blue louvred door, A/C unit; corrugated lean-to roof below.
  - Either the house's NW side seen across the low stub plot, or the SE neighbour; I lean to the SE neighbour's/house's side wall but cannot confirm.
  - If it is the house: side (NW) wall plain white, upper floor partly set back with a small balcony (white railing) and dark-blue louvred door, A/C above, corrugated sheet lean-to at ground level.
- **H41** 2015-06-27 20:29; camera NW-centre of tiled area, looking SE (~140°); confidence high. Tiled terrace looking SE/away from the sea toward the hill with white houses: teak table and reclining chairs; structure wall with blue shutters at left; higher white neighbour walls beyond the far parapet.
  - Far (SE) parapet white, solid; beyond it the SE neighbour is taller (its white wall/parapet stands ~1-2 m above ours).
  - Right: SW parapet along the street, white, ~1 m, chair backs reach about its top.
  - Hill behind with scattered white buildings and terraces; a monastery/large white building on the slope (backdrop).
- **H48** 2015-06-30 17:31; camera tiled area, looking E/SE; confidence high. Teak reclining chair on the tiled area; white parapet; taller white neighbour block with chimney, stainless solar water heater on a neighbour roof.
  - Two-level parapets: ours ~1 m, behind it the neighbour's higher wall.
- **H52** 2015-07-03 12:56; camera tiled area, looking SE; confidence high. Similar to H41 with parasol, showing the structure window and the SE end walls.
  - Neighbouring roofs to the S with solar water heaters (stainless tanks) and antennas; arched loggias on a building across the street.
- **H67** 2015-07-08 17:35; camera tiled area, SE half of roof, looking NW (~300°); confidence high. Roof terrace looking NW toward the sea: parasol and teak table on the tiled area; rooftop structure on the right with door and blue-shuttered window; the bare NW part with a beige chimney on its parapet; sea and the far shore beyond.
  - Structure stands along the NE (back) edge; its SW wall has a white/aluminium glazed door at the NW end and a ~1.0 x 1.1 m window with dark-blue double louvred shutters.
  - Bare NW part (no tiles) beyond the end of the structure, enclosed by an unpainted beige rough-rendered parapet ~1 m high; a square beige chimney rises from that parapet.
  - SW parapet (left) white, solid, ~1 m.
  - TV antennas on the structure roof.
- **H70** 2015-07-08 18:02; camera bare zone, NW parapet, looking NW (~315°); confidence high. From the NW parapet looking NW down Alkimachou to the harbour: blue-white striped awnings, flat roofs, utility pole, marina masts and sea.
  - Trata building has blue-white striped awnings and a balcony with dark railing; roofs one or two storeys lower than ours; the street is visible between buildings.
- **H86** 2015-07-09 20:19; camera house roof, looking WNW (~295°); confidence high. July sunset over the bay hills with the pine at left.
  - Sun sets over the hills of the opposite (west/north-west) shore of the bay in July.
- **H139** 2015-07-14 20:25; camera house roof, NE edge, looking NE (down); confidence medium. Neighbour's flat roof below with clothes lines and a tall plain white wall behind.
  - NE/E neighbour roof is one storey lower, beige concrete with clothes lines and an A/C unit.
- **H140** 2015-07-14 20:25; camera house roof, looking NE-E; confidence medium. Same neighbour roof wider: clothes lines, tree, balconies with blue posts, a street at right.
- **H253** 2016-07-19 17:45; camera NW part of tiled area, looking SE; confidence high. Terrace looking SE: structure (window, chimney on top) at left, parasol and furniture, far wall, the street below on the right.
  - Street below to the right (SW) confirms the structure is on the NE side.
  - Square white chimney stub at the structure's NW roof corner as well (top-left of picture).
  - Far end: taller white neighbour wall with a bench/seat area in front.
- **H276** 2017-03-23 13:51; camera tiled area in front of the structure, looking NE (~40°); confidence high. Rooftop structure SW wall with door, window and globe lamps; bare zone and sea at left.
  - Door ~0.8 x 2.1 m at the left (NW) end, grey frame; window centre-right; two white globe wall lamps high on the wall near both ends; white downpipe at the right (SE) corner.
  - Wall height ~2.6-2.8 m above terrace; flat roof edge with cables and antennas.
  - Left of the structure: bare grey-beige concrete area with loose bricks, beige parapet, sea horizon above it.
  - Tile edge runs roughly in line with the NW end wall of the structure.
- **H287** 2017-03-25 16:51; camera tiled area, looking NE; confidence high. Same wall from closer: door, shutters, lamp, downpipe; A/C condenser on the bare zone beyond the NW corner; another lower white block at the far right (SE).
  - A/C outdoor unit stands on the bare zone against the NW end of the structure.
  - At the SE end a separate white block/wall continues the structure line, with a plastic chair beside it.
- **H288** 2017-03-25 16:52; camera tiled area, looking NE; confidence high. Same wall straight on; tile grid visible.
  - Tiles: pale cream/grey square ~40 cm, straight grid parallel to the walls, thin light grout.
- **H290** 2017-03-25 16:52; camera tiled area, looking NE; confidence high. SE part of the structure with the window, a tall white chimney at its SE corner and two TV antenna masts on the roof.
  - Chimney: white rendered rectangular stack ~0.4 x 0.5 m rising ~1.2-1.5 m above the structure roof, with a small cap.
  - Window sill white marble; shutters dark/cobalt blue.
- **H292** 2017-03-25 18:04; camera SE/E corner of roof, looking E-SE (~110°); confidence medium. Evening view E/SE over the parapet corner: lane and the large parking lot full of cars below left, roofs with solar heaters, conical hills behind.
  - Parapet corner white, rough coping; the parking lot is a gravel field E/NE of the house reached by a lane.
- **H293** 2017-03-25 18:04; camera tiled area, looking E; confidence high. Close-up of the structure door with globe lamp in warm evening light; antennas on roof.
  - Door frame grey aluminium; lamp left of door at ~2.2 m.
- **H297** 2017-03-26 09:40; camera ~(383,170) on the street NW of the house front, looking SE (~130°); confidence medium. Street facade row on the NE side of the street, looking SE along it: nearest building has a semicircular arched recess with a dark red-brown door, a large balcony above, and a blue street sign; further buildings with balconies, awnings, a recessed doorway; restaurant umbrellas at the far end.
  - Arched building = most likely THE HOUSE (sequence in H24: corner/Trata - stub - arch building - recessed-door neighbour).
  - Ground floor: semicircular arch ~2.0 m wide x ~3.0 m to crown, recess ~1 m deep, dark red-brown wooden door at its back; to the right a window ~0.8 x 1.0 m with dark brown louvred shutters and two black shutter hooks; to the left plain wall with blue enamel street sign 'ΟΔΟΣ ΘΕΟΞΕΝΙΩΝ / THEOXENION' (white letters, white border) and a small meter box with cables.
  - First floor: cantilevered concrete balcony ~3.5-4 m wide x ~1 m deep with white vertical-bar metal railing ~1 m high; behind it white louvred double doors; small black rectangular wall lamp above the doors; flat projecting hood/cornice above.
  - All walls white render, slightly weathered; flat roof with parapet; overhead cables cross the street.
- **H302** 2017-04-09 16:34; camera NW part of roof, looking NW-W; confidence high. Over the stub/Trata roofs to the NW: flat roof with solar water heater and antennas, the Norfolk pine at right, harbour and ferry beyond.
  - Trata roof: flat with parapet, solar heater, antenna mast; striped awnings below; the pine stands W-NW, behind/next to the Little Green Rocket terrace.
- **H322** 2017-07-05 10:30; camera NE/N part of roof, looking N (~10°); confidence medium. From the roof's N corner looking N over a neighbour's white house with arched windows and brown door to the anchored sailing boats in the bay and the north shore.
  - Neighbour to the N/NE: one-storey white house with three arched windows and a wooden door on its roof terrace, an external stair on another house, grey ventilation duct, metal water tank.
  - Bay full of anchored yachts; north shore with houses and low hills.
- **H340** 2017-07-08 08:05; camera NW part of tiled area, looking SE (~135°); confidence high. Morning view SE across the tiled terrace: furled parasol, far parapet; flat-topped mountain with scattered houses behind; buildings with arched loggias and blue shutters across the street.
  - Backdrop mountain: long flat-topped ridge with steep scarp, terraces and white houses on its lower slopes.
- **H346** 2017-07-08 20:34; camera house roof, E corner, looking E-NE (~70°); confidence medium. Evening view from the roof down a lane E/NE: white two-storey row houses with arched ground-floor loggias and balconies, flowering hedge, the parking lot with cars, hills.
  - Lane ~3 m wide, concrete, low white walls; bougainvillea/oleander hedge along it.
- **H349** 2017-07-08 21:20; camera house roof, looking SE-E; confidence medium. Moonrise over the dark ridge with lights behind the town (night).
  - Backdrop ridge silhouette for night scenes.
- **H399** 2017-09-27 12:21; camera house roof, looking N-NW; confidence medium. Two-masted sailing yacht in the bay; north shore hills.
- **H413** 2018-02-24 10:56; camera bare zone, looking W-SW; confidence medium. Storm sky; beige chimney on parapet; neighbour buildings and a lane to the right.
  - The bare-zone chimney has a square opening in its upper section.
- **H415** 2018-02-25 10:41; camera S part of tiled area, looking E-NE; confidence high. SE end of the rooftop structure: end wall with downpipe, a stepped lower white block, tall white chimney, TV antenna mast; tiled floor; dark conical hill behind.
  - The structure's SE end steps down to a lower white block (~2 m) that reaches the NE edge.
  - Antenna mast with yagi antennas on the structure roof.
- **H419** 2018-02-26 15:46; camera tiled area near the structure, looking N/NE; confidence medium. Corner nook between the structure door side and a taller white wall with a chimney behind; potted plant; chairs.
  - Terracotta pot with a small plant in the corner; small wall light; antenna cables along the wall top.
- **H427** 2018-03-03 09:25; camera street near the house, looking SE (into morning sun); confidence medium. Lane with a blue street sign 'ΟΔΟΣ ΑΛΚΙΜΑΧΟΥ / ALKIMACHOU' on a white building with dark-blue louvred shutters; car down the lane; poles and cables.
  - Sign: blue enamel with white text, on the wall at ~2.5 m height.
  - Low white garden wall with trees; concrete street surface.
- **H439** 2018-05-21 14:27; camera indoors, looking n/a; confidence high (that it is the house plan); orientation low. Photo of the architect's floor plan of apartment '4' (Greek labels: 2 x ΔΩΜΑΤΙΟ ΥΠΝΟΥ bedroom, W.C., ΚΟΥΖΙΝΑ kitchen, ΚΑΘΗΣΤΙΚΟ living, ΕΙΣΟΔΟΣ entrance hall, dog-leg stair with winders).
  - Dimensions printed: 3.70 + 6.30 = 10.00 m across; 8.30 m for the bedroom wing; 2.50 + 5.65 m on the other side (kitchen+living part is 2.50 m shorter than the bedroom wing, giving a 6.30 x 2.50 m notch at one corner with a ~1 x 2 m balcony reached by double doors from the upper bedroom).
  - Stair bay (~3 m deep) runs along the full 10 m side below the apartment: stair at one corner with windows in its outer wall, landing, apartment door, and another room/landing beside it.
  - Kitchen has a door to a balcony drawn outside its outer wall; living room has 2 windows in the same outer wall; lower bedroom has a window in the end wall.
  - North arrow is ambiguous. Best fit with the photos: plan's long right-hand wall (kitchen balcony + living windows) = street (SW) facade; stair corner = back/NW, under the rooftop stair exit (low-medium confidence).
- **H459** 2018-05-26 14:16; camera tiled area, looking NE-N; confidence high. Structure door and blue shutters, bare zone and A/C unit at left, far shore beyond.
  - Same layout as H276/H287 two years later (2018); bare zone still untiled.
- **H462** 2018-07-08 11:43; camera tiled area, looking N-NE; confidence medium. Under the parasol looking N/NE: structure wall with globe lamp at left, white parapets, a raised white parapet box at right, neighbour roofs with solar panels.
  - A raised rectangular white parapet box at the NE side (possibly around a light well or a neighbour's stair head).
- **H510** 2018-10-08 10:09; camera parking lot E/NE of the house, looking W-NW; confidence medium. Gravel parking lot with cars, low concrete-block wall, green hedge/bougainvillea, two-storey white houses; pine top visible.
  - Parking: unpaved gravel and dry grass, low block wall.
- **H535** 2019-04-13 19:17; camera bare zone, looking NW; confidence high. Bare zone in 2019: whitewashed but heavily stained surface, beige parapet, a small sink/basin on an old iron stand, structure wall at right.
  - Bare zone was whitewashed/lime-coated by 2019; mottled grey-black stains; small outdoor sink against the parapet.
- **H542** 2019-04-15 14:52; camera bare zone, looking N-NW; confidence high. Over the NW parapet: neighbour roofs with chimneys and a NOBEL solar heater, ferry 'SEAJETS' in port, marina masts.
  - Our NW parapet top: rough white-grey render, rust stains.
- **H546** 2019-04-15 16:40; camera house roof, SW/S part, looking ~E through S to NW (about 250° sweep); confidence medium. 2019 panorama from the roof: left half SE along the street toward the hill under storm clouds, right half NW over roofs to the marina, the Norfolk pine at the right edge.
  - Left foreground: white parapet and a raised white block with a pipe-chimney and TV antenna (part of the SE neighbour or our rooftop structure); below, the street with buildings with blue doors, balconies, arched loggias on the opposite side.
  - Right half: dense flat white roofs, blue-white striped awnings on the Trata building, marina masts, sea horizon; the pine stands to the WNW, its top roughly as high above the roofline as the roofs are above the street (pine ~18-22 m).
  - Lots of utility cables at roof height crossing the street.
- **H553** 2019-07-06 14:13; camera NW parapet, looking NW; confidence high. NW neighbour roof (stub/Trata side) with solar heater, antenna, small tiled box; marina with ferries; pine at right.
  - Neighbouring flat roof ~1 storey lower, grey stained concrete, white parapets.
- **H555** 2019-07-07 13:05; camera SE part of tiled area, looking NW (~305°); confidence high. Terrace looking NW toward the bay (2019): tiled area in front, then the bare zone with beige parapet and chimney; the pine directly behind; the far north shore of the bay.
  - Inner white parapet on the left = SW street parapet.
  - Pine appears just beyond the bare zone; its top far above the parapet (much taller than the 2-storey houses).
  - Across the bay: low hills with scattered white houses (Krios/north shore).

### The fishing harbour, the Αλκίμαχου corner and the seafront east (x > 200) (52)

- **N3** 2015-03-27 18:23; camera seafront square N of house ~(375,240), looking N; confidence high. Seafront square at the fishing harbour: grey crazy-paving flagstones with white marble border strips, low quay edge, rock breakwater, moored fishing boat, north shore beyond.
  - Quay edge ~0.5-0.7 m above calm water, white marble coping.
  - Paving: irregular grey slate/marble flagstones with white joints, framed by straight white marble bands.
- **N4** 2015-03-27 18:24; camera harbour road E of Alkimachou ~(410,255), looking S-SE; confidence high. Harbour road with restaurant 'Aeoli' (dark sign with white script), two-storey white building with first-floor veranda (white columns/railing), cream awnings, potted plants; a lane rising at right.
  - Harbour road: asphalt ~6-7 m, no kerb, white-painted base walls; wooden utility poles.
- **N6** 2015-03-28 09:25; camera fishing harbour W of house ~(280,185), looking W; confidence high. Small white boat 'ΝΤΙΝΑ' (Λ.Π. 1209) with yellow gunwale stripe and canvas cuddy moored bow-to a rough stone quay; outboard boats; dirt quay.
  - Small fishing/leisure boats moored side by side, ropes to the quay; rubble-stone quay walls.
- **C240,180#0** 2015-03-28 09:25; camera fishing harbour, looking N; confidence high. Small fishing boat with cabin at the quay.
- **C180,120#0** 2015-03-28 09:27; camera harbour road, looking E; confidence medium. Harbour road with parked cars and buildings.
- **N11** 2015-03-31 10:25; camera square by the harbour ~(356,220), looking SE; confidence high. Seafront square looking inland: the Norfolk pine, white building with arched window and blue shutters, transformer pole, recycling bins, flagstone paving, shrubs; flat-topped mountain behind.
  - Pine height ~2.5-3x the 2-storey buildings next to it (~18-22 m).
  - Twin wooden poles with a pole-mounted transformer at the square's edge.
  - Green and blue wheelie bins.
- **N12** 2015-03-31 10:26; camera seafront square ~(363,240), looking N-NE; confidence high. Fishing caique: blue hull, white topside, yellow-ochre wheelhouse, net drums, buoys, moored off the quay; yellow mooring buoy.
  - Typical Cycladic fishing boat ~8-9 m.
- **N13** 2015-04-02 13:37; camera seafront E of house ~(419,287), looking W-SW; confidence high. Waterfront taverna terrace with yellow wooden chairs and tables, cream furled umbrellas, grey lamp post with lantern, white marble promenade path along the sea.
  - Promenade: white marble walkway plus crazy-paving terrace; raised planter with low hedge.
- **C180,120#1** 2016-03-21 14:29; camera harbour road, looking E; confidence medium. Harbour road toward the east seafront.
- **C240,120#1** 2016-03-21 14:30; camera harbour road, looking E; confidence medium. Harbour road, parking, low buildings.
- **C480,300#0** 2016-03-23 17:07; camera east of marina, looking E; confidence medium. Street with white houses and cars near the marina.
- **N61** 2016-03-25 12:40; camera Trata corner ~(375,204), looking N-NW; confidence high. Trata sign (blue board, white Greek text 'ΤΡΑΤΑ ψαροταβέρνα, φρέσκα ψάρια, ποικιλία θαλασσινών, σπιτικά ορεκτικά') on a white iron bracket; harbourside car park, small stone hut with blue door, bins, fishing harbour breakwater.
  - Car park: patched asphalt, no markings.
- **N62** 2016-03-26 17:31; camera house area, looking W; confidence medium. Roof view with Norfolk pine and harbour.
- **N65** 2016-03-31 19:11; camera ~(334,153), looking S; confidence low. Parking lot with cars and yellow buildings.
- **N90** 2017-04-09 10:04; camera harbour road ~(381,226), looking NW; confidence high. Leaning tamarisk tree, harbourside parking, stone hut, marina, double-arm street lamps.
- **C540,600#0** 2017-04-16 10:22; camera Livadia, looking N; confidence medium. Livadia beach road with white buildings and the bay.
- **N99** 2017-07-06 11:30; camera lane E of house ~(420,263), looking N; confidence medium. Lane down to the harbour road beside a taverna with a brown timber pergola veranda; creeper; marina at the end.
- **N100** 2017-07-06 11:33; camera ~(424,307), looking W; confidence medium. Marina and ferry from the seafront.
- **C240,120#2** 2017-07-09 12:07; camera harbour road, looking N; confidence low. Sign and parked motorbike near the marina.
- **N116** 2017-07-25 14:41; camera harbour road ~(420,266), looking N; confidence medium. Parked cars by the marina with yachts.
- **N117** 2017-07-28 15:01; camera seafront ~(370,244), looking N; confidence high. Taverna with yellow chairs facing the rock breakwater; fast ferry beyond.
  - Breakwater: large grey-white boulders, ~1.5 m above water.
- **C540,540#0** 2017-09-29 07:57; camera Livadia, looking N; confidence medium. Livadia road with tamarisks and shops.
- **N131** 2018-02-24 10:48; camera quay N of house ~(404,270), looking W; confidence high. Fishing harbour quay wall and the boats along the town seafront under storm clouds; breakwater.
  - Quay: flagstone surface, white concrete coping ~0.6 m above water; clear turquoise water ~2 m deep.
- **N133** 2018-02-24 10:49; camera quay ~(395,284), looking W; confidence high. Same harbour, boats and breakwater.
- **N136** 2018-02-24 17:56; camera seafront E ~(425,308), looking E-NE; confidence medium. Seafront toward Livadia at dusk: tamarisks lit orange, rocks, white buildings.
- **C180,-240#2** 2018-02-27 14:12; camera Ekatontapyliani courtyard, looking N-NE; confidence high. Panagia Ekatontapyliani: Byzantine stone church, octagonal drum and tiled domes/roofs, arched windows; courtyard of large irregular grey flagstones; low stone wall with marble coping.
  - Stone: grey-brown rubble with dressed quoins; roofs terracotta tiles.
- **C660,360#0** 2018-05-17 13:18; camera Livadia, looking N; confidence medium. Taverna by the beach with tamarisks.
- **C600,0#0** 2018-05-22 06:50; camera E of town, looking E; confidence medium. Blue-domed church close-up.
- **C180,-120#1** 2018-07-14 19:52; camera port, looking W; confidence low. Palm tree silhouette and windmill at sunset.
- **N159** 2018-07-16 11:09; camera house roof, looking NW; confidence medium. Rooftop view with blue-white striped awnings and harbour (from house roof).
- **C480,120#0** 2018-07-18 13:07; camera marina, looking N; confidence medium. Marina car park with yachts.
- **C600,360#2** 2018-07-20 20:22; camera east seafront/Livadia, looking E; confidence high. Seafront promenade with palms and a small white blue-domed chapel.
- **C720,360#0** 2018-07-24 14:54; camera Livadia, looking N; confidence medium. Beach toward Livadia.
- **N177** 2018-07-27 14:40; camera square near Little Green Rocket ~(329,196), looking E-SE; confidence high. Cracked flagstone seafront square with puddles, tamarisks, the Norfolk pine, buildings with blue shutters and blue railings, oleanders, rent-a-car sign.
  - Ground is nearly at sea level here; puddles after rain.
- **C180,120#4** 2018-07-27 15:43; camera marina, looking N; confidence high. Marina yachts with yellow-painted quay edge.
  - Quay edge painted yellow; yachts moored stern-to.
- **N179** 2018-07-27 15:45; camera port promenade (GPS wrong), looking W toward windmill; confidence high. Main port promenade toward the windmill: palms, black cast-iron lantern lamp posts, white marble walkway with tactile strip, flagstone side, stone quay parapet, red road barriers.
- **N191** 2018-07-28 19:56; camera seafront square ~(395,276)?, looking S-SW; confidence medium. Norfolk pine above two-storey buildings with awnings, a planter with shrubs, bench, parked cars, a fire engine.
- **C480,360#4** 2018-10-08 17:58; camera east seafront, looking E; confidence medium. Seafront road with tamarisks and shops.
- **C540,600#3** 2018-10-12 14:22; camera Livadia, looking E; confidence high. 'CAMPING' building at Livadia: white arcade with grey-framed glass doors, bougainvillea pergola, steps.
- **N222** 2019-02-22 11:47; camera ~(273,187), looking SE; confidence medium. Narrow street parallel to the seafront with parked cars, scooter, potted plants, palm; wet concrete.
- **C480,420#4** 2019-02-23 16:40; camera east seafront, looking E; confidence high. Large white marble-paved square, wet; seafront taverna (two storeys, first-floor veranda) and hedges.
  - Paving: large white-grey veined marble slabs.
- **N224** 2019-02-26 11:40; camera ~(366,205), looking NW; confidence high. Harbourside parking with Blue Star ferry and marina masts behind.
- **C540,360#1** 2019-02-27 17:06; camera hill E, looking W; confidence high. View from the hill behind the east seafront over town and bay.
- **E476** 2019-02-27 17:42; camera hill S/SE of town, looking N-NW; confidence high. Town and bay from a hill (2019-02).
- **E477** 2019-02-27 17:42; camera hill S/SE, looking NW; confidence high. Same viewpoint, wider.
- **C480,480#4** 2019-02-28 16:56; camera Livadia slope, looking W; confidence medium. View over Livadia and the bay from higher ground.
- **C720,300#0** 2019-02-28 17:37; camera hill E, looking W; confidence high. View from the hill E of town over the bay and town.
- **C420,300#5** 2019-03-01 10:28; camera marina, looking W; confidence medium. Marina quay with ferry.
- **C480,360#5** 2019-03-01 10:30; camera east seafront, looking E; confidence medium. Seafront path with tamarisks, white low wall, beach.
- **E499** 2019-04-15 11:29; camera hills behind Parikia, looking W; confidence medium. Valley and bay from the hills behind the town.
- **E562** 2019-07-23 10:05; camera hill SE of town, high, looking NW; confidence high. Panorama of the whole of Parikia, the port and the bay from high on the hill SE of town (monastery hill).
  - Best overall layout reference: town extent, port, marina, Krios peninsula, bay islets.
- **E563** 2019-07-23 10:08; camera hill SE of town, looking NW; confidence high. Same, closer on the port with ferries and the marina.

### The marina, the port and the windmill (x -150..200) (26)

- **C-120,-120#0** 2014-11-02 17:14; camera old town, looking E; confidence medium. Lane with shop signs, white walls.
- **C-60,60#0** 2015-04-01 13:48; camera port quay, looking E; confidence high. Quay and town seafront from the port breakwater.
- **C0,60#0** 2015-04-01 14:21; camera port, looking W; confidence medium. Port promenade with flags and the bay.
- **C0,0#0** 2015-07-03 10:24; camera port, looking S; confidence medium. Seafront buildings with cars.
- **C-120,0#0** 2015-07-05 06:39; camera port square, looking S; confidence high. Arcaded white building on the port square: three round arches, dark red framed glass doors, blue-green balcony railings above, party office sign; motorbikes; marble/slate paving.
  - Arcade arches ~3 m wide, white; balcony rail turquoise-blue.
- **C0,-480#0** 2016-03-30 13:29; camera S town, looking S; confidence low. Street with cars and shops in the southern part of town.
- **C120,120#1** 2016-07-09 11:30; camera harbour, looking N; confidence medium. Jetty/pier with ferry beyond.
- **C-120,60#0** 2016-07-09 11:39; camera ferry quay, looking N; confidence high. Blue Star ferry at the main ferry quay, yellow road markings.
- **C-120,60#1** 2017-04-09 19:52; camera port, looking W; confidence high. Windmill at the port roundabout at sunset, palm, lamps.
  - White cylindrical windmill with conical roof and 8 bare sail spars.
- **C120,120#2** 2017-04-18 08:05; camera harbour, looking N; confidence high. Fishing boats moored at the quay.
- **C60,60#2** 2017-07-28 19:30; camera port shore, looking W; confidence medium. Windmill seen across rocks at the shore.
- **C-120,60#2** 2017-09-25 18:46; camera port, looking W; confidence high. Windmill close view.
- **C0,60#3** 2018-05-16 17:45; camera port, looking N; confidence medium. Buses parked at the port.
- **C60,0#0** 2018-05-19 08:57; camera port shore, looking N; confidence medium. White chapel with blue dome among rocks by the shore.
- **C0,120#0** 2018-07-22 11:47; camera harbour, looking E; confidence high. Fishing harbour with boats.
- **C-60,0#2** 2018-10-13 18:14; camera port, looking W; confidence low. Windmill at sunset.
- **C0,-120#0** 2019-02-22 14:43; camera old town, looking S; confidence high. Old-town lane with slate crazy paving with white joints.
- **C0,-180#1** 2019-02-22 14:46; camera town, looking S; confidence medium. Wet lane with iron gate and white garden walls.
- **C0,-300#0** 2019-02-22 14:47; camera town S, looking S; confidence low. Street with white buildings.
- **C0,180#1** 2019-02-26 18:07; camera port, looking S; confidence medium. Town from the sea/port.
- **C-60,60#5** 2019-02-28 18:14; camera port, looking W; confidence medium. Windmill at dusk.
- **C60,-240#1** 2019-03-01 10:16; camera town, looking S; confidence medium. View along a lane/rooftops toward the hills.
- **C60,-240#2** 2019-03-01 10:16; camera town, looking S; confidence medium. Rooftop view over the town.
- **C120,0#4** 2019-04-17 13:12; camera near port, looking E; confidence medium. Blue-domed white church with whitewashed wall.
- **C-120,60#5** 2019-07-16 15:44; camera port, looking N; confidence medium. Ferry quay with parked scooters and a ferry.
- **C-60,0#5** 2019-07-25 08:15; camera on the bay N of town (GPS wrong), looking S; confidence high. Parikia seen from across the bay: whole seafront, marina, flat-topped mountain ridge behind, classic motor yacht anchored.
  - Best backdrop reference for the town skyline and the mountain.

### The old town, the Kastro and the west seafront (x < -150) (25)

- **C-300,-240#1** 2015-06-28 10:31; camera old town, looking S; confidence medium. Market-street style lane with shops.
- **C-600,-480#1** 2015-06-30 11:03; camera SW headland, looking N; confidence high. Hilltop windmill above the SW shore with views over the bay.
- **C-300,-240#2** 2016-03-25 12:59; camera old town, looking S; confidence high. Narrow lane with white houses and blue doors.
- **C-180,0#0** 2017-03-18 13:27; camera port, looking S; confidence medium. Port quay with palms and parked cars.
- **C-600,-420#1** 2017-03-19 18:32; camera SW shore, looking NE; confidence medium. Pink sunset over the town seen from the rocks to the SW.
- **C-420,-420#1** 2017-04-09 09:00; camera SW town, looking E; confidence high. White chapel with blue dome and grey stone trim.
- **C-660,-420#2** 2017-04-09 09:08; camera SW shore, looking E; confidence medium. White chapel with bell gable, sun.
- **C-360,-180#4** 2018-02-24 09:50; camera west seafront, looking S; confidence medium. Paved path with blue-domed church and trees (west seafront).
- **C-300,-540#0** 2018-05-18 20:25; camera old town, looking S; confidence medium. Old-town lane at dusk.
- **C-300,-60#2** 2018-05-22 06:50; camera Kastro, looking E; confidence high. Blue-domed white church close-up (Kastro).
- **C-180,-360#0** 2018-05-23 18:05; camera old town, looking S; confidence medium. Lane with arches and café.
- **C-300,-120#1** 2018-05-25 07:07; camera old town, looking N; confidence medium. White church with blue dome above a white wall.
- **C-660,-480#2** 2018-07-11 08:34; camera SW headland, looking N; confidence medium. Windmill on the SW headland with a path.
- **C-300,-540#1** 2018-07-12 08:55; camera S edge of town, looking W; confidence medium. Hillside with white church, view to the bay.
- **C-360,-60#0** 2018-07-20 20:28; camera below Kastro, seafront, looking E-SE; confidence high. Kastro: Agios Konstantinos church (white, blue dome, bell gable, Greek flag) on top of terraced white walls with oleanders and palms; sunset light.
  - Terraced white retaining walls ~2-3 m each.
- **C-360,-180#5** 2018-07-20 20:29; camera west seafront, looking E; confidence medium. West-seafront hotel/restaurant building, two storeys with terraces and awnings.
- **C-300,-420#0** 2018-07-27 20:02; camera old town S, looking S; confidence high. Whitewashed lane with marble crazy paving, overhead lamps.
- **C-300,-420#1** 2018-07-27 20:03; camera old town S, looking S; confidence high. Lane with flowering oleander/bougainvillea and stone walls.
- **C-300,-120#2** 2018-10-10 10:42; camera old town / Kastro, looking N; confidence high. Old-town lane with bougainvillea and a stone tower/wall.
- **C-540,-600#1** 2019-02-23 12:27; camera SW town, looking E; confidence medium. Large blue wooden gate in a white wall.
- **C-540,-600#2** 2019-02-23 12:27; camera SW town, looking S; confidence low. Wide street on the SW edge of town, wet.
- **C-480,-420#0** 2019-02-26 07:32; camera SW seafront, looking N-NE; confidence high. Small boat harbour on the west/south seafront with moored boats, beach and town.
- **C-240,-180#2** 2019-03-01 15:27; camera west seafront, looking E; confidence low. White house with red doors and pergola on the west seafront.
- **C-420,-300#8** 2019-04-12 19:40; camera west seafront, looking N; confidence high. 'mikel coffee' kiosk on the west seafront: white framed glass enclosure, red round logo, crazy-paving promenade, trees.
- **C-420,-480#5** 2019-04-13 16:00; camera old town, looking S; confidence medium. Arched passage in an old-town lane.

## Paros outside Parikia (paros_elsewhere)

272 clusters of photos taken elsewhere on the island, grouped by place and day. The 59 clusters
whose pictures are useful for modelling (medium or high) are given in full, the rest in a compact table.
Place names are guesses from GPS and content (place confidence given).

### Useful clusters

- **Agia Irini (beach S of Parikia)** (low), 2015-07-11, 2 photos, around 37.0728, 25.1273; coast and hills S of Parikia (Agia Irini, Parasporos, airport road); GPS cluster is broad; usefulness medium. Sandy bay with tamarisks and umbrellas, hills
- **Agia Irini (beach S of Parikia)** (low), 2018-07-11, 3 photos, around 37.0731, 25.1418; coast and hills S of Parikia (Agia Irini, Parasporos, airport road); GPS cluster is broad; usefulness medium. Lane with blue gate, chapel, dirt road
- **Agia Irini (beach S of Parikia)** (low), 2019-07-22, 4 photos, around 37.0725, 25.1229; coast and hills S of Parikia (Agia Irini, Parasporos, airport road); GPS cluster is broad; usefulness medium. Rocky coast with fast ferries passing
- **Agios Fokas/Kamares area** (low), 2016-07-28, 3 photos, around 37.0907, 25.1341; N-W side of the bay: Agios Fokas chapels, beaches, rocky coast; usefulness high. Path with tamarisk trees to a blue-domed chapel (Agios Fokas)
- **Agios Fokas/Kamares area** (low), 2017-09-30, 11 photos, around 37.0930, 25.1347; N-W side of the bay: Agios Fokas chapels, beaches, rocky coast; usefulness medium. Long sandy beach with dunes, tamarisks
- **Agios Fokas/Kamares area** (low), 2018-05-19, 5 photos, around 37.0910, 25.1346; N-W side of the bay: Agios Fokas chapels, beaches, rocky coast; usefulness high. Rocky inlet with chapel (blue dome) and turquoise water
- **Agkairia** (medium), 2017-03-24, 6 photos, around 36.9977, 25.1537; Agkairia / Faragas beaches on the south coast, rocky arch, big church; usefulness medium. Large church with yellow stone facade and bell towers at sunset; coast
- **Agkairia** (medium), 2019-04-16, 5 photos, around 36.9941, 25.1503; Agkairia / Faragas beaches on the south coast, rocky arch, big church; usefulness high. Natural rock arch and pebble coves (south coast)
- **Aliki** (medium), 2016-07-21, 9 photos, around 36.9904, 25.0600; Aliki village and beach, harbour, Agkairia; also the cave on Antiparos (GPS cluster mixes); usefulness medium. Antiparos cave interior (stalactites) - GPS mis-assigned
- **Aliki** (medium), 2017-03-24, 8 photos, around 36.9981, 25.1315; Aliki village and beach, harbour, Agkairia; also the cave on Antiparos (GPS cluster mixes); usefulness medium. Aliki beach and white chapel bell tower
- **Aliki** (medium), 2018-03-02, 6 photos, around 36.9967, 25.1355; Aliki village and beach, harbour, Agkairia; also the cave on Antiparos (GPS cluster mixes); usefulness high. Aliki village seafront and beach in winter
- **Aliki** (medium), 2018-05-19, 4 photos, around 36.9970, 25.1357; Aliki village and beach, harbour, Agkairia; also the cave on Antiparos (GPS cluster mixes); usefulness medium. Aliki harbour under construction, crane, streets
- **Aliki** (medium), 2019-04-16, 28 photos, around 36.9969, 25.1233; Aliki village and beach, harbour, Agkairia; also the cave on Antiparos (GPS cluster mixes); usefulness high. Aliki seafront promenade, beach, poppy fields
- **Ampelas** (medium), 2018-03-02, 3 photos, around 37.1124, 25.2583; Ampelas coast, ancient tower ruin; usefulness high. Ancient round tower ruin by the coast, small harbour, beach
- **Antiparos town** (medium), 2015-07-16, 17 photos, around 37.0205, 25.0674; Antiparos town, ferry crossing from Pounda, Antiparos coast and sailing trips; usefulness medium. Antiparos main lane with paving, sea channel views
- **Antiparos town** (medium), 2018-05-22, 6 photos, around 37.0406, 25.0824; Antiparos town, ferry crossing from Pounda, Antiparos coast and sailing trips; usefulness medium. Antiparos coast and stone hut, hills; ferry crossing
- **Chrysi Akti (Golden Beach)** (medium), 2018-03-01, 24 photos, around 37.0060, 25.2315; Golden Beach / Tserdakia; usefulness high. Long beaches of the east coast (Golden Beach, Drios)
- **Drios** (medium), 2015-07-22, 1 photos, around 36.9936, 25.2088; Drios/Golden Beach area: churches, tavernas, beach; usefulness medium. Turquoise bay and beach from above
- **Drios** (medium), 2018-07-22, 4 photos, around 37.0022, 25.2116; Drios/Golden Beach area: churches, tavernas, beach; usefulness high. Drios church, taverna by the sea, dry landscape
- **Kolymbithres** (medium), 2017-07-13, 3 photos, around 37.1326, 25.2218; Kolymbithres granite rock formations, beaches, Agios Ioannis Detis/Monastiri headland; usefulness medium. Kolymbithres granite rocks and beach, hotel pool area
- **Kolymbithres** (medium), 2018-02-28, 4 photos, around 37.1242, 25.2104; Kolymbithres granite rock formations, beaches, Agios Ioannis Detis/Monastiri headland; usefulness high. Granite boulders, coastline, roads
- **Kolymbithres** (medium), 2018-05-22, 12 photos, around 37.1159, 25.2069; Kolymbithres granite rock formations, beaches, Agios Ioannis Detis/Monastiri headland; usefulness high. Headland with chapel/lighthouse ruin, rocky coast
- **Kolymbithres** (medium), 2018-07-24, 3 photos, around 37.1146, 25.2069; Kolymbithres granite rock formations, beaches, Agios Ioannis Detis/Monastiri headland; usefulness medium. Kolymbithres granite rocks with parked cars, beach
- **Kostos** (medium), 2017-04-12, 3 photos, around 37.0715, 25.2326; Kostos/Marathi area: Byzantine path, stone bridge, marble quarries, terraces; usefulness high. Byzantine stone-paved path between Kostos/Lefkes with dry-stone walls
- **Kostos** (medium), 2018-02-28, 3 photos, around 37.0754, 25.2332; Kostos/Marathi area: Byzantine path, stone bridge, marble quarries, terraces; usefulness medium. Wind-eroded red rock formation (Kolymbithres/Monastiri area) - GPS approx
- **Kostos** (medium), 2018-10-12, 8 photos, around 37.0777, 25.2325; Kostos/Marathi area: Byzantine path, stone bridge, marble quarries, terraces; usefulness high. Byzantine path and stone bridge, village with chapel, valley views
- **Kostos** (medium), 2019-04-18, 6 photos, around 37.0751, 25.2312; Kostos/Marathi area: Byzantine path, stone bridge, marble quarries, terraces; usefulness high. Byzantine stone bridge ('Byzantine bridge' sign), path, fields
- **Krios/Marcello (N shore of Parikia bay)** (medium), 2017-09-27, 4 photos, around 37.0944, 25.1515; Krios/Marcello beaches on the north shore of the bay; views back to Parikia; usefulness high. Krios beach with palms, boats, views to Parikia
- **Krios/Marcello (N shore of Parikia bay)** (medium), 2018-02-24, 17 photos, around 37.0951, 25.1510; Krios/Marcello beaches on the north shore of the bay; views back to Parikia; usefulness medium. Krios/Livadia beaches in winter, dirt roads, sunsets
- **Krios/Marcello (N shore of Parikia bay)** (medium), 2018-03-03, 5 photos, around 37.1022, 25.1499; Krios/Marcello beaches on the north shore of the bay; views back to Parikia; usefulness medium. Hills above the bay with stone walls and views
- **Krios/Marcello (N shore of Parikia bay)** (medium), 2019-02-26, 5 photos, around 37.0966, 25.1438; Krios/Marcello beaches on the north shore of the bay; views back to Parikia; usefulness high. Windmill at the port seen across the bay, beaches, hills
- **Lefkes** (medium), 2017-04-12, 12 photos, around 37.0562, 25.2089; Lefkes village: Agia Triada cathedral, lanes, terraced hills, Byzantine path; usefulness high. Lefkes lanes and paths, signposts
- **Lefkes** (medium), 2018-10-10, 5 photos, around 37.0561, 25.2101; Lefkes village: Agia Triada cathedral, lanes, terraced hills, Byzantine path; usefulness high. Agia Triada marble cathedral with twin bell towers and square, taverna
- **Lefkes** (medium), 2019-03-01, 3 photos, around 37.0540, 25.2022; Lefkes village: Agia Triada cathedral, lanes, terraced hills, Byzantine path; usefulness high. Green terraced hills around Lefkes with chapels
- **Lefkes** (medium), 2019-07-15, 2 photos, around 37.0561, 25.2079; Lefkes village: Agia Triada cathedral, lanes, terraced hills, Byzantine path; usefulness high. Lefkes village and cathedral from the path; signpost
- **Marathi** (medium), 2018-05-21, 9 photos, around 37.0679, 25.1925; Marathi: hills, marble quarry area, dirt roads; usefulness high. Dirt roads through phrygana hills, stone walls, valleys (interior Paros)
- **Marpissa** (medium), 2018-07-23, 9 photos, around 37.0340, 25.2565; Marpissa/Piso Livadi/Logaras area: harbour, beaches, Easter procession; usefulness medium. Piso Livadi harbour and bay from the shore, tour boat
- **Marpissa** (medium), 2019-03-01, 2 photos, around 37.0391, 25.2436; Marpissa/Piso Livadi/Logaras area: harbour, beaches, Easter procession; usefulness medium. Spring fields, stone walls, Marpissa hill
- **Marpissa** (medium), 2019-04-18, 8 photos, around 37.0371, 25.2592; Marpissa/Piso Livadi/Logaras area: harbour, beaches, Easter procession; usefulness high. Marpissa hill with windmills/Agios Antonios, Logaras beach bar
- **Monastiri** (medium), 2017-04-14, 2 photos, around 37.1542, 25.2250; Monastiri/Agios Ioannis lighthouse-like chapel on rocks, Naoussa bay; usefulness high. White chapel/lighthouse building on red rocks at the Naoussa bay entrance
- **Monastiri** (medium), 2018-02-28, 8 photos, around 37.1514, 25.2250; Monastiri/Agios Ioannis lighthouse-like chapel on rocks, Naoussa bay; usefulness high. Agios Ioannis/lighthouse chapel on rocks, Naoussa bay sunset
- **Monastiri** (medium), 2018-05-22, 12 photos, around 37.1480, 25.2384; Monastiri/Agios Ioannis lighthouse-like chapel on rocks, Naoussa bay; usefulness high. Granite cliffs and sea at the Naoussa bay entrance
- **Naoussa** (medium), 2017-07-06, 18 photos, around 37.1251, 25.2386; Naoussa harbour, Venetian fortress, lanes, waterfront bars; usefulness high. Naoussa waterfront cafe with white furniture, bougainvillea, sea
- **Naoussa** (medium), 2018-02-28, 5 photos, around 37.1204, 25.2347; Naoussa harbour, Venetian fortress, lanes, waterfront bars; usefulness medium. Rocky shore, flowers, bay
- **Naoussa** (medium), 2018-03-02, 5 photos, around 37.1245, 25.2378; Naoussa harbour, Venetian fortress, lanes, waterfront bars; usefulness high. Venetian castle ruin seen through a window arch, Naoussa lanes, harbour buildings
- **Naoussa** (medium), 2018-05-22, 1 photos, around 37.1232, 25.2354; Naoussa harbour, Venetian fortress, lanes, waterfront bars; usefulness high. Naoussa bay with anchored yachts from above
- **Naoussa** (medium), 2018-07-20, 5 photos, around 37.1240, 25.2385; Naoussa harbour, Venetian fortress, lanes, waterfront bars; usefulness high. Naoussa harbour waterfront, bus station, white-furniture cafe on the beach
- **Paralia Farangas** (medium), 2018-05-21, 7 photos, around 37.0042, 25.1783; Faragas beach and south coast; usefulness medium. Dirt road with views down to the south coast
- **Parikia outskirts** (low), 2018-07-27, 4 photos, around 37.0787, 25.1457; edges of Parikia: hills behind town, ring road, Livadia hinterland, monastery hill views; usefulness high. Small white blue-domed chapel on a hillside road near Parikia
- **Parikia outskirts** (low), 2019-02-27, 4 photos, around 37.0799, 25.1651; edges of Parikia: hills behind town, ring road, Livadia hinterland, monastery hill views; usefulness high. Hillside views over Parikia and the bay (winter green)
- **Parikia outskirts** (low), 2019-07-23, 3 photos, around 37.0857, 25.1625; edges of Parikia: hills behind town, ring road, Livadia hinterland, monastery hill views; usefulness high. Panorama of Parikia and bay from the monastery hill (used as Parikia pick E562/E563)
- **Paros airport** (medium), 2018-10-14, 2 photos, around 37.0221, 25.1154; Paros airport terminal and apron, aerial views from the plane; usefulness medium. Airport terminal building, apron, small turboprop
- **Petaloudes (Valley of Butterflies)** (medium), 2016-03-24, 7 photos, around 37.0581, 25.1099; Petaloudes area SW of Parikia: coast, hills, roads; usefulness medium. Rocky coast with waves, dirt paths (stormy)
- **Prodromos** (medium), 2016-07-13, 1 photos, around 37.0688, 25.2686; Prodromos village lanes, chapels, Easter re-enactment; Molos/Kalogeros coast; usefulness high. Village square with bougainvillea, white houses, taverna
- **Prodromos** (medium), 2018-03-02, 4 photos, around 37.0703, 25.2540; Prodromos village lanes, chapels, Easter re-enactment; Molos/Kalogeros coast; usefulness medium. Pebble beach and conical hill (Molos/Kalogeros coast)
- **Prodromos** (medium), 2019-03-01, 2 photos, around 37.0455, 25.2384; Prodromos village lanes, chapels, Easter re-enactment; Molos/Kalogeros coast; usefulness medium. White chapel bell gable, green fields
- **Prodromos** (medium), 2019-04-18, 11 photos, around 37.0542, 25.2400; Prodromos village lanes, chapels, Easter re-enactment; Molos/Kalogeros coast; usefulness medium. Path through fields, village lane
- **Psychopiana** (medium), 2018-10-12, 15 photos, around 37.0881, 25.1789; Psychopiana/Kamini area SE of Parikia: hills, road, valley views; usefulness medium. Hillside dirt roads, valley, graffiti boat wreck
- **Santa Maria** (medium), 2018-03-02, 7 photos, around 37.1357, 25.2826; Santa Maria beaches, ancient tower ruin; usefulness high. Wide sandy beach, lagoon, tower ruin

### The rest

| Place (confidence) | Date | Photos | What they show |
|---|---|---|---|
| Agia Irini (beach S of Parikia) (low) | 2014-04-20 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2014-11-04 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2014-11-07 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2014-11-08 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-03-29 | 6 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-03-30 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-06-30 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-07-01 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-07-06 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-07-15 | 11 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-07-17 | 13 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2015-07-21 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2016-03-21 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2016-03-24 | 15 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2016-07-03 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2017-03-19 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2017-03-24 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2017-04-10 | 5 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2017-04-15 | 11 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2017-07-26 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2017-07-27 | 5 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2017-07-29 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-02-27 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-02-28 | 6 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-03-03 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-05-17 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-05-18 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-05-19 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-05-21 | 6 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-05-22 | 18 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-05-24 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-05-25 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-07-18 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-07-21 | 10 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-07-26 | 5 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2018-07-27 | 12 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-02-22 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-02-24 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-02-25 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-02-26 | 10 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-02-28 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-03-01 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-04-18 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-07-18 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agia Irini (beach S of Parikia) (low) | 2019-07-20 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2014-11-02 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2017-07-17 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2017-07-29 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-02-25 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-02-27 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-05-17 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-05-18 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-05-22 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-07-06 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-07-26 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2018-10-07 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2019-02-21 | 2 | Night: large ferry hull with star logo (Blue Star) at quay |
| Agios Fokas/Kamares area (low) | 2019-04-17 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2019-07-07 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2019-07-09 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agios Fokas/Kamares area (low) | 2019-07-22 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agkairia (medium) | 2018-05-19 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Agkairia (medium) | 2018-07-16 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Aliki (medium) | 2015-04-07 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Aliki (medium) | 2015-07-01 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Aliki (medium) | 2015-07-07 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Aliki (medium) | 2017-07-16 | 5 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Aliki (medium) | 2018-07-16 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Aliki (medium) | 2018-10-07 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Ampelas (medium) | 2018-07-10 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Ampelas (medium) | 2019-03-01 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2016-07-21 | 8 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2018-02-23 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2018-05-21 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2018-07-16 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2018-10-07 | 6 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2019-07-14 | 13 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2019-07-16 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Antiparos town (medium) | 2019-07-25 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Chrysi Akti (Golden Beach) (medium) | 2019-03-01 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Drios (medium) | 2017-07-10 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kolymbithres (medium) | 2017-07-06 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kolymbithres (medium) | 2017-07-18 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kolymbithres (medium) | 2018-05-21 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kolymbithres (medium) | 2018-07-12 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kolymbithres (medium) | 2018-07-20 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kolymbithres (medium) | 2018-07-26 | 6 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kostos (medium) | 2016-07-13 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kostos (medium) | 2018-03-02 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kostos (medium) | 2018-05-21 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Kostos (medium) | 2019-03-01 | 8 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2015-04-03 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2015-07-02 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2015-07-18 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2016-03-22 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2016-07-02 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2016-07-05 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-03-20 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-03-25 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-03-26 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-04-09 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-04-11 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-04-14 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-04-16 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-07-17 | 15 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-07-24 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-09-26 | 7 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-09-28 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-09-29 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2017-09-30 | 13 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-02-25 | 10 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-02-26 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-02-27 | 11 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-02-28 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-03-01 | 10 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-05-19 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-05-22 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-05-23 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-05-24 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-07-13 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-07-24 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-07-25 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-07-26 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-10-04 | 7 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-10-09 | 9 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2018-10-13 | 10 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-02-23 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-02-28 | 5 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-03-01 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-04-17 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-04-18 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-07-06 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-07-08 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-07-09 | 6 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Krios/Marcello (N shore of Parikia bay) (medium) | 2019-07-25 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Lefkes (medium) | 2017-07-10 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Lefkes (medium) | 2018-05-20 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Lefkes (medium) | 2019-04-18 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marathi (medium) | 2017-04-10 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marpissa (medium) | 2016-03-27 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marpissa (medium) | 2016-07-13 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marpissa (medium) | 2017-03-25 | 5 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marpissa (medium) | 2017-04-14 | 19 | Easter night procession, village lanes at night |
| Marpissa (medium) | 2017-07-06 | 10 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marpissa (medium) | 2018-03-02 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marpissa (medium) | 2018-07-10 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Marpissa (medium) | 2019-07-23 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Molos (medium) | 2014-04-17 | 1 | Beach with cliffs |
| Naoussa (medium) | 2016-03-27 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Naoussa (medium) | 2016-07-11 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Naoussa (medium) | 2017-07-10 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Naoussa (medium) | 2018-07-24 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Naoussa (medium) | 2018-07-26 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Naoussa (medium) | 2019-07-12 | 4 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Naoussa (medium) | 2019-07-16 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paralia Farangas (medium) | 2017-03-24 | 5 | Sunset over the south coast from a hill road |
| Parikia outskirts (low) | 2015-03-29 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2015-03-30 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2015-03-31 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2015-04-03 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2016-03-23 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2017-07-29 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2017-09-24 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2018-03-03 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2018-07-12 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2018-07-18 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2018-07-21 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2018-07-26 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2018-07-28 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2019-02-22 | 6 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2019-02-23 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2019-04-15 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2019-04-18 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2019-07-08 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2019-07-14 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Parikia outskirts (low) | 2019-07-15 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2015-03-27 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2015-04-07 | 8 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2016-03-20 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2016-04-01 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2016-07-21 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2016-07-30 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2017-03-26 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2018-03-04 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2018-05-16 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Paros airport (medium) | 2018-05-26 | 3 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2015-07-22 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2017-03-24 | 7 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2017-03-26 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2017-07-10 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2018-05-24 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2018-07-16 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2018-10-07 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2019-02-28 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2019-04-16 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Petaloudes (Valley of Butterflies) (medium) | 2019-07-25 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Pounda (medium) | 2017-03-17 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Pounda (medium) | 2018-02-27 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Pounda (medium) | 2018-05-21 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Pounda (medium) | 2018-07-16 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Pounda (medium) | 2018-10-07 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Pounda (medium) | 2019-03-01 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Prodromos (medium) | 2017-04-12 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Prodromos (medium) | 2017-04-14 | 7 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Prodromos (medium) | 2018-05-20 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Prodromos (medium) | 2018-05-21 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Psychopiana (medium) | 2016-03-25 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Psychopiana (medium) | 2017-04-10 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Psychopiana (medium) | 2018-03-01 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Psychopiana (medium) | 2019-02-24 | 1 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Psychopiana (medium) | 2019-02-25 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Psychopiana (medium) | 2019-04-18 | 11 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
| Santa Maria (medium) | 2017-04-14 | 2 | sampled: mostly beach/coast/people/food or repeated views; not inspected in depth |
