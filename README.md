# HMS St Herbert

An isometric flip-screen spaceship adventure starring Archie and Holly, in the spirit of Alien 8 (Ultimate Play the Game) and in the style of Haunted Mansion.

The crew of HMS St Herbert are cryogenically frozen at -196 °C and slowly thawing. Explore the ship, find spare parts, and repair all 5 computers, 4 electronics subsystems and 4 broken robots. Then get to the Bridge and engage hyperspace before the crew thaw out!

## Play

    cd HMS-St-Herbert
    python3 -m pip install pygame-ce numpy
    python3 game.py

The game is drawn at 1280 x 800 and the window can be resized. --fullscreen fills the screen.

On the Zen Station (ZENSTATION=1, or --fullscreen) the 1280 x 800 picture fills the TV, scaled with its aspect ratio kept and black bars at the sides of a 16:9 set.

## Controls

- Left / Right (or A / D): turn a quarter turn. Up / Down (or W / S): walk forwards / backwards.
- V: switch to direct isometric movement, where the arrows / WASD move in the screen direction. Press V again to switch back.
- Space or E: pick up a part, fit it into a computer or electronics unit, repair a robot, drop a carried part, or engage the Hyperspace Helm.
- You can carry up to 3 parts: Circuit Board, Fusion Cell, Spanner, Optical Core, Cryo Coolant Canister and Hyperspace Nav Chip.
- Tab: swap between Archie and Holly. M: ship map, which marks every computer, electronics unit and robot as offline or online, even in rooms you have not explored yet. P: pause. Esc: pause / title screen. N: sound on / off.

## Controller

An Xbox or PlayStation controller works throughout, including the title screen, pause, ship map, high-score name entry, victory and game-over screens.

- Left stick or D-pad: turn and walk, the same way as the arrow keys. In direct isometric movement they move in the screen direction.
- A and the right trigger (RT): walk forwards.
- X: pick up a part, fit it, repair a robot, drop a carried part, or engage the Hyperspace Helm.
- Y: ship map.
- LB or RB: swap between Archie and Holly.
- Start: pause and resume.
- B: back (closes the map, pauses, or returns to the title screen from pause).
- Title screen: Left / Right chooses Archie or Holly, A or Start begins.
- High-score name: Up / Down changes the letter, Left / Right moves along the name, A saves, X deletes, B skips.
- Hold Back (Share on PlayStation) for a second to leave the game and return to the Zen Station launcher.

When a controller is connected, or ZENSTATION=1, the title screen, bottom bar, pause screen, map and interaction prompts show controller buttons instead of keys. The keyboard controls keep working.

## High scores

High scores are saved in ~/.hms_st_herbert/scores.json, outside the game folder, so updating the game never clashes with them.

## The ship

42 rooms laid out as a starship: the Bridge at the bow, the Sensor Dome, Astrogation and the Captain's Ready Room, the wide midships with the Port and Starboard Cryo Chambers and airlocks, the Computer Core, Comms, Medbay, Crew Quarters, Galley and Cargo Bay, narrow Jefferies tubes and maintenance conduits, a waist, and aft the twin nacelles, Reactor Core, Main Engineering, Robotics Bay, the Hyperspace Drive Chamber and Pod Bay Doors.

- The cryo countdown shows the crew temperature and the time left. Repairing the Cryo Life-Support Computer slows the thaw.
- You have 5 hearts. Aliens (conduit crabs, jelly-spores and star-gremlins) and sparking floor conduits cost a heart. The Medbay restores your hearts.
- The repaired Spine Robot unlocks the sealed bulkhead between Main Engineering and the Robotics Bay. Repaired robots patrol and calm nearby aliens.
- Sparking conduits stop sparking once the related electronics are repaired.

## Files

- game.py: game loop, rendering, HUD, map, title and victory screens
- ship.py: deck plan, scenery placement and validation
- scenery.py: procedural isometric scenery (bunks, mess tables, tanks, plasma coils, deck markings)
- audio.py: procedural sound effects and ambience
- pads.py, screenfit.py: controller support and TV scaling, shared with Haunted Mansion
- tools/selftest.py: headless checks (including a synthetic controller) and screenshots
- tools/cut_sprites.py: chroma-keys the painted sprite art

Anderson Family - Gaming Creations
© 2026 - Made in England
