# Fallout NVSE Tweaks

Experimental ARM64 build for GOG Fallout New Vegas 1.4.0.525 using the 0.10.4 Android port and xNVSE 6.4.9. This app has a separate package ID. Use a copy of your game folder and a separate save, since the selected folder is shared with any other app pointed at it.

Install the matching kNVSE version 37 and lStewieAl's Tweaks 10.00 DLLs in Data/NVSE/Plugins. Enable xNVSE and the combined test option in Mods. If the DLLs are absent or differ from the tested versions the app falls back to the core. The test can create a missing Stewie INI and the plugin can populate it. Disable the combined option if startup fails.

The source archives contain statically translated C for these two plugins. The original DLLs remain required on the device. Credit goes to the [kNVSE authors](https://github.com/korri123/kNVSE) and [lStewieAl](https://www.nexusmods.com/newvegas/mods/66347). No arbitrary DLL loading is supported. The original three actor and animation hooks remain connected. Host tests verified command lookup and synthetic actor and animation cases. Full mod behavior and device stability remain unverified.

## Optional Stewie settings

Close the game and edit the existing keys under `[Tweaks]` in `Data/NVSE/Plugins/nvse_stewie_tweaks.ini`. Set a value to 1 to enable it or 0 to disable it, then restart. This build preserves the settings already in the selected folder.

| Key | Effect |
| --- | --- |
| bSkipIntroVideo | Skip the main menu video once loading finishes |
| bInstantContinueButton | Skip the confirmation prompt when choosing Continue |
| bFasterSaveMenuClose | Remove the three-second menu delay after saving |
| bFasterHackingTransition | Shorten the in-game terminal success delay from three seconds to half a second |
| bDecreasedDialogueClickDelay | Shorten the dialogue click delay from 500 to 256 ms |
| bNoSkipDialog | Prevent clicking to skip NPC dialogue |
| bKeepPipboyLightOnCellChange | Keep the Pip-Boy light on when entering an exterior cell |

The translator checks for specific changes made by Stewie 10.00. Unknown edits fall back to the original compiled behavior. Other INI options are unverified.
