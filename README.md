<img src="logo.png" alt="Pioneer Tracker logo: a dizzy gear" width="128">

# Pioneer Tracker

A small see-through window on top of Satisfactory that reads your save and tells you what to do next.

*Fan-made. Not made or endorsed by Coffee Stain Studios.*

**This is an early test version.** It has only been tried on one PC (Windows 11, Steam) so far. If something looks wrong, please open an issue.

| Now | Ask | Routes |
|---|---|---|
| ![Now](pictures/now.png) | ![Ask](pictures/ask.png) | ![Routes](pictures/routes.png) |

| Map | Flow | Layout |
|---|---|---|
| ![Map](pictures/map.png) | ![Flow](pictures/flow.png) | ![Layout](pictures/layout.png) |

| My factories | Coupons | Small map |
|---|---|---|
| ![My factories](pictures/factories.png) | ![Coupons](pictures/coupons.png) | ![Small map](pictures/small.png) |

| Factory plan | Hard drives | Play together |
|---|---|---|
| ![Factory plan](pictures/factory.png) | ![Hard drives](pictures/drives.png) | ![Play together](pictures/together.png) |

## What it does

Four tabs: **NOW** (your next stop, what your phase still needs, what you can unlock), **FIND** (routes, map, places to build), **FACTORY** (plan, power, your factories, build list) and **PROGRESS** (Space Elevator, milestones, MAM, hard drives, coupons). On top is a box where you can ask something. Playing together and the settings are the small buttons in the corner.

- **Ask:** type "closest caterium", "where are my copper sheets", "how do I make a computer" or "what can I research now". It answers from your save, on your own PC, without AI or internet. Typing mistakes are fine. The questions are in English, item names also work in your language.
- **Progress:** what you have and still need for every Space Elevator phase, HUB tier and MAM tree, down to the basic parts. Click an item to count with a special recipe you unlocked. The **build list** under FACTORY adds up the parts for anything the build gun can make: tractors, trucks, trains, drones, belts, walls and more.
- **Power:** warns you before the breaker trips and when generators run low on fuel, and suggests a fix. The **POWER** page plans ahead: choose what you want to add (a train line, foundries, machines with Somersloops) and it shows the power that takes and the best ways to get it, from where you are and with what you have. The pop-ups can be switched off.
- **Factory:** choose a part and how many a minute, and it lists the machines, raw material and power that takes, with the costs of your world. The parts to build it all are under MACHINES, and under GENERATORS are the ways to power it with the parts for each. It counts the machines you already have for it. For every ore it shows the closest free nodes, or you choose which kind of node and how many. It shows the most you can make with them, also with Miners at 250%. **How to connect them** shows the belts, splitters, mergers and pipes, and it can count with Somersloops.
- **Drives:** which hard drive recipe to pick, and which ones are worth looking for.
- **Map:** the world map in natural colours (or as in the game, you choose under **settings** (the gear)), with your buildings, your miners, free nodes, the nodes you already use (with a tick), loot that is still out there and your route on it. Drag to move, scroll to zoom.
- **Flow:** your factory plan as a drawing: which machine feeds which, with what and how much. It can draw the factory you have now too.
- **Layout:** a floor plan with the real sizes on foundations. Drag the rows where you want them, turn them, or add a building.
- **My factories:** every group of machines you built, what it makes, what it has left over and what it is short of.
- **Coupons:** what you can put in the AWESOME Sink without missing it later, and what to buy first in the shop. **BUILD IT** makes a line for the points you want: add machines and ores yourself, or let it choose the parts. The coupon calculator shows how many coupons that gives.
- **Routes:** a trip past the loot you want (Somersloops, Mercer Spheres, slugs, crash pods, parts), based on distance, monsters, gas, and how much fits in your inventory. No stop disappears when your pockets fill up: the list says where to empty them before you go on. Without picking anything, it suggests a trip for what you need most now. It also shows crash pods on the way, what to pack for them, and what else lies around each stop (parts you need come first), and copies the coordinates. Press **Got it** when you picked a stop up and it counts right away, or **Skip** to leave it. Without pressing anything, it sees after your next save what you took. After the last stop it plans the next part by itself, and it says so when nothing is left in reach. A small map can stay open with the way there.
- **Multiplayer:** give a friend a code and they see your world and your route in their own tracker, from where they stand. What one of you takes is gone from the route of the other, and the route can count the free slots of both bags. You can share your factory plan too, and add the plan of your friend to yours.
- **Build spots:** the best free nodes for oil, coal, geysers and every ore, by distance and amount. Coal next to water comes first. Worlds with changed nodes work too. It also has 10 places for a main base, sorted by popular, scenic, resources or distance.

Worlds with other Game Modes work too: the costs of the Space Elevator, the recipes and the power are read from your save.

It updates after every save, autosaves included.

## Install

1. Download `PioneerTracker.zip` from the [Releases](../../releases) page.
2. Right-click it, choose **Extract All**, and put the folder anywhere you like.
3. Open `PioneerTracker.exe`.

Windows may say "Windows protected your PC", because the program is not signed (that costs money). Click **More info**, then **Run anyway**. If you would rather not trust a download, you can run it from the code, see below.

To remove it, delete the folder and `%LOCALAPPDATA%\PioneerTracker` (your settings).

## Use

- Start it before or after the game. It follows the world you are playing.
- **F8** opens or closes it, when Steam starts it with the game (see below). **F9** shows or hides it. **Shift+F9** makes it a small strip. **F10** is the same as **Got it**: it counts the stop as picked up and goes to the next one. Under **settings** (the gear) you can choose any other key, also with Ctrl, Alt or Shift, and a separate one to open and to close.
- While you walk around, the mouse goes straight through it. Open your inventory or a menu to click it.
- Drag the top to move it, drag any edge to resize it. **settings** (the gear) changes colours, text size, keys, language and how see-through it is.
- **Languages:** English, French, German, Spanish, Italian, Portuguese, Dutch, Polish, Czech, Russian, Ukrainian, Turkish, Hungarian, Romanian, Bulgarian, Norwegian, Swedish, Danish, Finnish, Slovak, Croatian, Serbian, Greek, Catalan, Estonian, Latvian, Lithuanian, Afrikaans, Esperanto, Arabic, Persian, Hebrew, Hindi, Thai, Indonesian, Vietnamese, Japanese, Korean, Chinese, Luxembourgish, Maltese and Cornish, and the game's two joke Englishes (Shakespeare and plain English). The texts are in the folder `lang`, one file for each language, corrections are welcome.

### Open it together with the game (Steam)

In Steam, right-click Satisfactory, then **Properties**, and put this in **Launch Options**, with your own path:

```
"C:\your folder\PioneerTracker\PioneerTracker.exe" --steam %command%
```

The tracker then opens when a world loads and closes when you leave it. Before you move or delete the tracker, empty the Launch Options again, or the game will not start.

## Good to know

- **Your saves are only read.** The one exception is the button **ADD STOPS TO MY MAP**: it writes a separate copy of your save with map markers in it and leaves the original alone. That button is experimental.
- The map and the pictures of the items are not in the download. The tracker reads them once from the game files on your PC and changes nothing there. The first time, it paints the map in the background, that takes a minute or two.
- It does not touch the running game. It goes online for two things only, and both are off until you turn them on: **Play together** and **Update by itself**. The buttons under **settings** (the gear) for a new version and for reporting a problem only open a page in your browser.
- If something goes wrong, it is written to `errors.txt` in `%LOCALAPPDATA%\PioneerTracker`. It stays on your PC, without your user name. You can copy it under **settings** (the gear) and paste it in your report.
- The save file is on the PC of the host. A friend who joins sees the world too with **Play together** (under MULTIPLAYER): the host presses **Share this world** and gives the code to the friend, who copies it and presses **Join with the code you copied**. Whoever has the code can read that world, so give it only to friends. The save is locked with the code on your PC (AES-256) before it goes to a small server (the code of it is in `server/`), which cannot read it and forgets it after 7 days or when you press **Stop sharing**. When the tracker starts together with the game (see above), your world goes on being shared while you play, also with the window closed. Otherwise keep the window open.
- It shows on top of the game in windowed and borderless mode. In Fullscreen it tries to; if you do not see it there, use borderless.
- Windows only.

## Run it from the code

With Python 3.13 on Windows, no extra packages needed:

```
pythonw tracker.pyw
```

`python tests/test_tracker.py` runs the tests, `build.ps1` makes the zip. What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

## Credits and license

- Base places come from guides by [GamersDecide](https://gamersdecide.com/articles/satisfactory-best-starting-locations), [TheGamer](https://www.thegamer.com/satisfactory-map-best-locations-ranked/) and [BisectHosting](https://www.bisecthosting.com/blog/satisfactory-best-base-locations-update-1-0), and from players on Steam.
- Loot and node positions come from [sat_sav_parse](https://github.com/GreyHak/sat_sav_parse) by GreyHak (GPL-3.0).
- Recipes, costs and prices come from the documentation files that ship with the game.
- The order of the MAM research comes from [Archipelago](https://github.com/ArchipelagoMW/Archipelago) (MIT, Copyright (c) 2017 LLCoolDave, 2025 Berserker66, 2022 CaitSith2, 2021 LegendaryLinux).
- Where the water is was worked out with [SatisfactoryMapRenderer](https://github.com/Tunefish92/SatisfactoryMapRenderer) (MIT, Copyright (c) 2026 Tunefish). The map itself belongs to Coffee Stain Studios.
- The unpacker for the map and the pictures follows [oozextract](https://github.com/lvlvllvlvllvlvl/oozextract) (MIT), which comes from [ooz](https://github.com/powzix/ooz) by powzix.
- How players rate the hard drive recipes comes from a list by [Dexerto](https://www.dexerto.com/), which follows a ranking on Reddit.
- License: [GPL-3.0](LICENSE).
