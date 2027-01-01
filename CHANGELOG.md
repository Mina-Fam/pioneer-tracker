# Changes

## 0.1.47

- ROUTES: loot you mark as picked up counts at once, for the route and for a new one. Before, the numbers waited for your next save. A stop you skip does not count as picked up.
- ROUTES: after the last stop the next part is planned right away, without waiting for a save. It also keeps in mind what you just picked up.
- ROUTES: when nothing is left in reach, the route is done. Before, it kept asking you to empty your pockets, even when they were empty.
- ROUTES: "Got it" is now always next to "Skip" on the next stop, not only when you play with friends.
- Fixed: planning the next part of a route could open the answer box and show an error.

## 0.1.46

- A new, calmer layout. Instead of a long menu there are four tabs: NOW, FIND, FACTORY and PROGRESS. Everything from before is still there, one click deeper.
- A box to ask something: "closest caterium", "where are my copper sheets", "how do I make a computer", "what can I research now". It answers from your save, without AI or internet.
- ROUTES: the next stop is one big card. All stops, the options and older routes open with a click.
- Long explanations and lists are folded away until you click them.

## 0.1.45

- MAP: nodes that already have a miner or a pump are on the map too, with a tick. Before, only free nodes were there.

## 0.1.44

- ROUTES: a route never loses a stop anymore because your pockets are filling up. Every stop stays on the list, and the list says where to empty your pockets before you go on. After a save only the order can change, when that is a lot shorter.

## 0.1.43

- MULTIPLAYER: a world you share goes on being shared while you play, also when you close the window. This needs the tracker to start together with the game (see the README). Without that, the page tells you to keep the window open.

## 0.1.42

- New page **MULTIPLAYER** with everything for playing together: the code, who is connected, the route of your friend and your bags together. Play together was under ROUTES before.
- MULTIPLAYER: **Share my factory plan** shows your friend which parts you plan and how many a minute. They can add it to their own plan with one click.
- A save that cannot be read, from a very old version of the game for example, no longer keeps the window on "Reading save..." forever. It goes on with the save before that one, and without any it shows where to put the code of a friend.

## 0.1.41

- ROUTES: the note about the wreckage at crash sites is gone again, it was too much.

## 0.1.40

- ROUTES: **Our bags together** counts the free slots of everybody in the world, so the route holds more when you play with a friend. It turns on by itself the first time you use Play together.
- ROUTES: at a crash site it reminds you to take the wreckage apart too, after you opened the pod. That gives a few more parts.

## 0.1.39

- **Play together**, under ROUTES. Press Share this world, give your friend the code, and their tracker shows your world too, with their own position and their own pockets. It follows every save of the game.
- You see each other's route and can take the same one with one click. Press Got it at a stop and it is gone from both lists, without waiting for a save. A wrong click heals with the next save.
- It is off until you press Share. The save and the route are locked on your PC with the code before they go over the internet, so the server in between cannot read them. It forgets them after 7 days, or at once when you press Stop sharing.
- ROUTES: a stop is done as soon as you have what you picked, also when other things are still lying there.
- **Update by itself**, under CUSTOMIZE, ABOUT. Off until you turn it on. It gets new versions from GitHub, checks the file and starts it the next time you open the tracker.

## 0.1.38

- Ready for the mod Pioneer GPS, which comes out later, on the same PC. MAP shows where you are right now, your way, the next stop and the friends who share with you. Loot disappears as soon as it is taken in the game, without a save.
- Your route goes to the mod by itself, so the line in the game leads you from stop to stop.
- Nothing goes online: the two programs only leave each other a small file on your PC. Without the mod nothing changes.
- MAP has a new look: sand, forests, cliffs and deep water in natural colours. It is painted once from your own game, that takes a minute or two in the background. The old look is still there: CUSTOMIZE, THE MAP.
- MAP: the picture has the full detail of the map in the game.
- COUPONS: the first three coupons cost 500 points each, not 1,000.

## 0.1.37

- ROUTES change while you play. After every save the route looks at where you are and at the slots you have left, and plans the rest again when that is better.
- ROUTES: when your pockets are full it sends you to the closest storage. Empty them and save, then the route goes on from there, maybe in another direction.
- ROUTES: everything that lies at a stop counts for your slots, not only what you asked for. You can turn that off.
- ROUTES know about height. Cliffs and high spots cost more, less with a jetpack or with ramps. It says how much Concrete the ramps take.
- ROUTES: stops that are far away for very little are left out.
- FLOW, My factory now: your real belts with their real Mk., and every box where it stands on the map. It says which belt holds a machine back, which machine has no recipe and what does not come in on a belt.
- In a world with more players it now looks at your own pockets and position.

## 0.1.36

- ROUTES: the buttons of a stop stay next to it when they fit, and only take a line of their own when they do not.
- FLOW and LAYOUT: the button to the factory page now says FACTORY.
- New pictures on the front page, with the new pages.

## 0.1.35

- New page: MAP. The world map with your buildings, free nodes, loot that is still out there and your route. The map comes from your own game files, not from the download.
- New page: FLOW. Your factory plan as a drawing: boxes with pictures and the belts between them. It can draw the factory you have now too.
- New page: LAYOUT. A floor plan with the real sizes on foundations. Drag the rows, turn them, or add a building.
- New page: MY FACTORIES. Every group of machines you built, what it makes, what is left over and what it is short of. You can give each one a name.
- COUPONS, BUILD IT: say how many points a minute you want and get the whole line for it, or add machines and ores yourself. With a calculator for the coupons you get.
- FACTORY can start from what you already built, and plans what you are short of.
- ROUTES: the stop you are going to is marked at the top, based on where you are in your last save. Stops you already did go away by themselves.
- ROUTES: a small map with a line to your next stop. F10 goes to the next stop, you can change the key under Customize.
- ROUTES: say how many of each thing you want to pick up. The suggestion fills in what you need.
- DRIVES: better picks. It looks at your save and at how players rate the recipes, says why, and which one to leave for later.
- POWER counts the machines of your factory plan as well.
- Fixed: in other languages the name of an item could stay half in English.
- Fixed: the corners for resizing no longer lie over the last line.

## 0.1.34

- BUILDING, MACHINES: the Somersloops for your factory are in the parts list too.
- Somersloops that are already in the right machines no longer count as still needed.

## 0.1.33

- New page under BUILDING: GENERATORS. It shows how much power your factory needs, the ways to get it, and for each one the parts to build it: what you have and what is still missing.
- The FACTORY button under BUILDING is now called MACHINES, so the name no longer stands there twice.
- POWER shows the power for your factory as well, with a button to its parts. FACTORY has a button to the generators.
- Biomass Burners are only for the start: once coal, fuel, geysers or uranium is unlocked, the power advice no longer adds burners. It plans enough to replace them and says when you can take them down.
- The Alien Power Augmenter is in it: as a way to get power, with its parts, and its power is counted when you have one.
- POWER, What do you want to add: pumps, portals, fluid stations, the elevator, jump pads and lights are in the list too.
- New page under BUILDING: BUILD LIST. Pick anything the build gun can make, from tractors, trucks, trains and drones to belts, walls and signs, and see the parts for all of it. For vehicles it says how much fuel they burn.
- POWER, What do you want to add: a button for a truck route, next to the one for a train line.
- POWER also knows better fuels for Fuel Generators now: Turbofuel, Rocket Fuel and Ionized Fuel, once you can make them, with the machines and materials for it.
- TIERS starts with the HUB Upgrades of a new world, as Tier 0.
- Fixed: in a world where recipes cost more or less, POWER counted the oil for Fuel Generators with the normal amount.
- Fixed: with No Fuel switched on, generators without fuel were counted as running. That setting is only for vehicles.
- Fixed: a big generator on a power line of its own no longer hides the line your machines are on.
- Fixed: a world where every phase is finished was shown as if it was still at Phase 1.
- Fixed: in some languages a list of machines or a height stayed half in English.
- ROUTES: change the suggested route or start from zero, and go back to the suggestion whenever you want.
- New languages: Luxembourgish, Maltese, Cornish, and the two joke Englishes the game has: Shakespeare and plain English. Three that the game itself never translated are gone from the list.
- The long LANGUAGES list is folded: it shows the language you use, and a click opens the rest.
- Every world keeps its own plan now: factory, nodes, power, loot, recipes and generators. Before, only the route was kept for each world.
- Customize, What to show: switching off the Power bar also hides FIX and the lines about fuel. They stay on the POWER page.
- Another warning sound for power: short beeps.

## 0.1.32

- BEST PLACE TO BUILD IT closes the opened FIX, so you see the places right away.
- That button now opens the places for the first thing FIX suggests, not always oil.
- Its own sounds instead of the Windows ones: a level-up tune when something is done, a hum that dies when there is trouble with power. No sound anymore when it only just opened.
- On POWER, long lines no longer run off the edge next to a Copy button.
- POWER has a button for 10 less, and FACTORY can change the number of nodes by 10.
- WELCOME in the SECTION list is now called ABOUT and stands at the bottom. Only the very first start shows that page by itself.

## 0.1.31

- FACTORY, How to connect them: liquids are in it now. How many pipes and which Mk., when a pump is needed, and to let the pipes fill up first.
- When one belt or pipe is too slow, it says to feed the row from both ends.
- FIX also shows what runs by itself when fuelling your generators is enough for now: coal, oil, geysers and uranium, and what is not unlocked yet.
- FIX no longer stops halfway when parts for a generator are missing.
- When you already have Solid Biofuel in store, it says so, instead of telling you to make more.
- Customize, KEYS: the button no longer jumps to the left while it waits for your new key.
- The SECTION list has WELCOME at the top and a new order: Building, Factory, Power, Routes, Drives, Coupons.

## 0.1.30

- New languages: Arabic, Persian, Hebrew, Hindi, Thai, Latvian, Lithuanian and Esperanto. That makes 43 with English.
- Arabic, Persian and Hebrew are shown from right to left.
- The FIX line at the top is translated properly in every language.

## 0.1.29

- FACTORY knows how much ore there really is: it shows what 1 node gives, and you choose how many nodes to use, never more than are free. Purity and nodes are read from your own world.
- FACTORY shows the most you can make with those nodes and which ore runs out first. One click sets the plan to that.
- FACTORY can count with Miners at 250% with Power Shards, and says how many shards that takes. Your best belt or pipe is the limit.
- The parts to build your factory have their own page: BUILDING, FACTORY. Click a machine to see what it takes.
- New languages: Catalan, Afrikaans and Estonian.
- Machine names behind an arrow are translated.
- In the line about Solid Biofuel, a number stays on the same line as its name.

## 0.1.28

- New languages: Swedish, Danish, Greek, Indonesian, Croatian, Slovak and Serbian (Latin and Cyrillic).
- Long names go on a second line, so the price or points beside them always fit.

## 0.1.27

- New languages: Hungarian, Romanian, Bulgarian, Norwegian, Finnish and Vietnamese.
- Fixed in every language: in POWER, "2 Coal Generators + 1 Water Extractor" was only half translated.

## 0.1.26

- New languages: Dutch, Polish, Russian, Ukrainian, Turkish, Czech, Japanese and Korean.
- European Portuguese is written anew, it was too close to Brazilian Portuguese.
- Sentences in Japanese and Chinese end the way they should.
- PHASE in headings is translated in every language.

## 0.1.25

- FACTORY shows the closest free nodes for every ore, with coordinates, and counts the miners for those. You can also count with impure, normal or pure nodes.
- FACTORY explains how to connect the machines: how many splitters and mergers, where they go, which belt is fast enough and where the parts go next.
- FACTORY counts with Somersloops, for each kind of machine you want them in.
- BASIC CRAFTS is shorter: it shows what you still miss. Ingots, ore and what you have enough of are folded away, and the buttons are bigger.
- FACTORY can plan ingots and parts you have not unlocked yet.
- Any key can open, close and hide the tracker, also with Ctrl, Alt or Shift: click the key under Customize and press the new one.
- ROUTES suggests a route when nothing is picked: the parts you are short of now, plus Somersloops, Mercer Spheres and crash pods.
- The choices under SECTION are centered.
- The translations use the names of the game itself for machines, and Traditional Chinese has the right characters.
- Fixed: FACTORY stopped with an error when a building part costs nothing in your world.

## 0.1.24

- F8 now opens and closes the tracker, and F9 shows and hides it. Opening and closing can have a key each, under Customize.
- New languages: Portuguese and Chinese (Simplified and Traditional).

## 0.1.23

- New: FACTORY. Choose a part and how many a minute, and it lists the machines, raw material, power and building parts that takes, with the costs of your world.
- FACTORY also counts the machines you already have for it, and can send the rest to the POWER page.
- New: other languages, under Customize. French, German, Spanish and Italian are translated completely. For the other languages of the game, the names of items and buildings are.
- New: a welcome page when you open the tracker for the first time.
- Look is now called Customize, and the buttons at the top are the ones every window has: minimize, size and close.
- New: F7 opens and closes the tracker, when Steam starts it with the game. Both keys can be changed under Customize.
- When the save is more than 5 minutes old, the top line says how old.
- Opens in the corner of the game when the game plays in a window, and goes back in front when the game covers it in Fullscreen.
- Fluids in worlds with other recipe costs are no longer rounded up to whole cubic metres.
- Worlds with No Power: no power warnings, and POWER says that none is needed.
- Worlds with No Build Cost: power suggestions no longer ask for parts.
- Worlds with No Unlock Cost: milestones and research no longer ask for parts.
- Worlds with No Fuel: generators are never called out of fuel.
- Hover anywhere left of the buttons, not only on the word Saved, to see how old the save is.
- The Somersloop line shows the power that machines take in your world.

## 0.1.22

- New: POWER. Choose what you want to add, like a train line, foundries or machines with Somersloops, and it says how much power that takes and the best ways to get it.
- Power suggestions look at where you are, the generators you have, what you unlocked and the parts you have. First comes what you can do now, with the coordinates of the closest coal next to water, oil or geyser.
- Power pop-ups and sounds can be switched off, under POWER or Look.

## 0.1.21

- The power message says machines are idle, instead of that they have nothing to do.
- Routes: everything in the Also here list shows its exact coordinates.
- Build spots: coal next to water comes first, sorted by how much coal there is in total, and every coal spot says how far the water is.

## 0.1.20

- Settings are checked when they are read. A damaged settings file no longer stops the program, and saving can no longer damage it.
- When something goes wrong it is kept in `errors.txt` on your PC, without your user name. **Look** has a button to copy it.
- The version is shown under **Look** and in the properties of the program, with buttons to look for a new version and to report a problem.
- The code has tests that run on GitHub.

## 0.1.19

- Routes: every stop has a list of what else lies around it. Green is of use now, blue is for something still locked, and Take it adds it to the stop. Costs of the Space Elevator, recipes and power now follow the Game Modes of your world, and the MAM research that is open is read from your save.

## 0.1.18

- Items on conveyors are counted. Routes: choose the crash pods on the way one by one, and add a stop to pick up the parts they need. Every place has its own Copy button.

## 0.1.17

- Routes: every stop, crash pod and build spot has its own Copy button for the coordinates. Crash pods on the way can be switched off.

## 0.1.16

- The Somersloop plan is now on every phase, tier and MAM page, not only Phase 2.

## 0.1.15

- New under ROUTES, Build spots: WHERE TO BUILD A BASE shows ten places for a main base, sorted by best, popular, scenic, resources or closest.

## 0.1.14

- New under ROUTES: Build spots shows the best free nodes for oil, coal, geysers and every ore, by distance and amount, also in worlds with changed nodes. My route shows crash pods on the way and what to pack for them. Coordinates can be copied.

## 0.1.13

- New under ROUTES, My route: COPY COORDS puts the coordinates of all stops on your clipboard.

## 0.1.12

- Fixed: parts put into a milestone that is not finished were not counted. When all parts are in, it tells you to launch it at the HUB.

## 0.1.11

- The almost full power warning stays orange for one minute, then the bar is green again with the normal numbers. It comes back when it gets worse.

## 0.1.10

- The overload warning only counts machines that have work. After 5 minutes with nothing to do, a machine is left out. If the breaker tripped but there is enough power, it tells you to pull the lever.

## 0.1.9

- Messages about finished parts are green with the normal sound, also while the power is off.

## 0.1.8

- When Biomass Burners are empty, it says how much Solid Biofuel you can make from what you have.

## 0.1.7

- Somersloops in Foundries, Smelters, Constructors and Manufacturers now count, also on the tier pages. Several machines on one recipe: their average is used.

## 0.1.6

- Parts in the Dimensional Depot now count. The MAM page sees your Object Scanner. The DRIVES page no longer counts parts you already sent up the Space Elevator.

## 0.1.5

- Parts you already put into a milestone in the HUB now count. A milestone you only picked or partly paid is no longer shown as finished.

## 0.1.4

- Phase 2 shows coal and iron ore only once.

## 0.1.3

- New: click an item and pick which recipe to count with. It shows the special recipes you unlocked and can make now, and uses the normal one until you pick. Phase 2 now also counts Stators and the iron ore for steel.

## 0.1.2

- Fixes the tracker getting stuck on an old save: saves of some sizes could not be read.

## 0.1.1

- New logo. Nothing else changed.

## 0.1.0

- First test version.
