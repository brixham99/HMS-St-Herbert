# HMS St Herbert

An isometric flip-screen spaceship adventure starring Archie and Holly, in the spirit of Alien 8 (Ultimate Play the Game) and in the style of Haunted Mansion.

The crew of HMS St Herbert are cryogenically frozen at -196 °C and slowly thawing. Explore the ship, find spare parts, and repair all 5 computers, 4 electronics subsystems and 4 broken robots. Then get to the Bridge and engage hyperspace before the crew thaw out!

## Play

    cd HMS-St-Herbert
    python3 -m pip install pygame-ce numpy
    python3 game.py

The game is drawn at 1280 x 800 and the window can be resized. --fullscreen fills the screen.

## Controls

- Left / Right (or A / D): turn a quarter turn. Up / Down (or W / S): walk forwards / backwards.
- V: switch to direct isometric movement, where the arrows / WASD move in the screen direction. Press V again to switch back.
- Space or E: pick up a part, fit it into a computer or electronics unit, repair a robot, drop a carried part, or engage the Hyperspace Helm.
- You can carry up to 3 parts: Circuit Board, Fusion Cell, Spanner, Optical Core, Cryo Coolant Canister and Hyperspace Nav Chip.
- Tab: swap between Archie and Holly. M: ship map, which marks every computer, electronics unit and robot as offline or online, even in rooms you have not explored yet. P: pause. Esc: pause / title screen. N: sound on / off.

## The ship

41 rooms laid out as a starship: the Bridge at the bow, the Sensor Dome, Astrogation and the Captain's Ready Room, the wide midships with the Port and Starboard Cryo Chambers and airlocks, the Computer Core, Comms, Medbay, Crew Quarters, Galley and Cargo Bay, narrow Jefferies tubes and maintenance conduits, a waist, and aft the twin nacelles, Reactor Core, Main Engineering, Robotics Bay and the Hyperspace Drive Chamber.

- The cryo countdown shows the crew temperature and the time left. Repairing the Cryo Life-Support Computer slows the thaw.
- You have 5 hearts. Aliens (conduit crabs, jelly-spores and star-gremlins) and sparking floor conduits cost a heart. The Medbay restores your hearts.
- The repaired Spine Robot unlocks the sealed bulkhead between Main Engineering and the Robotics Bay. Repaired robots patrol and calm nearby aliens.
- Sparking conduits stop sparking once the related electronics are repaired.

## Files

- game.py: game loop, rendering, HUD, map, title and victory screens
- ship.py: deck plan, scenery placement and validation
- scenery.py: procedural isometric scenery (bunks, mess tables, tanks, plasma coils, deck markings)
- audio.py: procedural sound effects and ambience
- tools/selftest.py: headless checks and screenshots
- tools/cut_sprites.py: chroma-keys the painted sprite art

Anderson Family - Gaming Creations
© 2026 - Made in England
