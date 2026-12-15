# Fallout NVSE Extended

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

## Extended build

The Android build now also checks the kNVSE animation timing option
`bFixReloadStartAllowReloadTweak` and uses Stewie's null-safe animation check.
The list below lists additional Stewie settings with compiled alternatives.
Set the existing key under `[Tweaks]` to 1, close the editor and restart.
Leave other settings as they are. Different apps using the same game folder
will share settings and saves. No INI changes are required to start.

Local tests check which compiled paths the DLL selects. Actual effects on
gameplay and interactions with other mods still require device tests.

The log records each matched option as `Stewie selected` and gives a total
out of 74. That means the DLL requested the matching change during startup.
It cannot confirm you reached the affected screen or gameplay situation.

Leave `bRestore2Hotkey` off. It terminated a local startup test and is
outside the supported list.

### Examples to test

| Key | What to check |
| --- | --- |
| `bContainerTakeAllDoesntCloseMenu` | Take All leaves the container open |
| `bTakeAllInCompanionContainers` | Companion inventory shows Take All |
| `bSortUnavailableRadiosToBottom` | Inactive stations appear below available ones |
| `bJumpWhileOverencumbered` | Jumping works above the carry limit |
| `bShowSneakLabelWhileStanding` | The sneak indicator stays visible when standing |

### All 67 additional keys

- `bAllowActivateWhileAnimPlays`
- `bAllowAidAtMaxHealth`
- `bAllowDuplicateControlBinds`
- `bAllowPickpocketIfAlreadyCaught`
- `bAllowVATSWhileAnimsPlay`
- `bAmmoLabelUseLongName`
- `bCharacterRadiation`
- `bContainerTakeAllDoesntCloseMenu`
- `bControllerBackButtonDoesntClosePipBoy`
- `bCripplingDoesntDisarm`
- `bCritChanceIgnoresFireRate`
- `bDebugLockpickMenu`
- `bDetachedBeams`
- `bDisableCombatMusic`
- `bDisableCompassEdgeAlpha`
- `bDisableExplosionInFaceIMOD`
- `bDisableGrenadeIndicator`
- `bDisableInventoryRightClickDrop`
- `bDontOpenDoorsAfterLockpick`
- `bDontSetQuestWhenCompletingObjectives`
- `bDontSetQuestWhenObjectivesAdded`
- `bEquipBrokenItems`
- `bExplosionKnockdownAvoidanceUsesStrength`
- `bFastTravelOverencumbered`
- `bFastTravelWithEnemiesNearby`
- `bHackTerminalsWithoutSkill`
- `bHideAmmoLabel`
- `bHideEnemyMarkers`
- `bHideMapMarkerFactionReputation`
- `bHostilesUseNeutralColorOnCompass`
- `bInvertContainerTitleScrollwheelDirection`
- `bInvertPipboyRepairMenuSorting`
- `bJumpingDoesntDropGrabbedItem`
- `bJumpWhileOverencumbered`
- `bKeepCrosshairWhenAiming`
- `bMidairFastTravel`
- `bNoAmmoCasings`
- `bNoAmmoFromTakingNPCWeapon`
- `bNoEquippedWeaponMovementPenalty`
- `bNoHackingRetryDelay`
- `bNoHotkeyEquipSounds`
- `bNoLockFailedTerminals`
- `bNoMapMarkerAddedPopup`
- `bNoQuestCompletedPopup`
- `bNoQuestFailedPopup`
- `bNoRedCrosshairOnEnemies`
- `bNoScrollwheelPOVChange`
- `bNoTurningAnim`
- `bNoUnconciousMessage`
- `bPowerAttackWhileOverencumbered`
- `bQueueWeaponHolsteringWhileAnimsPlay`
- `bRaceMenuAllowFemaleFacialHair`
- `bRemoveChemWarnOffIMOD`
- `bRemoveLandingAnim`
- `bRemoveQuestObjectiveAddedText`
- `bScopeVisibleAPHP`
- `bSeparateAlcoholEffects`
- `bShowCaravanCardsInMiscTabs`
- `bShowSneakLabelWhileStanding`
- `bSkipVigorTesterSpecialPages`
- `bSneakAttackWithoutCrouching`
- `bSneakingDoesntForcePowerAttacks`
- `bSortUnavailableRadiosToBottom`
- `bTakeAllInCompanionContainers`
- `bTerminalFadeTime`
- `bVATSAutoTargetHead`
- `bVATSTargetPlayerProjectiles`
