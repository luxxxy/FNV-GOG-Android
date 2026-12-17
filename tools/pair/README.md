# Fallout NVSE Plus

Experimental ARM64 build for GOG Fallout New Vegas 1.4.0.525 using the 0.10.4 Android port and xNVSE 6.4.9. This app has a separate package ID. Use a copy of your game folder and a separate save, since the selected folder is shared with any other app pointed at it.

Install the matching kNVSE version 37 and lStewieAl's Tweaks 10.00 DLLs in Data/NVSE/Plugins. Enable xNVSE and the combined test option in Mods. If the DLLs are absent or differ from the tested versions the app falls back to the core. The test can create a missing Stewie INI and the plugin can populate it. Disable the combined option if startup fails.

The source archives contain statically translated C for these two plugins. The original DLLs remain required on the device. Credit goes to the [kNVSE authors](https://github.com/korri123/kNVSE) and [lStewieAl](https://www.nexusmods.com/newvegas/mods/66347). No arbitrary DLL loading is supported. The original three actor and animation hooks remain connected. Host tests verified command lookup and synthetic actor and animation cases. Full mod behavior and device stability remain unverified.

## Input support

Plus adds eight JIP LN queries. The six axis commands read the last player-one XInput sample including touch and controller input. The two dead zone commands report the JIP defaults. Custom dead zone setters and console printing are unsupported.

## Native plugin commands

Select xNVSE and the desired command groups under Mods. These functions are implemented in the Android runtime. The Windows JIP LN, JohnnyGuitar, and ShowOff DLLs are not executed. The combined build keeps the resource cleanup guard and supports 44 JIP LN commands, 9 JohnnyGuitar commands and 12 ShowOff commands. This is partial compatibility. Plugin installation checks, arbitrary Windows DLL hooks and full PC behavior remain unsupported.

The table covers the 48 additions. All support scripts. A check in the last column indicates support in game conditions as well. Local tests compared the first 40 queries with the original DLLs across four synthetic states, using stand-ins for game engine calls. Test with separate saves before adopting this version.

| Group | Command | Opcode | Conditions |
| --- | --- | --- | --- |
| JIP LN | `GetLeftStickX` | `0x2205` | ✓ |
| JIP LN | `GetLeftStickY` | `0x2206` | ✓ |
| JIP LN | `GetRightStickX` | `0x2207` | ✓ |
| JIP LN | `GetRightStickY` | `0x2208` | ✓ |
| JIP LN | `GetLeftTrigger` | `0x2209` | ✓ |
| JIP LN | `GetRightTrigger` | `0x220a` | ✓ |
| JIP LN | `GetDeadZoneLS` | `0x220b` | — |
| JIP LN | `GetDeadZoneRS` | `0x220c` | — |
| JIP LN | `GetIsPoisoned` | `0x2605` | ✓ |
| JIP LN | `GetActorProcessingLevel` | `0x2734` | — |
| JIP LN | `GetActorLightAmount` | `0x273b` | ✓ |
| JIP LN | `GetActorAlpha` | `0x273c` | — |
| JIP LN | `GetActorDiveBreath` | `0x273d` | — |
| JIP LN | `GetPCDetectionState` | `0x274a` | ✓ |
| JIP LN | `GetTeammateUsingAmmo` | `0x275a` | — |
| JIP LN | `IsAttacking` | `0x2769` | ✓ |
| JIP LN | `GetPCUsingScope` | `0x276a` | ✓ |
| JIP LN | `GetFallTimeElapsed` | `0x276c` | — |
| JIP LN | `GetFallTimeRemaining` | `0x276d` | — |
| JIP LN | `GetPCUsingIronSights` | `0x277a` | ✓ |
| JIP LN | `GetCurrentAmmoRounds` | `0x27a2` | — |
| JIP LN | `GetIsRagdolled` | `0x27ad` | ✓ |
| JIP LN | `IsInAir` | `0x27b5` | ✓ |
| JIP LN | `GetHitHealthDamage` | `0x2802` | — |
| JIP LN | `GetHitLimbDamage` | `0x2803` | — |
| JIP LN | `IsInCharGen` | `0x282a` | ✓ |
| JIP LN | `GetWaterImmersionPerc` | `0x2830` | ✓ |
| JIP LN | `IsFleeing` | `0x283c` | ✓ |
| JIP LN | `GetTargetUnreachable` | `0x2849` | ✓ |
| JIP LN | `IsInKillCam` | `0x287c` | ✓ |
| JIP LN | `GetActorGravityMult` | `0x28e7` | — |
| JIP LN | `GetHitBaseWeaponDamage` | `0x290a` | — |
| JIP LN | `GetHitFatigueDamage` | `0x290b` | — |
| JohnnyGuitar | `GetBaseScale` | `0x3135` | ✓ |
| JohnnyGuitar | `GetDefaultHeapSize` | `0x3141` | — |
| JohnnyGuitar | `GetRunSpeed` | `0x3162` | — |
| JohnnyGuitar | `IsCompassHostile` | `0x3187` | — |
| JohnnyGuitar | `GetLocationSpecificLoadScreensOnly` | `0x31af` | ✓ |
| JohnnyGuitar | `GetMoonPhase` | `0x31e6` | — |
| ShowOff | `GetPCHasSleepWaitOverride` | `0x3c97` | ✓ |
| ShowOff | `IsEquippedWeaponMelee` | `0x3c9e` | ✓ |
| ShowOff | `IsEquippedWeaponRanged` | `0x3ca0` | ✓ |
| ShowOff | `GetNumQueuedCornerMessages` | `0x3ca4` | ✓ |
| ShowOff | `GetEquippedWeaponType` | `0x3ccc` | ✓ |
| ShowOff | `GetCalculatedMaxCarryWeight` | `0x3ccf` | ✓ |
| ShowOff | `IsTemporaryReference` | `0x3cdc` | ✓ |
| ShowOff | `GetPCHasScriptedFastTravelOverride` | `0x3cdd` | ✓ |
| ShowOff | `GetLevelUpMenuCurrentPage` | `0x3ce9` | — |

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
